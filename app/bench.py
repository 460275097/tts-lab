"""客观测评：速度、首字延迟、内存、词表覆盖率（OOV）、结尾截断、稳定性。

OOV 口径：
  中文模型：逐汉字查 lexicon / tokens，缺的标红（drop），音素含未知符号标橙（weak）；
  英文模型：逐英文单词查模型自带 lexicon，没有 lexicon 的（Piper）查软件内置 CMU 词表；
  中英混合：汉字走中文口径，英文单词走英文口径。标记按字符下标逐字展开，界面直接染色。
"""
import ctypes
import gzip
import json
import os
import re
import threading
import time

import numpy as np

from . import config, engine

EN_WORD_RE = re.compile(r"[A-Za-z]+(?:'[A-Za-z]+)?")
_EN_WORDS = None
_EN_WORDS_LOCK = threading.Lock()


def en_dict() -> set:
    """软件内置英文词表（CMUdict 常用词 + 常见科技词），解压后约 12.6 万条。"""
    global _EN_WORDS
    if _EN_WORDS is None:
        with _EN_WORDS_LOCK:
            if _EN_WORDS is None:
                words = set()
                p = os.path.join(config.assets_dir(), "cmudict_words.txt.gz")
                try:
                    with gzip.open(p, "rt", encoding="utf-8") as f:
                        words = {x.strip() for x in f if x.strip()}
                except Exception:
                    pass
                _EN_WORDS = words
    return _EN_WORDS


class _PMC(ctypes.Structure):
    _fields_ = [("cb", ctypes.c_ulong), ("PageFaultCount", ctypes.c_ulong),
                ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]


_K32 = None


def _meminfo():
    global _K32
    import ctypes.wintypes as w
    if _K32 is None:
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        f = k.K32GetProcessMemoryInfo
        f.argtypes = [w.HANDLE, ctypes.POINTER(_PMC), w.DWORD]
        f.restype = w.BOOL
        _K32 = (k, f)
    return _K32


def _read_mem():
    try:
        k, f = _meminfo()
        p = _PMC()
        p.cb = ctypes.sizeof(_PMC)
        if not f(k.GetCurrentProcess(), ctypes.byref(p), p.cb):
            return 0.0, 0.0
        return p.PeakWorkingSetSize / 1048576.0, p.WorkingSetSize / 1048576.0
    except Exception:
        return 0.0, 0.0


def peak_memory_mb() -> float:
    return _read_mem()[0]


def current_memory_mb() -> float:
    return _read_mem()[1]


def load_vocab(root: str, spec: dict) -> dict:
    """统计该模型「真正能念」的汉字：
    - chars：在 lexicon 里有条目的汉字
    - bad：有词条，但音素里含 tokens.txt 不认识的符号（会被悄悄丢掉 → 吞字/怪音）
    """
    tokens = set()
    if spec.get("tokens"):
        path = os.path.join(root, spec["tokens"])
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8", errors="ignore") as fh:
                for line in fh:
                    parts = line.split()
                    if parts:
                        tokens.add(parts[0])
    lex_rel = spec.get("lexicon") or ""
    if not lex_rel and os.path.exists(os.path.join(root, "lexicon.txt")):
        lex_rel = "lexicon.txt"
    chars, bad, words = set(), set(), set()
    for rel in [x for x in lex_rel.split(",") if x]:
        path = os.path.join(root, rel)
        if not os.path.exists(path):
            continue
        with open(path, "r", encoding="utf-8", errors="ignore") as fh:
            for line in fh:
                parts = line.split()
                if not parts:
                    continue
                ch = parts[0]
                if len(ch) == 1 and "\u4e00" <= ch <= "\u9fff":
                    chars.add(ch)
                    if tokens:
                        # 中文词条里偶尔夹着声调数字（MeloTTS 词典："一 y i 1 1"），引擎按声调处理，不算坏音素
                        phones = [p for p in parts[1:] if not p.isdigit()]
                        if any(p not in tokens for p in phones):
                            bad.add(ch)
                elif EN_WORD_RE.fullmatch(ch):
                    words.add(ch.lower())
                elif ch.lower() in ("sp", "unk") or ch.isdigit():
                    continue
                elif EN_WORD_RE.fullmatch(ch.lower()):
                    words.add(ch.lower())
    if not chars:
        for t in tokens:
            if len(t) == 1 and "\u4e00" <= t <= "\u9fff":
                chars.add(t)
    return {"chars": chars, "bad": bad, "tokens": tokens, "words": words,
            "lang": spec.get("lang") or "zh"}


def count_oov(vocab: dict, text: str, lang: str = None) -> tuple:
    """返回 (缺口单位数, 缺口率, 去重后的问题字/词, 逐字标记)。

    中文按汉字、英文按单词统计；逐字标记：(下标, 字, 类型)，类型 drop = 词表里没有、
    整字/整词被静默丢掉；weak = 有词条但音素里有 tokens.txt 不认的符号，读音会残（仅中文）。
    英文单词的每个字母都带上同一标记，界面按字符染色即可整词变红。
    """
    lang = lang or vocab.get("lang") or "zh"
    chars = vocab.get("chars") or set()
    bad = vocab.get("bad") or set()
    marks = []
    total = 0
    n_bad = 0
    for i, c in enumerate(text):
        if "\u4e00" <= c <= "\u9fff":
            total += 1
            if chars and c not in chars:
                marks.append({"i": i, "ch": c, "kind": "drop"})
                n_bad += 1
            elif c in bad:
                marks.append({"i": i, "ch": c, "kind": "weak"})
                n_bad += 1
    if lang in ("en", "mix"):
        pool = vocab.get("words") or set()
        if not pool:
            pool = en_dict()
        if pool:
            for m in EN_WORD_RE.finditer(text):
                w = m.group(0)
                total += 1
                if w.lower() not in pool:
                    n_bad += 1
                    for i in range(m.start(), m.end()):
                        marks.append({"i": i, "ch": text[i], "kind": "drop", "word": w})
    if total == 0 or n_bad == 0:
        return 0, 0.0, [], []
    marks.sort(key=lambda x: x["i"])
    seen, missing = set(), []
    for m in marks:
        key = m.get("word") or m["ch"]
        if key.lower() not in seen:
            seen.add(key.lower())
            missing.append(key)
    rate = n_bad / total
    return n_bad, rate, missing[:16], marks


def gap_score(rate: float) -> tuple:
    """按缺口率给该条文本打分（100 分制）与等级。"""
    score = round(max(0.0, 100.0 * (1.0 - rate)), 1)
    if score >= 99.5:
        grade = "A"
    elif score >= 97:
        grade = "B"
    elif score >= 92:
        grade = "C"
    else:
        grade = "D"
    return score, grade


def truncation_risk(samples, sr: int, chars: int) -> bool:
    """同时满足两条才算截断：① 时长短于「应得时长」的 85%（中文约 0.22 秒/字）
    ② 结尾 40 毫秒仍有接近满幅的能量（正常朗读句尾会收气/静音）。"""
    if not sr or chars <= 0 or len(samples) == 0:
        return False
    dur = len(samples) / sr
    if dur >= chars * 0.22 * 0.85:
        return False
    tail = np.abs(samples[-max(1, int(sr * 0.04)):])
    body = np.abs(samples)
    ref = float(np.percentile(body, 95)) if len(body) else 0.0
    return float(np.mean(tail)) > ref * 0.35


def params_estimate(path: str, quantized: bool) -> float:
    try:
        size = os.path.getsize(path)
    except Exception:
        return 0.0
    return size / (1.0 if quantized else 4.0) / 1e6


def is_quantized(name: str) -> bool:
    n = name.lower()
    return "int8" in n or "quant" in n


def bench_model(root: str, spec: dict, texts: list, threads: int = 4, repeats: int = 1,
                progress=None, cancel: threading.Event = None) -> dict:
    """texts: [(标题, 文本)]；返回可直接入库的测评结果。"""
    variant = spec["variants"][0] if spec.get("variants") else ""
    err = engine.ensure_ready(root, spec)
    if err:
        return {"ok": False, "error": err}
    # 首选变体（通常是 int8）加载失败 / 没声音时，自动换同目录下一个变体再评
    tts, last_err = None, ""
    for v in spec.get("variants", []):
        try:
            cand = engine.get_tts(root, spec, v, threads)
            tts, variant = cand, v
            break
        except Exception as e:
            last_err = str(e)
    if tts is None:
        return {"ok": False, "error": last_err or "模型没有可用的 ONNX 变体"}
    vocab = load_vocab(root, spec)
    lang = spec.get("lang") or vocab.get("lang") or "zh"

    rows = []
    for idx, (title, text) in enumerate(texts):
        if cancel is not None and cancel.is_set():
            break
        if progress:
            progress(idx, len(texts), title)
        t0 = time.time()
        samples, sr = engine.synthesize(tts, text, 0, 1.0, None, cancel, lang=lang)
        total = time.time() - t0
        if cancel is not None and cancel.is_set():
            break
        q = engine.synth_quality(samples, sr)
        if q:
            return {"ok": False, "error": f"{title}：{q}"}
        dur = len(samples) / sr if sr else 0
        norm = engine.normalize_text(text, lang)
        oov_n, oov_rate, oov_chars, marks = count_oov(vocab, norm, lang)
        gscore, grade = gap_score(oov_rate)
        rows.append({
            "title": title, "chars": len(norm), "dur": dur,
            "gen": total, "rtf": total / dur if dur else 0,
            "cps": (len(norm) / dur) if dur else 0,
            "oov": oov_n, "oov_rate": oov_rate, "oov_chars": oov_chars,
            "oov_marks": marks, "text": norm, "src": text,
            "gap_score": gscore, "grade": grade,
            "trunc": truncation_risk(samples, sr, len(norm) if lang == "zh" else len(norm) / 3.5),
        })

    # 首字延迟单独测一次：用最短的文本，记录首个音频块时间
    if cancel is not None and cancel.is_set():
        return {"ok": False, "cancelled": True, "error": "已取消"}
    if not rows:
        return {"ok": False, "error": "没有可测评的文本"}
    ttfa = 0.0
    if texts:
        short = min(texts, key=lambda x: len(x[1]))
        t0 = time.time()
        holder = {"t": None}

        def cb2(p):                       # engine.synthesize 的进度回调只接收一个进度参数
            if holder["t"] is None:
                holder["t"] = time.time()

        s_ttfa, sr_ttfa = engine.synthesize(tts, short[1], 0, 1.0, cb2, cancel, lang=lang)
        if s_ttfa is None or len(s_ttfa) == 0:
            ttfa = time.time() - t0
        else:
            ttfa = (holder["t"] - t0) if holder["t"] else (time.time() - t0)

    stability = 0.0
    if repeats >= 2 and texts:
        durs = []
        for _ in range(repeats):
            s, sr = engine.synthesize(tts, texts[0][1], 0, 1.0, None, cancel, lang=lang)
            if sr:
                durs.append(len(s) / sr)
        if len(durs) >= 2 and np.mean(durs) > 0:
            stability = float(np.std(durs) / np.mean(durs))

    avg_rtf = float(np.mean([r["rtf"] for r in rows])) if rows else 0.0
    max_rtf = max([r["rtf"] for r in rows], default=0.0)
    avg_oov = float(np.mean([r["oov_rate"] for r in rows])) if rows else 0.0
    trunc_n = sum(1 for r in rows if r["trunc"])
    result = {
        "ok": True, "model": os.path.basename(root), "engine": spec["type"],
        "variant": variant, "sample_rate": tts.sample_rate, "speakers": tts.num_speakers or 1,
        "params_m": round(params_estimate(os.path.join(root, variant), is_quantized(variant)), 2),
        "size_mb": round(spec["total_bytes"] / 1e6, 1),
        "rtf_avg": round(avg_rtf, 3), "rtf_max": round(max_rtf, 3),
        "cps_avg": round(float(np.mean([r["cps"] for r in rows])), 2) if rows and all(r["cps"] for r in rows) else 0.0,
        "ttfa_ms": int(ttfa * 1000), "oov_rate": round(avg_oov, 4),
        "oov_score": round(max(0.0, 100.0 * (1.0 - avg_oov)), 1),
        "oov_words": sorted({c for r in rows for c in r.get("oov_chars", [])}),
        "trunc": trunc_n, "stability": round(stability, 4),
        "mem_mb": round(peak_memory_mb(), 1), "threads": threads,
        "rows": rows, "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
        "texts": len(rows), "lang": lang,
    }
    return result


RESULTS_PATH = os.path.join(config.app_root(), "data", "bench_results.json")


def load_results() -> dict:
    try:
        with open(RESULTS_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_result(key: str, result: dict):
    data = load_results()
    data[key] = result
    os.makedirs(os.path.dirname(RESULTS_PATH), exist_ok=True)
    with open(RESULTS_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
