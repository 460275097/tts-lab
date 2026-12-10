"""模型目录识别：判断 TTS 引擎类型并生成 sherpa-onnx 配置。"""
import os
import re

TORCH_EXT = (".pth", ".pt", ".safetensors", ".ckpt", ".pth.tar", ".ptl", ".h5", ".msgpack")

ENGINE_LABEL = {
    "vits": "VITS（含 Piper 系）",
    "matcha": "Matcha-TTS（蒸馏）",
    "kokoro": "Kokoro（量化）",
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

    # 判断算法类型
    if voices:
        mtype = "kokoro"
    elif any(re.search(r"(steps|matcha)", os.path.basename(f), re.I) for f in main_onnx):
        mtype = "matcha"
    elif tokens and main_onnx:
        mtype = "vits"
    else:
        mtype = "unknown"

    # 变体排序：int8 → fp16 → fp32
    def rank(f):
        n = os.path.basename(f).lower()
        if "int8" in n or "quant" in n:
            return 0
        if "fp16" in n:
            return 1
        return 2

    variants = sorted(main_onnx, key=lambda f: (rank(f), -_size(f)))

    total = sum(_size(f) for f in files if not f.lower().endswith(TORCH_EXT))
    return {
        "root": root,
        "type": mtype,
        "variants": [_rel(root, v) for v in variants],
        "tokens": _rel(root, tokens) if tokens else "",
        "lexicon": ",".join(_rel(root, x) for x in lexicon.split(",")) if lexicon else "",
        "dict_dir": _rel(root, dict_dir) if dict_dir else "",
        "data_dir": _rel(root, data_dir) if data_dir else "",
        "voices": _rel(root, voices) if voices else "",
        "vocoder": _rel(root, vocoder) if vocoder else "",
        "fsts": [_rel(root, f) for f in fsts],
        "total_bytes": total,
        "file_count": len(files),
    }


def variant_label(root: str, rel: str) -> str:
    n = os.path.basename(rel).lower()
    if "int8" in n or "quant" in n:
        return "int8 量化"
    if "fp16" in n:
        return "fp16 半精度"
    return "fp32 原始"


def human_size(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f}{unit}" if unit == "B" else f"{n:.1f}{unit}"
        n /= 1024
    return f"{n:.1f}GB"
