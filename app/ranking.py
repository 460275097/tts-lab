"""排行榜：综合分、盲听 Elo、导出 HTML 报告。"""
import html
import json
import os
import time

from . import catalog, config, envs, license

ELO_PATH = os.path.join(config.app_root(), "data", "elo.json")
META_PATH = os.path.join(config.app_root(), "data", "meta_cache.json")

WEIGHTS = {"speed": 0.25, "accuracy": 0.25, "stability": 0.15, "light": 0.15, "elo": 0.20}


def load_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def save_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)


def load_elo() -> dict:
    return load_json(ELO_PATH, {"ratings": {}, "pairs": []})


def elo_update(name_a: str, name_b: str, winner: str) -> dict:
    data = load_elo()
    r = data["ratings"]
    ra = r.get(name_a, 1500.0)
    rb = r.get(name_b, 1500.0)
    ea = 1.0 / (1.0 + 10 ** ((rb - ra) / 400.0))
    sa = 1.0 if winner == "a" else 0.0 if winner == "b" else 0.5
    k = 32
    r[name_a] = round(ra + k * (sa - ea), 1)
    r[name_b] = round(rb + k * ((1 - sa) - (1 - ea)), 1)
    data["pairs"].append({"a": name_a, "b": name_b, "winner": winner, "ts": time.strftime("%Y-%m-%d %H:%M")})
    save_json(ELO_PATH, data)
    return data


def score_row(bench: dict, elo_value: float, elo_span: float) -> float:
    if not bench or not bench.get("ok"):
        return 0.0
    rtf = bench["rtf_avg"]
    speed = 1.0 / (1.0 + max(rtf, 0.01))
    acc = 1.0 - min(bench.get("oov_rate", 0.0) * 3, 1.0)
    stab = 1.0 - min(bench.get("stability", 0.0) * 20, 1.0)
    light = 1.0 - min(bench.get("size_mb", 0) / 500.0, 1.0)
    elo = 0.5 if elo_span <= 0 else max(0.0, min(1.0, (elo_value - 1400) / elo_span))
    val = (WEIGHTS["speed"] * speed + WEIGHTS["accuracy"] * acc +
           WEIGHTS["stability"] * stab + WEIGHTS["light"] * light + WEIGHTS["elo"] * elo)
    return round(val * 100, 1)


def build_rows(results: dict, downloaded_names=None, only_github=False, scope="zh"):
    """合并目录 + 测评结果，输出排行榜行。

    scope="zh"（默认）只看中文模型；scope="enmix" 只看英文与中英混合模型；scope="all" 全部。
    """
    elo = load_elo().get("ratings", {})
    elo_max = max(elo.values(), default=1500.0)
    elo_span = max(elo_max - 1400.0, 1.0)
    rows = []
    used = set()
    try:
        from .downloader import dir_from_repo as _dir_from_repo
    except Exception:
        _dir_from_repo = None
    for entry in catalog.ALL:
        if scope != "all" and not catalog.in_scope(entry, scope):
            continue
        is_gh = entry["id"].startswith("gh-")
        if only_github and not is_gh:
            continue
        bench = {}
        keys = [entry["name"], entry["repo"], entry["repo"].split("#")[0].split("/")[-1]]
        if _dir_from_repo is not None:
            try:
                keys.append(_dir_from_repo(entry["repo"]))
            except Exception:
                pass
        for key in keys:
            if key in results and results[key].get("ok"):
                bench = results[key]
                used.add(key)
                break
        lic = license.classify(entry.get("license", ""))
        row = {
            "name": entry["name"], "repo": entry["repo"], "url": catalog.repo_url(entry),
            "env": envs.of(entry["id"]),
            "env_label": envs.badge(entry["id"]),
            "engine": entry.get("engine", ""), "backbone": entry.get("backbone", ""),
            "sr": entry.get("sr", "—"), "speakers": entry.get("speakers", "—"),
            "size": entry.get("size_text", ""), "size_mb": entry.get("size_mb", 0),
            "rtf": bench.get("rtf_avg") if bench.get("ok") else entry.get("rtf4"),
            "ttfa": bench.get("ttfa_ms") if bench.get("ok") else None,
            "oov": bench.get("oov_rate") if bench.get("ok") else None,
            "oov_score": bench.get("oov_score") if bench.get("ok") else None,
            "gap_words": bench.get("oov_words") if bench.get("ok") else None,
            "params": bench.get("params_m") if bench.get("ok") else None,
            "stars": entry.get("stars", 0),
            "short": entry.get("shortcoming", "") or entry.get("positioning", ""),
            "positioning": entry.get("positioning", ""),
            "deploy": entry.get("deploy") or {"exe": "✅", "apk": "✅", "web": "✅"},
            "deploy_note": entry.get("deploy_note", "sherpa-onnx 三端官方运行时"),
            "license": lic, "bench": bench if bench.get("ok") else None,
            "elo": _elo_of(elo, entry),
            "is_github": is_gh,
            "lang": catalog.lang_of(entry),
            "lang_label": catalog.LANG_LABEL.get(catalog.lang_of(entry), "中文"),
        }
        row["score"] = score_row(row["bench"], row["elo"] or 1500.0, elo_span) if row["bench"] else None
        rows.append(row)

    # 不在内置档案里、但已下载并跑过测评的模型（用户自己粘贴的仓库）：按实测结果补进榜里，避免「测了却不上榜」
    if not only_github:
        try:
            from . import downloader as _dl
        except Exception:
            _dl = None
        for key, res in (results or {}).items():
            if key in used or not isinstance(res, dict) or not res.get("ok"):
                continue
            lang = res.get("lang") or "zh"
            if scope == "zh" and lang != "zh":
                continue
            if scope == "enmix" and lang == "zh":
                continue
            repo = ""
            if _dl is not None:
                try:
                    cands = _dl.guess_repo(key)
                    repo = cands[0] if cands else ""
                except Exception:
                    repo = ""
            repo = repo or key
            url = catalog.url_for_repo(repo) if "/" in repo else ""
            envinfo = envs.of_runtime(key, True)
            lic = license.classify(res.get("license") or "")
            size_mb = res.get("size_mb") or 0
            name = res.get("model") or key
            pseudo = {"name": key, "repo": repo}
            row = {
                "name": name, "repo": repo, "url": url,
                "env": envinfo, "env_label": envinfo["label"],
                "engine": res.get("engine", ""), "backbone": "下载后自动识别的 ONNX 模型（非内置档案）",
                "sr": f"{res.get('sample_rate', '—')} Hz", "speakers": f"{res.get('speakers', 1) or 1}",
                "size": f"{size_mb:.1f} MB" if size_mb else "—", "size_mb": size_mb,
                "rtf": res.get("rtf_avg"), "ttfa": res.get("ttfa_ms"), "oov": res.get("oov_rate"),
                "oov_score": res.get("oov_score"), "gap_words": res.get("oov_words"),
                "params": res.get("params_m"), "stars": 0,
                "short": "不在内置档案里的自选模型；分数为本机实测结果。",
                "positioning": "用户自选模型（粘贴仓库下载）· 按实测数据上榜",
                "deploy": {"exe": "✅", "apk": "⚠️", "web": "⚠️"},
                "deploy_note": "EXE 已实测可跑；APK/WEB 取决于模型类型与 sherpa-onnx 官方运行时支持",
                "license": lic, "bench": res, "elo": _elo_of(elo, pseudo),
                "is_github": False, "lang": lang,
                "lang_label": catalog.LANG_LABEL.get(lang, "中文"),
            }
            row["score"] = score_row(row["bench"], row["elo"] or 1500.0, elo_span)
            rows.append(row)

    rows.sort(key=lambda r: (-(r["score"] or -1), -r["stars"]))
    return rows


def _elo_of(ratings: dict, entry: dict):
    for key in (entry["name"], entry["repo"], entry["repo"].split("#")[0].split("/")[-1]):
        if key in ratings:
            return ratings[key]
    return None


def deploy_text(d) -> str:
    s = f"EXE {d.get('exe', '—')} / APK {d.get('apk', '—')} / WEB {d.get('web', '—')}"
    return s


def export_gaps_html(path: str, results: dict, title="读音缺口对照报告"):
    """把每个模型每条文本里被吞掉/读残的字用颜色标出来。"""
    blocks = []
    for key, res in results.items():
        if not res.get("ok"):
            continue
        rows = res.get("rows", [])
        if not rows:
            continue
        head = (f"<h2>{html.escape(res.get('model', key))}</h2>"
                f"<div class='meta'>引擎 {html.escape(str(res.get('engine')))}　｜　"
                f"采样率 {res.get('sample_rate')} Hz　｜　缺口率 {(res.get('oov_rate', 0) * 100):.1f}%　｜　"
                f"缺口得分 {res.get('oov_score', 0)}　｜　"
                f"问题字：{html.escape('、'.join(res.get('oov_words') or []) or '无')}</div>")
        blocks.append(head)
        for r in rows:
            marks = {m["i"]: m["kind"] for m in r.get("oov_marks", [])}
            text = r.get("text") or r.get("src") or ""
            out = []
            for i, ch in enumerate(text):
                kind = marks.get(i)
                if kind == "drop":
                    out.append(f"<span class='drop' title='词表无此字，会被静默丢弃'>{html.escape(ch)}</span>")
                elif kind == "weak":
                    out.append(f"<span class='weak' title='音素不被 tokens.txt 识别，读会残'>{html.escape(ch)}</span>")
                else:
                    out.append(html.escape(ch))
            blocks.append(
                f"<div class='item'><div class='t'>{html.escape(r.get('title', ''))}"
                f"<span class='sc'>缺口得分 {r.get('gap_score', 100)}（{r.get('grade', 'A')}）　"
                f"{r.get('oov', 0)} 字受影响 / 共 {r.get('chars', 0)} 字</span></div>"
                f"<div class='txt'>{''.join(out)}</div></div>")

    page = f"""<!doctype html><html lang="zh"><meta charset="utf-8">
<title>{html.escape(title)}</title>
<style>
body{{font-family:"Microsoft YaHei UI",system-ui;background:#f6f7fb;margin:26px;color:#111;line-height:1.9}}
h1{{font-size:21px;margin-bottom:4px}} h2{{font-size:16px;margin:26px 0 4px;color:#1f2937}}
.sub,.meta{{color:#666;font-size:12px;margin-bottom:10px}}
.item{{background:#fff;border-radius:8px;padding:10px 14px;margin:8px 0;box-shadow:0 1px 3px rgba(0,0,0,.06)}}
.t{{font-size:12px;color:#374151;font-weight:700;margin-bottom:4px}}
.sc{{font-weight:400;color:#6b7280;margin-left:10px}}
.txt{{font-size:14px}}
.drop{{background:#ffd5d5;color:#b91c1c;font-weight:700;padding:0 2px;border-radius:3px}}
.weak{{background:#ffe8bf;color:#92400e;padding:0 2px;border-radius:3px}}
.legend{{font-size:12px;color:#444;margin:6px 0 14px}}
</style>
<h1>{html.escape(title)}</h1>
<div class="sub">生成时间 {time.strftime('%Y-%m-%d %H:%M')}　｜　共 {len(blocks)} 段记录</div>
<div class="legend">红底 = 词表里没有这个字，会被静默丢掉（听的时候常常察觉不到）；
橙底 = 有词条但音素里有 tokens.txt 不认识的符号，会读残或带杂音；无底色 = 正常。
缺口得分 = 100 ×（1 − 受影响字数 / 汉字数）。</div>
{''.join(blocks)}
</html>"""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(page)
    return path


def export_csv(path: str, rows: list):
    import csv
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["排名", "模型", "仓库", "引擎", "底座", "采样率", "音色", "体积", "RTF(4线程)",
                    "参数M", "OOV分", "缺口字", "三端", "环境要求", "商用", "许可", "★",
                    "综合分", "Elo", "短板/定位", "地址"])
        for i, r in enumerate(rows, 1):
            b = r["bench"] or {}
            w.writerow([i, r["name"], r["repo"], r["engine"], r["backbone"], r["sr"], r["speakers"],
                        r["size"], "" if r["rtf"] is None else round(r["rtf"], 2),
                        "" if r["params"] is None else round(r["params"], 1),
                        b.get("oov_score", ""), "、".join(b.get("oov_words") or []),
                        deploy_text(r["deploy"]), r.get("env_label", ""),
                        r["license"]["level"], r["license"]["spdx"],
                        r["stars"] or "", "" if r["score"] is None else r["score"],
                        r["elo"] or "", r["short"], r["url"]])
    return path


def export_html(path: str, rows: list, title="中文朗读模型评测报告"):
    def cell(v):
        return html.escape("" if v is None else str(v))

    body = []
    for i, r in enumerate(rows, 1):
        rtf_txt = "—" if r["rtf"] is None else f"{r['rtf']:.2f}"
        param_txt = "—" if r["params"] is None else f"{r['params']:.1f}"
        score_txt = "—" if r["score"] is None else f"{r['score']:.1f}"
        body.append(
            "<tr>"
            f"<td>{i}</td><td><b>{cell(r['name'])}</b><div class='repo'>{cell(r['repo'])}</div></td>"
            f"<td>{cell(r.get('lang_label', ''))}</td>"
            f"<td>{cell(r['engine'])}</td><td>{cell(r['backbone'])}</td>"
            f"<td>{cell(r['sr'])}</td><td>{cell(r['speakers'])}</td><td>{cell(r['size'])}</td>"
            f"<td>{rtf_txt}</td><td>{param_txt}</td>"
            f"<td>{cell(deploy_text(r['deploy']))}</td>"
            f"<td class='lic-{r['license']['badge']}'>{cell(r['license']['level'])}<div class='repo'>{cell(r['license']['spdx'])}</div></td>"
            f"<td>{score_txt}</td>"
            f"<td>{cell(r['short'])}</td></tr>")

    page = f"""<!doctype html><html lang="zh"><meta charset="utf-8">
<title>{html.escape(title)}</title>
<style>
body{{font-family:"Microsoft YaHei UI",system-ui;background:#f6f7fb;margin:24px;color:#111}}
h1{{font-size:22px;margin-bottom:4px}} .sub{{color:#666;font-size:12px;margin-bottom:16px}}
table{{border-collapse:collapse;width:100%;background:#fff;font-size:12px;
box-shadow:0 1px 3px rgba(0,0,0,.08);border-radius:8px;overflow:hidden}}
th{{background:#1f2937;color:#fff;text-align:left;padding:8px 6px;font-weight:600;white-space:nowrap}}
td{{padding:7px 6px;border-top:1px solid #eee;vertical-align:top}}
.repo{{color:#888;font-size:10px;word-break:break-all}}
.lic-绿{{color:#15803d;font-weight:700}} .lic-橙{{color:#b45309;font-weight:700}}
.lic-红{{color:#b91c1c;font-weight:700}} .lic-灰{{color:#6b7280}}
.note{{margin-top:14px;color:#666;font-size:11px;line-height:1.7}}
</style>
<h1>{html.escape(title)}</h1>
<div class="sub">生成时间 {time.strftime('%Y-%m-%d %H:%M')}　｜　RTF = 合成耗时/音频时长，越小越快；综合分 = 速度25% + 准确25% + 稳定15% + 轻量15% + 盲听Elo20%</div>
<table><thead><tr>
<th>#</th><th>模型 / 仓库</th><th>语言</th><th>引擎</th><th>底座</th><th>采样率</th><th>音色</th><th>体积</th>
<th>RTF(4线程)</th><th>参数量(M)</th><th>三端</th><th>商用</th><th>综合分</th><th>短板 / 定位</th>
</tr></thead><tbody>{''.join(body)}</tbody></table>
<div class="note">说明：参数量由 ONNX 字节数估算（int8≈字节数，fp32≈字节数/4），仅供参考；许可证以仓库 LICENSE 原文为准；
「需人工确认」表示仓库未给出标准 SPDX 标识，商用前必须自行核对权重许可；未测评项目显示「—」。</div>
</html>"""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(page)
    return path
