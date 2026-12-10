"""客观测评：速度、首字延迟、内存、词表覆盖率（OOV）、结尾截断、稳定性。"""
import ctypes
import json
import os
import threading
import time

import numpy as np

from . import config, engine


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
    chars, bad = set(), set()
    for rel in [x for x in (spec.get("lexicon") or "").split(",") if x]:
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
                    if tokens and any(p not in tokens for p in parts[1:]):
                        bad.add(ch)
    if not chars:
        for t in tokens:
            if len(t) == 1 and "\u4e00" <= t <= "\u9fff":
                chars.add(t)
    return {"chars": chars, "bad": bad, "tokens": tokens}


def count_oov(vocab: dict, text: str) -> tuple:
    """返回 (缺口字数, 缺口率, 去重后的字, 逐字标记)。

    逐字标记：(下标, 字, 类型)，类型 drop = 词表里没有、整字被静默丢掉；
    weak = 有词条但音素里有 tokens.txt 不认的符号，读音会残。
    """
    chars = vocab.get("chars") or set()
    bad = vocab.get("bad") or set()
    cjk_idx = [i for i, c in enumerate(text) if "\u4e00" <= c <= "\u9fff"]
    if not cjk_idx or not chars:
        return 0, 0.0, [], []
    marks = []
    for i in cjk_idx:
        c = text[i]
        if c not in chars:
            marks.append({"i": i, "ch": c, "kind": "drop"})
        elif c in bad:
            marks.append({"i": i, "ch": c, "kind": "weak"})
    missing = sorted({m["ch"] for m in marks})
    rate = len(marks) / len(cjk_idx)
    return len(marks), rate, missing[:16], marks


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
    variant = spec["variants"][0]
    err = engine.ensure_ready(root, spec)
    if err:
        return {"ok": False, "error": err}
    tts = engine.get_tts(root, spec, variant, threads)
    vocab = load_vocab(root, spec)

    rows = []
    for idx, (title, text) in enumerate(texts):
        if cancel is not None and cancel.is_set():
            break
        if progress:
            progress(idx, len(texts), title)
        t0 = time.time()
        samples, sr = engine.synthesize(tts, text, 0, 1.0, None, cancel)
        total = time.time() - t0
        dur = len(samples) / sr if sr else 0
        norm = engine.normalize_text(text)
        oov_n, oov_rate, oov_chars, marks = count_oov(vocab, norm)
        gscore, grade = gap_score(oov_rate)
        rows.append({
            "title": title, "chars": len(norm), "dur": dur,
            "gen": total, "rtf": total / dur if dur else 0,
            "cps": (len(norm) / dur) if dur else 0,
            "oov": oov_n, "oov_rate": oov_rate, "oov_chars": oov_chars,
            "oov_marks": marks, "text": norm, "src": text,
            "gap_score": gscore, "grade": grade,
            "trunc": truncation_risk(samples, sr, len(norm)),
        })

    # 首字延迟单独测一次：用最短的文本，记录首个音频块时间
    ttfa = 0.0
    if texts:
        short = min(texts, key=lambda x: len(x[1]))
        t0 = time.time()
        holder = {"t": None}

        def cb2(samples, p):
            if holder["t"] is None:
                holder["t"] = time.time()
            return 1

        engine.synthesize(tts, short[1], 0, 1.0, None, cancel)
        ttfa = (holder["t"] - t0) if holder["t"] else (time.time() - t0)

    stability = 0.0
    if repeats >= 2 and texts:
        durs = []
        for _ in range(repeats):
            s, sr = engine.synthesize(tts, texts[0][1], 0, 1.0, None, cancel)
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
        "texts": len(rows),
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
