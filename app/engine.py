"""sherpa-onnx 推理封装：装配配置、缓存已加载模型、合成音频。"""
import gzip
import os
import re
import threading
import wave

import numpy as np
import sherpa_onnx

from . import config, detect, downloader

_LOCK = threading.Lock()
_CACHE = {}
_CACHE_LIMIT = 3
_WARN = {}          # root -> 降级提示（例如规则文件损坏被跳过）
LAST_PROBLEM = {}   # root -> 上次加载失败的文件清单
_CLONE_REF = {}     # 当前选中的克隆参考音（由克隆页签设置；ZipVoice 合成时读取）


def _abs(root, rel):
    if not rel:
        return ""
    return ",".join(os.path.join(root, x.strip()) for x in rel.split(",") if x.strip())


def _exists(root, rel):
    if not rel:
        return ""
    p = rel if os.path.isabs(rel) else os.path.join(root, rel)
    return p if os.path.exists(p) else ""


def _size(p):
    try:
        return os.path.getsize(p)
    except Exception:
        return -1


def _fst_ok(p: str) -> bool:
    """kaldi fst 头是 4 字节 magic + 若干字段，正常文件都在 8 KB 以上且头非全零。"""
    if _size(p) < 8 * 1024:
        return False
    try:
        with open(p, "rb") as f:
            head = f.read(4)
        return len(head) == 4 and any(head)
    except Exception:
        return False


def check_files(root: str, spec: dict) -> dict:
    """体检模型目录，分出「缺了就跑不起来」和「缺了只是读不好数字」两类。"""
    root = os.path.abspath(root)
    required, degraded = [], []

    for rel in spec.get("variants", []):
        p = os.path.join(root, rel)
        if _size(p) < 1024 * 1024:
            required.append(rel)
    tok = spec.get("tokens", "")
    if tok and _size(os.path.join(root, tok)) <= 0:
        required.append(tok)
    for rel in [x for x in (spec.get("lexicon") or "").split(",") if x]:
        if _size(os.path.join(root, rel)) <= 0:
            required.append(rel)
    if spec.get("voices") and _size(os.path.join(root, spec["voices"])) <= 0:
        required.append(spec["voices"])
    # 新结构（Supertonic / Pocket）额外需要一整套 ONNX 分片 + 配置
    for rel in spec.get("required", []):
        p = os.path.join(root, rel)
        if rel == spec.get("tts_json"):
            if _size(p) <= 0:
                required.append(rel)
        elif _size(p) < 1024 and rel.lower().endswith((".json", ".bin")):
            required.append(rel)
        elif _size(p) <= 0:
            required.append(rel)
    for rel in spec.get("fsts", []):
        if not _fst_ok(os.path.join(root, rel)):
            degraded.append(rel)
    return {"required": required, "degraded": degraded}


def last_warning(root: str) -> str:
    return _WARN.get(os.path.abspath(root), "")


def invalidate(root: str):
    """模型文件被修复后，丢掉旧缓存（否则还在用跳过 rule_fsts 的那份）。"""
    root = os.path.abspath(root)
    with _LOCK:
        for k in [x for x in _CACHE if x[0] == root]:
            _CACHE.pop(k, None)


def last_problem(root: str) -> list:
    return LAST_PROBLEM.get(os.path.abspath(root), [])


def ensure_en_lexicon(root: str, spec: dict) -> str:
    """英文 Piper / VITS 模型仓库只有 tokens.txt，没有 lexicon.txt。

    sherpa-onnx 2.x 已经移除 espeak-ng，只认 lexicon（词 → 音素）。软件内置了一份由 CMUdict
    转换来的英文 IPA 词典（压缩约 0.8 MB），首次试听时释放到模型目录 lexicon.txt，
    之后 detect 会自动识别，不必重复释放。
    """
    if spec.get("type") not in ("vits", "kitten") or spec.get("lexicon") or spec.get("lang") not in ("en", "mix"):
        return ""
    src = os.path.join(config.assets_dir(), "en_lexicon.txt.gz")
    dst = os.path.join(root, "lexicon.txt")
    if os.path.exists(dst) and os.path.getsize(dst) > 1024 * 1024 and not os.environ.get("TTSLAB_REWRITE_LEX"):
        spec["lexicon"] = "lexicon.txt"
        return ""
    try:
        if not os.path.exists(src):
            return ""
        with gzip.open(src, "rt", encoding="utf-8") as f:
            data = f.read()
        with open(dst, "w", encoding="utf-8") as out:
            out.write(data)
        spec["lexicon"] = "lexicon.txt"
        return ""
    except Exception as e:
        return f"英文词典释放失败：{e}"


def ensure_ready(root: str, spec: dict) -> str:
    """确保所需附属文件齐备，返回错误信息（空表示 OK）。"""
    if spec["type"] == "matcha" and not spec.get("vocoder"):
        try:
            vs = (spec.get("variants") or [""])[0]
            msr = detect.matcha_sample_rate(root, os.path.join(root, vs) if vs else "")
            spec["vocoder"] = downloader.ensure_vocoder(sr=msr or 22050)
        except Exception as e:
            return f"声码器下载失败：{e}"
    ensure_en_lexicon(root, spec)
    if spec["type"] == "pocket" and not os.path.exists(pocket_ref_path()):
        return "Pocket TTS 需要参考音色，但内置参考音缺失：" + pocket_ref_path()
    if spec["type"] == "zipvoice":
        # ZipVoice 克隆：需要 24 kHz 声码器 vocos_24khz.onnx（约 52 MB）与英文词典 lexicon-en-us.txt（约 6 MB）
        err = downloader.ensure_zipvoice_assets(root)
        if err:
            return err
        if not spec.get("vocoder"):
            vp = _exists(root, "vocos_24khz.onnx")
            if vp:
                spec["vocoder"] = "vocos_24khz.onnx"
        need_lex = _exists(root, "lexicon-en-us.txt")
        if need_lex and "lexicon-en-us.txt" not in (spec.get("lexicon") or ""):
            old = [x for x in (spec.get("lexicon") or "").split(",") if x]
            spec["lexicon"] = ",".join(old + ["lexicon-en-us.txt"])
    if spec["type"] in ("vits", "matcha", "kokoro", "kitten", "zipvoice") and not spec.get("tokens"):
        return "目录里找不到 tokens.txt，可能不是 sherpa-onnx 格式的模型"
    if spec["type"] == "unknown":
        if spec.get("broken"):
            LAST_PROBLEM[os.path.abspath(root)] = spec["broken"]
            return ("模型权重不完整（" + "、".join(spec["broken"]) +
                    " 只有几百字节，像是没下全）。点左栏「修复模型文件」重新下载后再试听。")
        return "没有识别到可运行的 ONNX 主模型"

    probe = check_files(root, spec)
    if probe["required"]:
        LAST_PROBLEM[os.path.abspath(root)] = probe["required"] + probe["degraded"]
        return ("模型文件缺失或没下载完整：" + "、".join(probe["required"]) +
                "。点左栏「修复模型文件」会按原仓库补齐，再试听即可。")
    if probe["degraded"]:
        _WARN[os.path.abspath(root)] = (
            "规则文件不完整（" + "、".join(probe["degraded"]) +
            "），已跳过：日期、数字可能读成英文或逐位念。点「修复模型文件」可补齐。")
    else:
        _WARN.pop(os.path.abspath(root), None)
    return ""


def bundled_espeak_dir() -> str:
    """exe 内置的 espeak-ng-data（英文 Piper/Matcha 缺它读不出音素时兜底）。"""
    d = os.path.join(config.assets_dir(), "espeak-ng-data")
    return d if os.path.exists(os.path.join(d, "phondata")) else ""


def pocket_ref_path() -> str:
    """Pocket TTS 是克隆式模型，需要一段参考音；软件内置一段英文参考音。"""
    return os.path.join(config.assets_dir(), "refs", "pocket_en_ref.wav")


POCKET_PROMPT_TEXT = "This is a reference voice for testing."


def _load_pocket_ref():
    path = pocket_ref_path()
    with wave.open(path, "rb") as w:
        sr = w.getframerate()
        ch = w.getnchannels()
        raw = w.readframes(w.getnframes())
    pcm = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    if ch > 1:
        pcm = pcm.reshape(-1, ch).mean(axis=1)
    return POCKET_PROMPT_TEXT, pcm, sr


class PocketTTS:
    """把 sherpa 的 Pocket 克隆接口包成和 OfflineTts 一样的 generate(text, sid, speed, callback)。"""

    def __init__(self, tts):
        self._tts = tts
        self.sample_rate = tts.sample_rate
        self.num_speakers = tts.num_speakers
        self._prompt_text, self._prompt_samples, self._prompt_sr = _load_pocket_ref()

    def generate(self, text, sid=0, speed=1.0, callback=None):
        return self._tts.generate(text, self._prompt_text, self._prompt_samples, self._prompt_sr,
                                  speed=float(speed), callback=callback)


def set_clone_ref(ref: dict):
    """设置当前克隆参考音（克隆页签选中哪段就用哪段）。"""
    global _CLONE_REF
    _CLONE_REF = dict(ref or {})


def get_clone_ref() -> dict:
    """当前参考音：优先界面选中的；没选过则用参考音库里同语种的内置段。"""
    if _CLONE_REF.get("path") and os.path.exists(_CLONE_REF["path"]):
        return _CLONE_REF
    try:
        from . import clone
        r = clone.best_ref("zh")
        if r:
            return r
    except Exception:
        pass
    return {}


class ZipVoiceTTS:
    """把 ZipVoice 的克隆接口（参考音频 + 这段音频的逐字文本）包成 OfflineTts 一样的 generate(text, sid, speed, callback)。

    sherpa-onnx 2.0.2 的 OfflineTts.generate(text, prompt_text, prompt_samples, sample_rate, speed, num_steps, callback)。
    参考音每次合成时按当前选中的读入（切换参考音不用重新加载模型）。
    """

    def __init__(self, tts, num_steps: int = 4):
        self._tts = tts
        self.sample_rate = tts.sample_rate
        self.num_speakers = tts.num_speakers or 1
        self.num_steps = int(num_steps or 4)

    def generate(self, text, sid=0, speed=1.0, callback=None):
        ref = get_clone_ref()
        if not ref or not os.path.exists(ref.get("path", "")):
            raise RuntimeError("ZipVoice 是克隆模型，需要“参考音频 + 逐字参考文本”：请先到「克隆 / 声音复刻」页签的参考音库选一段"
                               "（或用「导入」「现场录音」添加自己的参考音），再点试听。")
        from . import clone
        ref_text = (ref.get("text") or "").strip()
        if not ref_text:
            raise RuntimeError("ZipVoice 需要“参考文本”：这段参考音频对应的逐字文字还没填。\n"
                               "请在「克隆 / 声音复刻」→「参考音库」里选中它，在“参考文本”框里把音频里念的字原样填上并保存。")
        samples, sr = clone.read_audio(ref["path"])
        if len(samples) < int(sr * 0.5):
            raise RuntimeError(f"参考音频太短（{len(samples) / max(sr, 1):.2f} 秒），请换一段 3–10 秒的参考音。")
        audio = self._tts.generate(text, ref_text, samples, int(sr), speed=float(speed),
                                   num_steps=self.num_steps, callback=callback)
        # 只把 audio 换给调用方（engine.synthesize 读 audio.samples / audio.sample_rate）
        return audio


def build_config(root: str, spec: dict, variant: str, threads: int = 2):
    root = os.path.abspath(root)
    model_path = _exists(root, variant) or os.path.join(root, variant)
    tokens = _exists(root, spec.get("tokens", ""))
    lexicon = _abs(root, spec.get("lexicon", ""))
    data_dir = _exists(root, spec.get("data_dir", ""))
    if not data_dir and spec.get("lang") in ("en", "mix") and spec.get("type") in ("vits", "matcha", "kokoro", "kitten"):
        # 英文 / 混合模型仓库一般自带 espeak-ng-data；万一缺了或只下了 onnx，用 exe 里打包的兜底
        data_dir = bundled_espeak_dir()
    dict_dir = _exists(root, spec.get("dict_dir", ""))
    fsts = [os.path.join(root, f) for f in spec.get("fsts", []) if _fst_ok(os.path.join(root, f))]

    base = sherpa_onnx.OfflineTtsModelConfig(num_threads=threads, provider="cpu", debug=False)
    if spec["type"] == "vits":
        v = sherpa_onnx.OfflineTtsVitsModelConfig(model=model_path, tokens=tokens, lexicon=lexicon)
        if data_dir:
            v.data_dir = data_dir
        if dict_dir:
            v.dict_dir = dict_dir
        base.vits = v
    elif spec["type"] == "matcha":
        vocoder = _exists(root, spec.get("vocoder", "")) or downloader.ensure_vocoder(
            sr=detect.matcha_sample_rate(root, variant) or 22050)
        if not downloader._has_vocoder_meta(vocoder):
            raise ValueError("声码器不是 sherpa-onnx 支持的格式（缺少 model_type 元数据），"
                             "请让软件自动下载声码器，或换一个 Matcha 模型")
        mm = sherpa_onnx.OfflineTtsMatchaModelConfig(
            acoustic_model=model_path, vocoder=vocoder, tokens=tokens, lexicon=lexicon)
        if data_dir:
            mm.data_dir = data_dir
        base.matcha = mm
    elif spec["type"] == "kokoro":
        k = sherpa_onnx.OfflineTtsKokoroModelConfig(
            model=model_path, voices=_exists(root, spec.get("voices", "")) or "",
            tokens=tokens, lexicon=lexicon)
        if data_dir:
            k.data_dir = data_dir
        if dict_dir:
            k.dict_dir = dict_dir
        base.kokoro = k
    elif spec["type"] == "kitten":
        kk = sherpa_onnx.OfflineTtsKittenModelConfig(
            model=model_path, voices=_exists(root, spec.get("voices", "")) or "",
            tokens=tokens, lexicon=lexicon)
        if data_dir:
            kk.data_dir = data_dir
        base.kitten = kk
    elif spec["type"] == "supertonic":
        st = sherpa_onnx.OfflineTtsSupertonicModelConfig(
            duration_predictor=_exists(root, spec.get("duration_predictor", "")) or "",
            text_encoder=_exists(root, spec.get("text_encoder", "")) or "",
            vector_estimator=_exists(root, spec.get("vector_estimator", "")) or "",
            vocoder=_exists(root, spec.get("vocoder", "")) or "",
            tts_json=_exists(root, spec.get("tts_json", "")) or "",
            unicode_indexer=_exists(root, spec.get("unicode_indexer", "")) or "",
            voice_style=_exists(root, spec.get("voice_style", "")) or "")
        base.supertonic = st
    elif spec["type"] == "pocket":
        pk = sherpa_onnx.OfflineTtsPocketModelConfig(
            decoder=_exists(root, spec.get("decoder", "")) or "",
            encoder=_exists(root, spec.get("encoder", "")) or "",
            lm_flow=_exists(root, spec.get("lm_flow", "")) or "",
            lm_main=_exists(root, spec.get("lm_main", "")) or "",
            text_conditioner=_exists(root, spec.get("text_conditioner", "")) or "",
            token_scores_json=_exists(root, spec.get("token_scores_json", "")) or "",
            vocab_json=_exists(root, spec.get("vocab_json", "")) or "")
        base.pocket = pk
    elif spec["type"] == "zipvoice":
        enc = _exists(root, spec.get("encoder", "")) or model_path
        dec = _exists(root, spec.get("decoder", "")) or ""
        voc = _exists(root, spec.get("vocoder", "")) or _exists(root, "vocos_24khz.onnx")
        if not dec:
            raise ValueError("ZipVoice 模型缺少 decoder.onnx，请点「修复模型文件」补齐")
        if not voc:
            voc = downloader.ensure_zipvoice_assets(root) or _exists(root, "vocos_24khz.onnx")
        zv = sherpa_onnx.OfflineTtsZipvoiceModelConfig(
            tokens=tokens, encoder=enc, decoder=dec, vocoder=voc,
            data_dir=data_dir, lexicon=lexicon)
        base.zipvoice = zv
    else:
        raise ValueError("无法识别的模型类型")

    return sherpa_onnx.OfflineTtsConfig(
        model=base,
        rule_fsts=",".join(fsts),
        max_num_sentences=2,
        silence_scale=0.25,
    )


def get_tts(root: str, spec: dict, variant: str, threads: int = 2):
    key = (os.path.abspath(root), variant, threads, spec["type"],
           os.path.getmtime(os.path.join(root, variant)))
    with _LOCK:
        if key in _CACHE:
            return _CACHE[key]
    cfg = build_config(root, spec, variant, threads)
    try:
        tts = sherpa_onnx.OfflineTts(cfg)
    except Exception as e:
        msg = str(e)
        if getattr(cfg, "rule_fsts", ""):
            cfg.rule_fsts = ""
            try:
                tts = sherpa_onnx.OfflineTts(cfg)
                _WARN[os.path.abspath(root)] = (
                    "模型的规则文件（date/number/phone.fst）读不了，已跳过："
                    "朗读正常，但数字、日期会被逐位念或念成英文。点「修复模型文件」可补齐。")
            except Exception as e2:
                LAST_PROBLEM[os.path.abspath(root)] = _guess_bad_files(root, spec, str(e2))
                raise RuntimeError(_friendly(str(e2), root, spec)) from None
        else:
            LAST_PROBLEM[os.path.abspath(root)] = _guess_bad_files(root, spec, msg)
            raise RuntimeError(_friendly(msg, root, spec)) from None
    if spec.get("type") == "pocket":
        tts = PocketTTS(tts)
    elif spec.get("type") == "zipvoice":
        tts = ZipVoiceTTS(tts)
    with _LOCK:
        if len(_CACHE) >= _CACHE_LIMIT:
            _CACHE.pop(next(iter(_CACHE)))
        _CACHE[key] = tts
    return tts


def _guess_bad_files(root: str, spec: dict, msg: str) -> list:
    """从 sherpa 的原生报错里挑出它抱怨的文件路径，挑不到就按体检结果给。"""
    bad = []
    for rel in list(spec.get("fsts", [])) + [spec.get("tokens", ""), spec.get("lexicon", "")] + list(spec.get("required", [])):
        for part in [x for x in (rel or "").split(",") if x]:
            p = os.path.join(root, part)
            if os.path.basename(p) and os.path.basename(p) in msg:
                bad.append(part)
    if not bad:
        probe = check_files(root, spec)
        bad = probe["required"] + probe["degraded"]
    return bad


def _friendly(msg: str, root: str, spec: dict) -> str:
    bad = _guess_bad_files(root, spec, msg)
    head = "、".join(bad) if bad else "未知文件"
    low = msg.lower()
    if "error opening input stream" in low or "bad fst header" in low or "reading fst" in low:
        return (f"模型加载失败：附属文件缺失或没下载完整（{head}）。\n"
                f"点左栏「修复模型文件」按原仓库补齐后再试听。\n\n原始错误：{msg.splitlines()[0]}")
    if "error opening" in low or "no such file" in low:
        return (f"模型加载失败：找不到 {head}。\n"
                f"点左栏「修复模型文件」重新下载缺失文件。\n\n原始错误：{msg.splitlines()[0]}")
    return f"模型加载失败：{msg}\n（可能是文件没下全，可点「修复模型文件」重试）"


_PUNCT = {"：": "，", "；": "，", "、": "，", "……": "。", "——": "，", "·": "，",
          "“": "", "”": "", "‘": "", "’": "", "《": "", "》": "", "（": "，", "）": "，"}


def peak_level(samples) -> float:
    if samples is None or len(samples) == 0:
        return 0.0
    return float(np.max(np.abs(samples)))


def synth_quality(samples, sr: int) -> str:
    """合成结果自检：空音频 / 全静音 / 时长异常，返回一句人话（空表示正常）。"""
    if samples is None or len(samples) == 0:
        return "模型没有产生任何音频（0 个采样点），通常是模型文件没下全或加载失败。"
    if peak_level(samples) < 0.01:
        return "合成结果是静音（振幅接近 0），模型文件或声码器可能不完整。"
    if sr and len(samples) / sr < 0.15:
        return "音频不到 0.15 秒，明显异常，模型可能没读全文本。"
    return ""


def boost_loudness(samples, target: float = 0.9, trigger: float = 0.25):
    """模型原生输出偏小声时自动放大到目标峰值（听得到才好评测）。

    返回 (处理后采样, 增益倍数, 原始峰值)。峰值已经 >= trigger 的原样返回，不动音质。
    """
    if samples is None or len(samples) == 0:
        return samples, 1.0, 0.0
    peak = peak_level(samples)
    if peak <= 1e-6 or peak >= trigger:
        return samples, 1.0, peak
    gain = target / peak
    return np.clip(samples * gain, -1.0, 1.0), gain, peak


_ONES = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
         "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen",
         "eighteen", "nineteen"]
_TENS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]


def _int_to_words(n: int) -> str:
    if n < 20:
        return _ONES[n]
    if n < 100:
        t, o = divmod(n, 10)
        return _TENS[t] + ("-" + _ONES[o] if o else "")
    if n < 1000:
        h, r = divmod(n, 100)
        return _ONES[h] + " hundred" + (" " + _int_to_words(r) if r else "")
    for div, name in ((10 ** 12, "trillion"), (10 ** 9, "billion"), (10 ** 6, "million"), (1000, "thousand")):
        if n >= div:
            q, r = divmod(n, div)
            return _int_to_words(q) + " " + name + (" " + _int_to_words(r) if r else "")
    return str(n)


def _num_to_words(token: str) -> str:
    token = token.replace(",", "")
    if "." in token:
        a, b = token.split(".", 1)
        head = _int_to_words(int(a)) if a else "zero"
        tail = " ".join(_ONES[int(d)] for d in b if d.isdigit())
        return head + " point " + tail if tail else head
    try:
        return _int_to_words(int(token))
    except Exception:
        return token


_NUM_PAT = r"(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)"
_CUR_RE = re.compile(r"\$\s?" + _NUM_PAT)


def normalize_en_numbers(text: str) -> str:
    """英文数字读法：5.2 → five point two，1,280.50 → one thousand two hundred eighty point five zero。

    sherpa-onnx 2.x 的 lexicon 音素化只认单词，数字不转写会被整段跳过。
    """
    text = _CUR_RE.sub(lambda m: _num_to_words(m.group(1)) + " dollars ", text)
    text = re.sub(_NUM_PAT, lambda m: _num_to_words(m.group(1)), text)
    text = re.sub(r"\s*%", " percent", text)
    text = re.sub(r"\s{2,}", " ", text)
    return text


def normalize_text(text: str, lang: str = "zh") -> str:
    """把部分模型词表里没有的标点换成它认识的，避免被直接丢弃导致断句怪。"""
    for k, v in _PUNCT.items():
        text = text.replace(k, v)
    if lang in ("en", "mix"):
        text = normalize_en_numbers(text)
    return text


def synthesize(tts, text: str, sid: int = 0, speed: float = 1.0,
               on_progress=None, cancel: threading.Event = None, lang: str = "zh"):
    def cb(samples, progress):
        if on_progress:
            on_progress(float(progress))
        if cancel is not None and cancel.is_set():
            return 0
        return 1

    audio = tts.generate(normalize_text(text, lang), sid=int(sid), speed=float(speed), callback=cb)
    samples = np.asarray(audio.samples, dtype=np.float32)
    return samples, int(audio.sample_rate)


def save_wav(samples, sr: int, path: str):
    path = os.path.abspath(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    pcm = (np.clip(samples, -1.0, 1.0) * 32767.0).astype(np.int16)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())
    return path


def waveform_points(samples, width=800, height=90):
    """把音频压缩成画布折线坐标。"""
    if len(samples) == 0:
        return []
    step = max(1, len(samples) // width)
    pts = []
    mid = height / 2
    for x in range(min(width, len(samples) // step)):
        chunk = samples[x * step:(x + 1) * step]
        if len(chunk) == 0:
            break
        amp = float(np.max(np.abs(chunk)))
        pts.extend([x, mid - amp * (mid - 4), x, mid + amp * (mid - 4)])
    return pts
