"""模型目录识别：判断 TTS 引擎类型并生成 sherpa-onnx 配置。"""
import os
import re

TORCH_EXT = (".pth", ".pt", ".safetensors", ".ckpt", ".pth.tar", ".ptl", ".h5", ".msgpack")

ENGINE_LABEL = {
    "vits": "VITS（含 Piper/Melo）",
    "matcha": "Matcha-TTS（蒸馏）",
    "kokoro": "Kokoro（量化）",
    "kitten": "KittenTTS（ONNX）",
    "supertonic": "Supertonic（ONNX）",
    "pocket": "Pocket TTS（ONNX 克隆）",
    "zipvoice": "ZipVoice（ONNX 克隆）",
    "unknown": "未识别",
}


def _walk(root, max_depth=4):
    out = []
    base_depth = root.rstrip("\\/").count(os.sep)
    for cur, dirs, files in os.walk(root):
        depth = cur.rstrip("\\/").count(os.sep) - base_depth
        dirs[:] = [d for d in dirs if d != ".cache" and not d.startswith(".git")]
        if depth >= max_depth:
            dirs[:] = []
        for f in files:
            out.append(os.path.join(cur, f))
    return out


def _size(path):
    try:
        return os.path.getsize(path)
    except Exception:
        return 0


def _rel(root, p):
    return os.path.relpath(p, root).replace("\\", "/")


def detect(root: str) -> dict:
    """扫描模型目录，返回 {type, onnx_variants, tokens, lexicon, dict_dir, data_dir, voices, vocoder, fsts, size}"""
    root = os.path.abspath(root)
    files = _walk(root)
    by_name = {os.path.basename(f).lower(): f for f in files}

    def find(pred):
        for f in files:
            if pred(f):
                return f
        return ""

    onnx_all = [f for f in files if f.lower().endswith(".onnx")]
    # 声码器、辅助模型先从主模型候选中剔除
    vocoder = ""
    vc_cands = [f for f in onnx_all if re.search(r"(vocoder|vocos|hifigan|hifi-gan)", os.path.basename(f), re.I)]
    if vc_cands:
        vocoder = max(vc_cands, key=_size)

    main_onnx = [f for f in onnx_all if f != vocoder]
    # 只保留体积足够大的文件（排除频谱小模型）
    main_onnx = [f for f in main_onnx if _size(f) > 2 * 1024 * 1024]
    broken = [f for f in onnx_all if f != vocoder and _size(f) <= 2 * 1024 * 1024]

    tokens = find(lambda f: os.path.basename(f).lower() == "tokens.txt")
    voices = find(lambda f: os.path.basename(f).lower() == "voices.bin")

    lexicons = [f for f in files if re.match(r"lexicon.*\.txt$", os.path.basename(f).lower())]
    lexicon = ""
    if lexicons:
        root_lex = [f for f in lexicons if os.path.dirname(f) == root]
        pool = root_lex or lexicons
        if len(pool) > 2:
            # kokoro 这类多语种，按名称排序拼接
            lexicon = ",".join(sorted(pool))
        else:
            lexicon = max(pool, key=_size)

    dict_dir = ""
    for f in files:
        if os.path.basename(f).lower() == "hmm_model.utf8":
            dict_dir = os.path.dirname(f)
            break

    data_dir = ""
    for f in files:
        if os.path.basename(f).lower() in ("phondata",):
            data_dir = os.path.dirname(f)
            break
    if not data_dir:
        for d in os.listdir(root):
            full = os.path.join(root, d)
            if os.path.isdir(full) and d.lower() == "espeak-ng-data":
                data_dir = full
                break

    fsts = sorted(f for f in files if f.lower().endswith(".fst") and os.path.dirname(f) == root)

    lang = _guess_lang(sorted(lexicons, key=_size, reverse=True) if lexicons else [], tokens)
    low_root = os.path.basename(root).lower()

    def pick_onnx(*prefixes, exact=False):
        """按文件名前缀（或全名）挑 ONNX 文件；同名多精度时 int8 优先。"""
        hits = []
        for f in onnx_all:
            n = os.path.basename(f).lower()
            ok = any(n == p + ".onnx" for p in prefixes) if exact else any(n.startswith(p) for p in prefixes)
            if ok:
                hits.append(f)
        if not hits:
            return ""
        hits.sort(key=lambda f: (0 if re.search(r"(int8|quant)", os.path.basename(f), re.I) else 1,
                                 os.path.basename(f)))
        return hits[0]

    def has_base(name):
        return bool(by_name.get(name))

    # 判断算法类型（先识别 sherpa-onnx 2.x 的新结构，再识别老的 VITS/Matcha/Kokoro）
    extra = {}
    if (pick_onnx("duration_predictor") and pick_onnx("text_encoder")
            and pick_onnx("vector_estimator") and pick_onnx("vocoder")
            and has_base("tts.json") and (has_base("unicode_indexer.bin") or has_base("voice.bin"))):
        mtype = "supertonic"
        vec = pick_onnx("vector_estimator")
        req = [pick_onnx("duration_predictor"), pick_onnx("text_encoder"), vec,
               pick_onnx("vocoder"), by_name.get("tts.json", ""),
               by_name.get("unicode_indexer.bin", ""), by_name.get("voice.bin", "")]
        extra = {
            "duration_predictor": _rel(root, pick_onnx("duration_predictor")),
            "text_encoder": _rel(root, pick_onnx("text_encoder")),
            "vector_estimator": _rel(root, vec),
            "vocoder": _rel(root, pick_onnx("vocoder")),
            "tts_json": _rel(root, by_name.get("tts.json", "")),
            "unicode_indexer": _rel(root, by_name.get("unicode_indexer.bin", "")),
            "voice_style": _rel(root, by_name.get("voice.bin", "")),
            "required": [_rel(root, x) for x in req if x],
        }
        variants = [vec]
        lang = "en"
    elif (pick_onnx("lm_main") and pick_onnx("lm_flow") and pick_onnx("text_conditioner")
          and pick_onnx("decoder") and pick_onnx("encoder")
          and has_base("vocab.json") and has_base("token_scores.json")):
        mtype = "pocket"
        main = pick_onnx("lm_main")
        req = [main, pick_onnx("lm_flow"), pick_onnx("text_conditioner"), pick_onnx("decoder"),
               pick_onnx("encoder"), by_name.get("vocab.json", ""), by_name.get("token_scores.json", "")]
        extra = {
            "decoder": _rel(root, pick_onnx("decoder")),
            "encoder": _rel(root, pick_onnx("encoder")),
            "lm_flow": _rel(root, pick_onnx("lm_flow")),
            "lm_main": _rel(root, main),
            "text_conditioner": _rel(root, pick_onnx("text_conditioner")),
            "token_scores_json": _rel(root, by_name.get("token_scores.json", "")),
            "vocab_json": _rel(root, by_name.get("vocab.json", "")),
            "required": [_rel(root, x) for x in req if x],
        }
        variants = [main]
        lang = "en"
    elif (pick_onnx("encoder") and pick_onnx("decoder") and tokens
          and not pick_onnx("lm_main") and not pick_onnx("text_conditioner")):
        # ZipVoice 克隆（中英混合）：encoder + decoder + tokens.txt（+ 可选 vocab），vocoder 是独立的 vocos_24khz.onnx
        mtype = "zipvoice"
        enc = pick_onnx("encoder")
        dec = pick_onnx("decoder")
        voc = vocoder or pick_onnx("vocos_24khz")
        req = [x for x in [enc, dec, tokens] if x]
        extra = {
            "encoder": _rel(root, enc),
            "decoder": _rel(root, dec),
            "vocoder": _rel(root, voc) if voc else "",
            "required": [_rel(root, x) for x in req],
        }
        variants = [enc]
        lang = "mix"
    elif voices and ("kitten" in low_root or any("kitten" in os.path.basename(f).lower() for f in main_onnx)):
        mtype = "kitten"
        # Kitten 和 Kokoro 都有 voices.bin，靠目录/文件名里的 kitten 区分
        def rank(f):
            n = os.path.basename(f).lower()
            if "int8" in n or "quant" in n:
                return 0
            if "fp16" in n:
                return 1
            return 2
        variants = sorted(main_onnx, key=lambda f: (rank(f), -_size(f)))
    elif voices:
        mtype = "kokoro"
        def rank(f):
            n = os.path.basename(f).lower()
            if "int8" in n or "quant" in n:
                return 0
            if "fp16" in n:
                return 1
            return 2
        variants = sorted(main_onnx, key=lambda f: (rank(f), -_size(f)))
    elif any(re.search(r"(steps|matcha)", os.path.basename(f), re.I) for f in main_onnx):
        mtype = "matcha"
    elif tokens and main_onnx:
        mtype = "vits"
    else:
        mtype = "unknown"

    # 中英混合模型识别：仓库名带 zh-en / multilingual，或 Matcha 元数据语言写着 Chinese + English
    if lang == "zh" and re.search(r"(zh[-_]en|multi[-_]?lang|multilingual)", low_root):
        lang = "mix"
    if lang == "zh" and mtype == "matcha" and main_onnx:
        try:
            import onnx
            mm = onnx.load(main_onnx[0], load_external_data=False)
            meta_lang = ""
            for prop in mm.metadata_props:
                if prop.key in ("language", "lang"):
                    meta_lang = prop.value.lower()
                    break
            if ("chinese" in meta_lang or "zh" in meta_lang) and "english" in meta_lang:
                lang = "mix"
        except Exception:
            pass

    # 变体排序：int8 → fp16 → fp32（新结构上面已经指定）
    if "variants" not in locals() or mtype in ("unknown", "matcha", "vits"):
        def rank_main(f):
            n = os.path.basename(f).lower()
            if "int8" in n or "quant" in n:
                return 0
            if "fp16" in n:
                return 1
            return 2

        variants = sorted(main_onnx, key=lambda f: (rank_main(f), -_size(f)))

    # ZipVoice 克隆模型需要同时挂中文 lexicon.txt 与英文 lexicon-en-us.txt（两个都要，不能只挑最大的那个）
    if mtype == "zipvoice" and lexicons:
        root_lex = [f for f in lexicons if os.path.dirname(f) == root]
        lexicon = ",".join(sorted(root_lex or lexicons))

    total = sum(_size(f) for f in files if not f.lower().endswith(TORCH_EXT))
    out = {
        "root": root,
        "type": mtype,
        "variants": [_rel(root, v) for v in variants],
        "tokens": _rel(root, tokens) if tokens else "",
        "lexicon": ",".join(_rel(root, x) for x in lexicon.split(",")) if lexicon else "",
        "dict_dir": _rel(root, dict_dir) if dict_dir else "",
        "data_dir": _rel(root, data_dir) if data_dir else "",
        "voices": _rel(root, voices) if voices else "",
        "vocoder": _rel(root, vocoder) if vocoder else "",
        "broken": [_rel(root, f) for f in broken],
        "fsts": [_rel(root, f) for f in fsts],
        "total_bytes": total,
        "file_count": len(files),
        "lang": lang,
    }
    out.update(extra)
    return out


CJK_RE = re.compile(r"[\u4e00-\u9fff]")
EN_WORD_RE = re.compile(r"^[a-z][a-z'\-]*$")


def _guess_lang(lexicons, tokens):
    """按词典内容判断模型语种：zh 中文 / en 英文 / mix 中英混合。

    有 lexicon.txt（Melo、Kokoro、中文 Piper 等）：数首列里汉字词条与英文词条；
    没词典（英文 Piper）：看 tokens.txt 有没有汉字；都没有按英文处理。
    """
    cjk = en = 0
    for lf in lexicons[:8]:
        try:
            with open(lf, "r", encoding="utf-8", errors="ignore") as f:
                for i, line in enumerate(f):
                    if i > 400000:
                        break
                    if cjk >= 100 and en >= 100:
                        break          # 中英词条都够多了，不用扫完整个大词典
                    parts = line.strip().split()
                    if len(parts) < 2:
                        continue
                    w = parts[0]
                    if CJK_RE.search(w):
                        cjk += 1
                    elif EN_WORD_RE.match(w.lower()):
                        en += 1
        except Exception:
            pass
    if cjk and en:
        # 中文模型词典里偶尔夹几条英文缩写，英文词条要占到一定量、汉字词条也要够多才算混合
        if en >= 100 and cjk >= 30:
            return "mix"
        return "zh" if cjk >= en else "en"
    if cjk:
        return "zh"
    if en:
        return "en"
    try:
        with open(tokens, "r", encoding="utf-8", errors="ignore") as f:
            t = f.read()
        if CJK_RE.search(t):
            return "zh"
    except Exception:
        pass
    return "en" if tokens else "zh"


def variant_label(root: str, rel: str) -> str:
    n = os.path.basename(rel).lower()
    if "int8" in n or "quant" in n:
        return "int8 量化"
    if "fp16" in n:
        return "fp16 半精度"
    return "fp32 原始"


def matcha_sample_rate(root: str, variant: str = "") -> int:
    """读 Matcha 声学模型 onnx 元数据里的 sample_rate（16000 → 要配 16 kHz 声码器）；读不到返回 0。"""
    try:
        import onnx
        if not variant:
            cands = [f for f in os.listdir(root) if f.endswith(".onnx") and "steps" in f.lower()]
            variant = cands[0] if cands else ""
        p = variant if os.path.isabs(variant) else os.path.join(root, variant)
        m = onnx.load(p, load_external_data=False)
        for prop in m.metadata_props:
            if prop.key == "sample_rate":
                return int(float(prop.value))
    except Exception:
        pass
    return 0


def human_size(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f}{unit}" if unit == "B" else f"{n:.1f}{unit}"
        n /= 1024
    return f"{n:.1f}GB"
