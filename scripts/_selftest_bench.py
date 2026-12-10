import os
import sys
import time
import tkinter as tk

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout.reconfigure(encoding="utf-8")

from app import bench, ranking, texts
from app.ui import App, BlindDialog

app = App()
app.update()

# —— 测评台：只跑 L1 短句，2 个模型 ——
for i, v in enumerate(app.bench_set_vars):
    v.set(i == 0)
app.bench_sets[0] = ("L1 短句（快速自检）", [texts.LADDER[0]])
app.lb_bench.selection_clear(0, "end")
for i, m in enumerate(app.models):
    if i < 2:
        app.lb_bench.selection_set(i)
app.var_repeat.set(2)
app._start_bench()

deadline = time.time() + 180
while time.time() < deadline and (app.busy or app.tree_bench.get_children() == ()):
    app.update()
    time.sleep(0.05)
app.update()

print("bench rows:")
for iid in app.tree_bench.get_children():
    print("  ", app.tree_bench.item(iid)["values"])
print("results stored:", len(bench.load_results()))

# —— 排行榜 ——
app._refresh_rank()
print("rank top3:")
for iid in app.tree_rank.get_children()[:3]:
    print("  ", app.tree_rank.item(iid)["values"])

# —— 导出 ——
app._export_report()
print("report exists:", os.path.exists(os.path.join("outputs", "中文朗读模型评测报告.html")))

# —— 盲听 A/B ——
dlg = BlindDialog(app, app.models[:2], 4, on_result=app._blind_result)
app.blind = dlg
deadline = time.time() + 180
while time.time() < deadline and not dlg.paths:
    app.update()
    time.sleep(0.05)
app.update()
print("blind ready:", bool(dlg.paths), dlg.lbl_status.cget("text"))
if dlg.paths:
    dlg._vote("a")
    app.update()
    print("elo:", ranking.load_elo()["ratings"])

dlg.destroy()
app.destroy()
print("done")
