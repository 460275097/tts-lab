"""一次性跑全量客观测评：已下载的 4 个模型 × 8 段文本，结果入库并导出报告。"""
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.stdout.reconfigure(encoding="utf-8")

from app import bench, detect, ranking, texts

MODELS = [
    "vits-piper-zh_CN-huayan-x_low",
    "vits-piper-zh_CN-xiao_ya-medium-int8",
    "matcha-icefall-zh-baker",
    "vits-zh-hf-fanchen-C",
]

TEXTS = list(texts.LADDER) + texts.TEXTS["新闻标题"][:3]

for name in MODELS:
    root = os.path.join(ROOT, "models", name)
    if not os.path.isdir(root):
        print("skip", name)
        continue
    spec = detect.detect(root)
    if not spec["variants"]:
        print("skip(no onnx)", name)
        continue
    print(f"== {name} ==", flush=True)
    best = None
    for trial in (1, 2):
        t0 = time.time()
        res = bench.bench_model(
            root, spec, TEXTS, threads=4, repeats=2,
            progress=lambda i, n, t: None)
        if not res.get("ok"):
            print("  FAIL:", res.get("error"))
            break
        print(f"   pass{trial}: RTF {res['rtf_avg']}  OOV {res['oov_rate'] * 100:.1f}%  "
              f"截断 {res['trunc']}  抖动 {res['stability'] * 100:.1f}%  "
              f"内存 {res['mem_mb']:.0f}MB  参数 {res['params_m']}M  {time.time() - t0:.0f}s", flush=True)
        if best is None or res["rtf_avg"] < best["rtf_avg"]:
            best = res
    if best:
        best["best_of"] = 2
        bench.save_result(name, best)

rows = ranking.build_rows(bench.load_results())
out = os.path.join(ROOT, "outputs", "中文朗读模型评测报告.html")
ranking.export_html(out, rows)
ranking.export_csv(os.path.join(ROOT, "outputs", "中文朗读模型排行榜.csv"), rows)
gap_html = os.path.join(ROOT, "outputs", "读音缺口对照报告.html")
try:
    ranking.export_gaps_html(gap_html, bench.load_results())
    print("缺口报告：", gap_html)
except Exception as e:
    print("缺口报告导出失败：", e)
print("\n排名：")
for i, r in enumerate([x for x in rows if x["bench"]], 1):
    print(f"{i}. {r['name']:16s} 综合 {r['score']}  RTF {r['rtf']:.2f}  体积 {r['size']}")
print("报告：", out)
