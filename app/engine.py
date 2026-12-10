"""sherpa-onnx 推理封装：装配配置、缓存已加载模型、合成音频。"""
import os
import threading
import wave

import numpy as np
import sherpa_onnx

from . import config, downloader

_LOCK = threading.Lock()
_CACHE = {}
_CACHE_LIMIT = 3


def _abs(root, rel):
    if not rel:
        return ""
    return ",".join(os.path.join(root, x.strip()) for x in rel.split(",") if x.strip())


def _exists(root, rel):
    if not rel:
        return ""
    p = rel if os.path.isabs(rel) else os.path.join(root, rel)
    return p if os.path.exists(p) else ""


def ensure_ready(root: str, spec: dict) -> str:
    """确保所需附属文件齐备（Matcha 需要独立声码器），返回错误信息（空表示 OK）。"""
    if spec["type"] == "matcha" and not spec.get("vocoder"):
        try:
            spec["vocoder"] = downloader.ensure_vocoder()
        except Exception as e:
            return f"声码器下载失败：{e}"
    if spec["type"] in ("vits", "matcha", "kokoro") and not spec.get("tokens"):
        return "目录里找不到 tokens.txt，可能不是 sherpa-onnx 格式的模型"
    if spec["type"] == "unknown":
        return "没有识别到可运行的 ONNX 主模型"
    return ""


def build_config(root: str, spec: dict, variant: str, threads: int = 2):
    root = os.path.abspath(root)
    model_path = _exists(root, variant) or os.path.join(root, variant)
    tokens = _exists(root, spec.get("tokens", ""))
    lexicon = _abs(root, spec.get("lexicon", ""))
    data_dir = _exists(root, spec.get("data_dir", ""))
    dict_dir = _exists(root, spec.get("dict_dir", ""))
    fsts = [os.path.join(root, f) for f in spec.get("fsts", []) if os.path.exists(os.path.join(root, f))]

    base = sherpa_onnx.OfflineTtsModelConfig(num_threads=threads, provider="cpu", debug=False)
    if spec["type"] == "vits":
        v = sherpa_onnx.OfflineTtsVitsModelConfig(model=model_path, tokens=tokens, lexicon=lexicon)
        if data_dir:
            v.data_dir = data_dir
        if dict_dir:
            v.dict_dir = dict_dir
        base.vits = v
    elif spec["type"] == "matcha":
        vocoder = _exists(root, spec.get("vocoder", "")) or downloader.ensure_vocoder()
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
    tts = sherpa_onnx.OfflineTts(cfg)
    with _LOCK:
        if len(_CACHE) >= _CACHE_LIMIT:
            _CACHE.pop(next(iter(_CACHE)))
        _CACHE[key] = tts
    return tts


_PUNCT = {"：": "，", "；": "，", "、": "，", "……": "。", "——": "，", "·": "，",
          "“": "", "”": "", "‘": "", "’": "", "《": "", "》": "", "（": "，", "）": "，"}


def normalize_text(text: str) -> str:
    """把部分模型词表里没有的标点换成它认识的，避免被直接丢弃导致断句怪。"""
    for k, v in _PUNCT.items():
        text = text.replace(k, v)
    return text


def synthesize(tts, text: str, sid: int = 0, speed: float = 1.0,
               on_progress=None, cancel: threading.Event = None):
    def cb(samples, progress):
        if on_progress:
            on_progress(float(progress))
        if cancel is not None and cancel.is_set():
            return 0
        return 1

    audio = tts.generate(normalize_text(text), sid=int(sid), speed=float(speed), callback=cb)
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
