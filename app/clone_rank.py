"""克隆 / 声音复刻排行榜（单独一套，不与中文榜、英文/混合榜混排）。

两块：
  · 克隆实测榜：本机实测（ZipVoice 4 档 + Pocket TTS 2 档，以及用户自己下载的其它 ZipVoice/Pocket 模型），
    综合分 = 速度 RTF 20% + 缺口分(OOV) 20% + 音色相似(近似) 20% + 稳定 15% + 轻量 10% + 盲听 Elo 15%；
  · 克隆调研榜：网上公开资料 + GitHub 星标整理（含听不了的仅档案清单），只作选型参考。

实测结果单独存 data/clone_bench.json，绝不写入原来的 data/bench_results.json。
「音色相似」= 参考音与生成音的对数 Mel 谱统计量余弦（clone.color_similarity，纯 numpy 近似指标，非专业说话人向量）。
"""
import json
import os
import threading
import time

import numpy as np

from . import bench, clone, clone_catalog, config, detect, engine, license, ranking

CLONE_BENCH_PATH = os.path.join(config.app_root(), "data", "clone_bench.json")

WEIGHTS = {"speed": 0.20, "accuracy": 0.20, "sim": 0.20, "stability": 0.15, "light": 0.10, "elo": 0.15}


def load_bench() -> dict:
    try:
        with open(CLONE_BENCH_PATH, "r", encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def save_bench(data: dict):
    os.makedirs(os.path.dirname(CLONE_BENCH_PATH), exist_ok=True)
    with open(CLONE_BENCH_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)


def save_result(key: str, res: dict):
    data = load_bench()
    data[key] = res
    save_bench(data)


def score_row(b: dict, elo_value: float = 1500.0, elo_span: float = 300.0):
    """克隆综合分（0–100）；没有实测返回 None。"""
    if not b or not b.get("ok"):
        return None
    rtf = max(float(b.get("rtf_avg", 1.0) or 1.0), 0.01)
    speed = 1.0 / (1.0 + rtf)
    acc = 1.0 - min(float(b.get("oov_rate", 0.0) or 0.0) * 3, 1.0)
    sim = max(0.0, min(1.0, float(b.get("sim_avg", 0.0) or 0.0) / 100.0))
    stab = 1.0 - min(float(b.get("stability", 0.0) or 0.0) * 20, 1.0)
    light = 1.0 - min(float(b.get("size_mb", 0) or 0) / 500.0, 1.0)
    elo = 0.5 if elo_span <= 0 else max(0.0, min(1.0, (elo_value - 1400.0) / elo_span))
    val = (WEIGHTS["speed"] * speed + WEIGHTS["accuracy"] * acc + WEIGHTS["sim"] * sim +
           WEIGHTS["stability"] * stab + WEIGHTS["light"] * light + WEIGHTS["elo"] * elo)
    return round(val * 100.0, 1)


def bench_clone(root: str, spec: dict, texts: list, ref_path: str = "", threads: int = 4,
                repeats: int = 2, progress=None, cancel: threading.Event = None) -> dict:
    """克隆模型实测：在原有客观指标基础上加「音色相似（近似）」——参考音 vs 生成音 log-mel 余弦。

    texts: [(标题, 文本)]；ref_path 为空时用当前选中的克隆参考音（ZipVoice）或内置 Pocket 参考音。
    """
    err = engine.ensure_ready(root, spec)
    if err:
        return {"ok": False, "error": err}
    if spec.get("type") == "zipvoice" and ref_path:
        r = clone.get_ref_by_path(ref_path)
        if r:
            engine.set_clone_ref(r)
    # 参考音样本（用于音色相似分）
    try:
        if spec.get("type") == "pocket":
            rp = engine.pocket_ref_path()
            rtext = engine.POCKET_PROMPT_TEXT
        else:
            r = engine.get_clone_ref()
            rp = r.get("path", "")
            rtext = (r.get("text") or "").strip()
        ref_samples, ref_sr = clone.read_audio(rp) if rp and os.path.exists(rp) else (np.zeros(1, np.float32), 16000)
    except Exception as e:
        return {"ok": False, "error": f"读取参考音失败：{e}"}
    if spec.get("type") == "zipvoice" and not rtext:
        return {"ok": False, "error": "ZipVoice 实测需要参考文本：请在参考音库里给选中的参考音填写逐字文本"}

    tts, last_err, variant = None, "", (spec.get("variants") or [""])[0]
    for v in spec.get("variants", []):
        try:
            tts = engine.get_tts(root, spec, v, threads)
            variant = v
            break
        except Exception as e:
            last_err = str(e)
    if tts is None:
        return {"ok": False, "error": last_err or "模型没有可用的 ONNX 变体"}
    vocab = bench.load_vocab(root, spec)
    lang = spec.get("lang") or "mix"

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
        oov_n, oov_rate, oov_chars, marks = bench.count_oov(vocab, norm, lang)
        gscore, grade = bench.gap_score(oov_rate)
        sim = clone.color_similarity(ref_samples, ref_sr, samples, sr)
        rows.append({
            "title": title, "chars": len(norm), "dur": round(dur, 3), "gen": round(total, 3),
            "rtf": round(total / dur, 3) if dur else 0,
            "oov": oov_n, "oov_rate": round(oov_rate, 4), "oov_chars": oov_chars, "oov_marks": marks,
            "text": norm, "src": text, "gap_score": gscore, "grade": grade,
            "sim": sim, "trunc": bench.truncation_risk(samples, sr, len(norm) if lang != "en" else len(norm) / 3.5),
        })
    if cancel is not None and cancel.is_set():
        return {"ok": False, "cancelled": True, "error": "已取消"}
    if not rows:
        return {"ok": False, "error": "没有可测评的文本"}

    ttfa = 0.0
    try:
        short = min(texts, key=lambda x: len(x[1]))
        t0 = time.time()
        holder = {"t": None}

        def cb2(p):
            if holder["t"] is None:
                holder["t"] = time.time()

        engine.synthesize(tts, short[1], 0, 1.0, cb2, cancel, lang=lang)
        ttfa = (holder["t"] - t0) if holder["t"] else (time.time() - t0)
    except Exception:
        pass

    stability = 0.0
    if repeats >= 2 and texts:
        durs = []
        for _ in range(repeats):
            s, sr = engine.synthesize(tts, texts[0][1], 0, 1.0, None, cancel, lang=lang)
            if sr:
                durs.append(len(s) / sr)
        if len(durs) >= 2 and np.mean(durs) > 0:
            stability = float(np.std(durs) / np.mean(durs))

    avg_rtf = float(np.mean([r["rtf"] for r in rows]))
    avg_oov = float(np.mean([r["oov_rate"] for r in rows]))
    avg_sim = float(np.mean([r["sim"] for r in rows]))
    trunc_n = sum(1 for r in rows if r["trunc"])
    return {
        "ok": True, "model": os.path.basename(root), "engine": spec.get("type", "zipvoice"),
        "variant": variant, "sample_rate": tts.sample_rate, "speakers": "克隆音色",
        "size_mb": round(spec.get("total_bytes", 0) / 1e6, 1),
        "rtf_avg": round(avg_rtf, 3), "rtf_max": round(max(r["rtf"] for r in rows), 3),
        "ttfa_ms": int(ttfa * 1000), "oov_rate": round(avg_oov, 4),
        "oov_score": round(max(0.0, 100.0 * (1.0 - avg_oov)), 1),
        "oov_words": sorted({c for r in rows for c in r.get("oov_chars", [])}),
        "sim_avg": round(avg_sim, 1), "trunc": trunc_n, "stability": round(stability, 4),
        "mem_mb": round(bench.peak_memory_mb(), 1), "threads": threads,
        "ref_id": "", "ref_name": "", "ref_path": rp, "rows": rows,
        "ts": time.strftime("%Y-%m-%d %H:%M:%S"), "texts": len(rows), "lang": lang,
    }


def _elo_of(ratings: dict, names: list):
    for k in names:
        if k and k in ratings:
            return ratings[k]
    return None


def build_rows(scope: str = "all", only_downloaded: bool = False) -> list:
    """克隆实测榜行（只有下载过/实测过的模型才会上榜）。

    scope：all / zh / en / mix（按模型语言筛）
    """
    results = load_bench()
    elo = ranking.load_elo().get("ratings", {})
    elo_max = max(elo.values(), default=1500.0)
    elo_span = max(elo_max - 1400.0, 1500.0 - 1400.0) if elo_max > 1400 else 100.0
    rows, used = [], set()
    for e in clone_catalog.DOWNLOADABLE:
        if scope != "all" and e.get("lang") != scope:
            continue
        b, hit = {}, ""
        keys = [e["dir_name"], e["name"], clone_catalog.tagged_name(e), e["id"]]
        for k in keys:
            if k in results and results[k].get("ok"):
                b, hit = results[k], k
                used.add(k)
                break
        if not b:
            # 也接受 Pocket 在英文榜里已有的实测结果（仅当克隆榜里没有时借用）
            pass
        dl = clone_catalog.is_downloaded(e) or bool(b)
        if only_downloaded and not dl:
            continue
        lic = license.classify(e.get("license", ""))
        row = {
            "id": e["id"], "name": clone_catalog.tagged_name(e), "short_name": e["name"],
            "lang": e.get("lang", "mix"), "lang_label": clone_catalog.LANG_LABEL.get(e.get("lang"), "中英混合克隆"),
            "engine": e.get("engine", ""), "engine_type": e.get("engine_type", ""),
            "backbone": e.get("backbone", ""), "sr": e.get("sr", "24 kHz"), "speakers": e.get("speakers", "克隆音色"),
            "size_mb": e.get("size_mb", 0), "size": e.get("size_text", ""),
            "license": lic, "stars": e.get("stars", 0), "repo": e.get("repo", ""),
            "url": e.get("repo_url") or e.get("weight_url") or "", "repo_url": e.get("repo_url", ""),
            "weight_url": e.get("weight_url", ""),
            "short": e.get("shortcoming", ""), "positioning": e.get("positioning", ""),
            "needs_text": e.get("needs_text", True), "downloadable": True,
            "downloaded": dl, "status": "✅已下载" if dl else "未下载",
            "bench": b if b else None, "elo": _elo_of(elo, [e["dir_name"], e["name"], clone_catalog.tagged_name(e)]),
            "sim": b.get("sim_avg") if b else None,
            "gap": b.get("oov_score") if b else None,
            "rtf": b.get("rtf_avg") if b else e.get("rtf4"),
            "ttfa": b.get("ttfa_ms") if b else None,
            "research_score": clone_catalog.RESEARCH_SCORE.get(e["id"], 70),
            "deploy": {"exe": "✅", "apk": "✅", "web": "✅"},
            "deploy_note": e.get("deploy_note", ""),
            "research": False,
        }
        row["score"] = score_row(b, row["elo"] or 1500.0, 100.0) if b else None
        rows.append(row)
    # 克隆实测结果里不在内置克隆目录的模型（用户自己下载的 zipvoice / pocket）也补进榜
    for key, b in results.items():
        if key in used or not isinstance(b, dict) or not b.get("ok"):
            continue
        lang = "en" if b.get("engine") == "pocket" else (b.get("lang") or "mix")
        if scope != "all" and lang != scope:
            continue
        size_mb = b.get("size_mb") or 0
        envinfo = None
        row = {
            "id": "extra-" + key, "name": f"[克隆·{'英' if lang == 'en' else '混合'}] {b.get('model', key)}",
            "short_name": b.get("model", key), "lang": lang,
            "lang_label": clone_catalog.LANG_LABEL.get(lang, "中英混合克隆"),
            "engine": detect.ENGINE_LABEL.get(b.get("engine"), "克隆模型"),
            "engine_type": b.get("engine", "zipvoice"),
            "backbone": "下载后自动识别的 ONNX 克隆模型（非内置克隆目录）",
            "sr": f"{b.get('sample_rate', 24000)} Hz", "speakers": "克隆音色",
            "size_mb": size_mb, "size": f"{size_mb:.1f} MB", "license": license.classify(""),
            "stars": 0, "repo": key, "url": "", "repo_url": "", "weight_url": "",
            "short": "不在内置克隆目录里的自选克隆模型；分数为本机实测结果。",
            "positioning": "用户自选模型 · 按实测数据上榜", "needs_text": b.get("engine") != "pocket",
            "downloadable": False, "downloaded": True, "status": "✅已下载",
            "bench": b, "elo": _elo_of(elo, [key]), "sim": b.get("sim_avg"),
            "gap": b.get("oov_score"), "rtf": b.get("rtf_avg"), "ttfa": b.get("ttfa_ms"),
            "research_score": 0, "deploy": {"exe": "✅", "apk": "⚠️", "web": "⚠️"},
            "deploy_note": "EXE 已实测可跑", "research": False,
        }
        row["score"] = score_row(b, row["elo"] or 1500.0, 100.0)
        rows.append(row)
    rows.sort(key=lambda r: (-(r["score"] if r["score"] is not None else -1), -r["research_score"], -r["stars"]))
    return rows


def research_rows(scope: str = "all") -> list:
    """克隆调研榜：可下载 6 档 + 仅档案（听不了）17 条，按调研分排序。"""
    rows = []
    for e in clone_catalog.DOWNLOADABLE:
        if scope != "all" and e.get("lang") != scope:
            continue
        rows.append({
            "name": clone_catalog.tagged_name(e), "lang": e.get("lang", "mix"),
            "lang_label": clone_catalog.LANG_LABEL.get(e.get("lang"), "中英混合克隆"),
            "kind": e.get("engine", ""), "stars": e.get("stars", 0), "license": e.get("license", ""),
            "size": e.get("size_text", ""), "score": clone_catalog.RESEARCH_SCORE.get(e["id"], 70),
            "local": True, "downloaded": clone_catalog.is_downloaded(e),
            "local_label": ("✅已下载" if clone_catalog.is_downloaded(e) else "可下载（克隆目录）"),
            "url": e.get("repo_url") or e.get("weight_url", ""), "detail": _downloadable_detail(e),
            "research": True,
        })
    for e in clone_catalog.ARCHIVE_ONLY:
        if scope != "all" and e.get("lang") != scope:
            continue
        rows.append({
            "name": f"[克隆·{'英' if e.get('lang') == 'en' else '混合'}] {e['name']}", "lang": e.get("lang", "mix"),
            "lang_label": e.get("lang_label", "中英混合克隆"), "kind": e.get("kind", ""),
            "stars": e.get("stars", 0), "license": e.get("license", ""), "size": e.get("size", ""),
            "score": e.get("score", 0), "local": False, "downloaded": False,
            "local_label": "❌仅档案·听不了", "url": e.get("url", ""),
            "detail": _archive_detail(e), "research": True,
        })
    rows.sort(key=lambda r: (-r["score"], -r["stars"]))
    return rows


def _downloadable_detail(e: dict) -> str:
    return "\n".join([
        f"{clone_catalog.tagged_name(e)}　｜　{clone_catalog.LANG_LABEL.get(e.get('lang'), '')}",
        f"引擎：{e.get('engine')}　｜　底座：{e.get('backbone')}",
        f"采样率：{e.get('sr')}　｜　音色：{e.get('speakers')}",
        f"体积：{e.get('size_text')}",
        f"参考音要求：{'参考音频 wav + 这段音频的逐字文本（缺一不可）' if e.get('needs_text') else '只需要参考音频 wav，不需要文本'}",
        f"下载地址：{e.get('archive')}",
        f"代码仓库：{e.get('repo_url')}",
        f"调研分：{clone_catalog.RESEARCH_SCORE.get(e.get('id'), 70)}（自然度/音色还原/中文/轻量/热度/许可综合参考，不是本机实测）",
        f"定位：{e.get('positioning', '')}",
        f"短板：{e.get('shortcoming', '')}",
        f"三端：EXE ✅ / APK ✅ / WEB ✅（{e.get('deploy_note', '')}）",
        "说明：本软件（sherpa-onnx ONNX 路径）下载后即可试听；首次会在 models/_shared 下载共享的 vocos_24khz.onnx（约 52 MB）与 lexicon-en-us.txt（约 6 MB）。" if e.get("engine_type") == "zipvoice" else "说明：Pocket TTS 只需参考音、不需要文本；软件已内置英文参考音，下载后可直接试听。",
    ])


def _archive_detail(e: dict) -> str:
    return "\n".join([
        f"[克隆·{'英' if e.get('lang') == 'en' else '混合'}] {e['name']}（仅档案 · 试听台听不了）",
        f"语言：{e.get('lang_label', '')}　｜　类型：{e.get('kind', '')}",
        f"体积：{e.get('size', '')}　｜　许可：{e.get('license', '')}　｜　GitHub 星标：{e.get('stars', 0)}",
        f"仓库：{e.get('url') or '（暂无公开仓库地址）'}",
        f"调研分：{e.get('score', 0)}",
        f"为什么听不了：{e.get('why', '')}",
        f"备注：{e.get('note', '')}",
        "",
        "说明：这类模型需要 PyTorch / 显卡环境，不是 sherpa-onnx 的 ONNX 结构，EXE 里跑不了；",
        "只作为克隆选型参考。想在软件内直接试听克隆，请用克隆目录里的 ZipVoice / Pocket TTS。",
    ])


def export_csv(path: str, rows: list) -> str:
    import csv
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["排名", "模型", "语言", "引擎", "体积", "RTF", "缺口分", "音色相似(近似)", "稳定抖动%",
                    "综合分", "Elo", "商用许可", "调研分", "状态", "网址"])
        for i, r in enumerate(rows, 1):
            b = r.get("bench") or {}
            w.writerow([i, r["name"], r.get("lang_label", ""), r.get("engine", ""), r.get("size", ""),
                        "" if r.get("rtf") is None else round(r["rtf"], 2),
                        "" if r.get("gap") is None else round(r["gap"], 1),
                        "" if r.get("sim") is None else round(r["sim"], 1),
                        "" if not b else round((b.get("stability") or 0) * 100, 1),
                        "" if r.get("score") is None else round(r["score"], 1),
                        "" if r.get("elo") is None else round(r["elo"]),
                        (r.get("license") or {}).get("level", "") if isinstance(r.get("license"), dict) else r.get("license", ""),
                        r.get("research_score", ""), r.get("status", ""), r.get("url", "")])
    return path