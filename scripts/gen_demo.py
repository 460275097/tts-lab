"""离线生成试听样例：多个模型 × 新闻/小说/朗读/演讲，并生成可点击的本地试听页。"""
import html
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app import config, detect, downloader, engine

OUT = os.path.join(config.app_root(), "outputs", "试听样例")

TEXTS = [
    ("01_新闻", "国务院常务会议部署进一步扩大内需、促进消费的政策措施，要求各地区各部门抓好落实，确保政策红利尽快释放。"),
    ("02_小说", "夜里的风从塬上刮下来，带着黄土的腥气。他蹲在窑洞门口，把最后半块馍掰成两半，一半塞进嘴里，一半留给明天。远处的公路亮着几星灯火，像谁的眼睛，一直没有闭上。"),
    ("03_朗读", "盼望着，盼望着，东风来了，春天的脚步近了。一切都像刚睡醒的样子，欣欣然张开了眼。山朗润起来了，水涨起来了，太阳的脸红起来了。"),
    ("04_演讲", "各位老师、各位同学，大家好！今天我想和大家聊一个很朴素的话题——坚持。坚持不是咬牙硬撑，而是把一件小事重复很多遍，直到它变成你身体的一部分。"),
]

MODELS = [
    ("繁宸VITS_音色0", "models/vits-zh-hf-fanchen-C", 0),
    ("繁宸VITS_音色5", "models/vits-zh-hf-fanchen-C", 5),
    ("繁宸VITS_音色40", "models/vits-zh-hf-fanchen-C", 40),
    ("小雅int8量化", "models/vits-piper-zh_CN-xiao_ya-medium-int8", 0),
    ("Matcha蒸馏", "models/matcha-icefall-zh-baker", 0),
    ("华言x_low轻量", "models/vits-piper-zh_CN-huayan-x_low", 0),
]


def main():
    os.makedirs(OUT, exist_ok=True)
    manifest_path = os.path.join(OUT, "index.json")
    manifest = {}
    if os.path.exists(manifest_path):
        try:
            manifest = json.load(open(manifest_path, encoding="utf-8"))
        except Exception:
            manifest = {}
    if not os.path.isdir(os.path.join(config.app_root(), "models", "vits-piper-zh_CN-huayan-x_low")):
        print("下载华言 x_low …", flush=True)
        downloader.fetch("csukuangfj/vits-piper-zh_CN-huayan-x_low",
                         config.load_settings().get("endpoint", "https://hf-mirror.com"))

    rows = []
    cache = {}
    for mname, rel, sid in MODELS:
        root = os.path.join(config.app_root(), *rel.split("/"))
        if not os.path.isdir(root):
            print("跳过（不存在）", mname, flush=True)
            continue
        spec = detect.detect(root)
        err = engine.ensure_ready(root, spec)
        if err:
            print("跳过", mname, err, flush=True)
            continue
        key = root
        if key not in cache:
            cache[key] = engine.get_tts(root, spec, spec["variants"][0], 4)
        tts = cache[key]
        for tid, text in TEXTS:
            fn = f"{mname}_{tid}.wav"
            path = os.path.join(OUT, fn)
            if fn in manifest and os.path.exists(path) and os.path.getsize(path) > 1000:
                item = manifest[fn]
                print("已存在，跳过", fn, flush=True)
                rows.append((mname, tid, fn, item["dur"], item["rtf"], item["sr"]))
                continue
            t0 = time.time()
            samples, sr = engine.synthesize(tts, text, sid, 1.0)
            dur = len(samples) / sr
            engine.save_wav(samples, sr, path)
            dt = time.time() - t0
            manifest[fn] = {"dur": dur, "rtf": dt / dur, "sr": sr, "model": mname, "text": tid}
            with open(manifest_path, "w", encoding="utf-8") as f:
                json.dump(manifest, f, ensure_ascii=False, indent=1)
            print(f"{fn}  {dur:.1f}s  rtf={dt / dur:.2f}", flush=True)
            rows.append((mname, tid, fn, dur, dt / dur, sr))

    body = "\n".join(
        f'<div class="card"><div class="meta"><b>{html.escape(m)}</b> · {html.escape(t)}'
        f' · {dur:.1f}s · RTF {rtf:.2f} · {sr} Hz</div>'
        f'<audio controls src="{html.escape(fn)}"></audio></div>'
        for m, t, fn, dur, rtf, sr in rows)
    page = f"""<!doctype html><html lang="zh"><meta charset="utf-8">
<title>中文朗读模型试听样例</title>
<style>
body{{background:#f6f7fb;font-family:"Microsoft YaHei UI",system-ui;margin:24px;color:#111}}
h1{{font-size:20px}} .tip{{color:#666;font-size:13px;margin-bottom:16px}}
.card{{background:#fff;border-radius:10px;padding:12px 14px;margin:10px 0;
box-shadow:0 1px 3px rgba(0,0,0,.08);max-width:720px}}
.meta{{font-size:13px;color:#333;margin-bottom:6px}}
audio{{width:100%}}
</style>
<h1>中文朗读模型试听样例</h1>
<div class="tip">共 {len(rows)} 条，全部由本机实际合成。顺序：同一个模型依次念 新闻 / 小说 / 朗读 / 演讲。</div>
{body}
</html>"""
    with open(os.path.join(OUT, "试听样例.html"), "w", encoding="utf-8") as f:
        f.write(page)
    print("DONE", len(rows))


if __name__ == "__main__":
    main()
