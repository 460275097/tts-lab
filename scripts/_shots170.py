# -*- coding: utf-8 -*-
"""截 v1.7.0 界面：情绪/台词页签（分析+编辑）、情绪试听记录、原生标记对照、参考音库（含 12 段情绪参考音）。"""
import ctypes
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from PIL import ImageGrab  # noqa: E402

from app import player, ui  # noqa: E402

player.play = lambda path: True
user32 = ctypes.windll.user32
app = ui.App()
app.geometry("1320x860+0+0")
app.attributes("-topmost", True)
app.update()
app.lift()
app.focus_force()


def pump(sec=0.6):
    end = time.time() + sec
    while time.time() < end:
        app.update()
        time.sleep(0.03)


def raise_win():
    frame = int(app.wm_frame(), 16)
    user32.ShowWindow(frame, 9)
    user32.SetWindowPos(frame, -1, 0, 0, 1320, 860, 0x0040 | 0x0001)
    user32.SetForegroundWindow(frame)
    app.attributes("-topmost", True)
    app.lift()
    app.focus_force()
    pump(0.7)


out = os.path.join(ROOT, "build_tmp")
os.makedirs(out, exist_ok=True)

# 1) 情绪页签：分析示例文本
app.nb.select(7)
raise_win()
pump(0.4)
vals = app.cb_emo_model.cget("values")
pick = next((d for d in vals if "xiao_ya" in d), vals[0])
app.emo_model_var.set(pick)
app._on_emo_model_pick(None)
app.emo_editor.delete("1.0", "end")
app.emo_editor.insert("1.0", "太好了！我们终于赶上了。天哪，真没想到会在这里遇见你！")
app._emo_analyze()
raise_win()
pump(0.5)
ImageGrab.grab(bbox=(0, 0, 1320, 900)).save(os.path.join(out, "v170_1_emotion_script.png"))

# 2) 真实合成一条 A/B 对照，展示情绪听感记录
app._emo_test("ab")
t0 = time.time()
while time.time() - t0 < 180 and app.busy:
    app.update()
    time.sleep(0.05)
pump(0.8)
raise_win()
pump(0.4)
ImageGrab.grab(bbox=(0, 0, 1320, 900)).save(os.path.join(out, "v170_2_emotion_results.png"))

# 3) 原生标记对照窗口
app._emo_show_native()
app.update()
app.lb_emo_native.selection_clear(0, "end")
app.lb_emo_native.selection_set(0)
app._emo_native_show_index()
app._emo_native_dlg.geometry("1040x640+100+80")
app._emo_native_dlg.attributes("-topmost", True)
app._emo_native_dlg.lift()
app._emo_native_dlg.focus_force()
pump(0.8)
ImageGrab.grab(bbox=(60, 40, 1200, 800)).save(os.path.join(out, "v170_3_native_preview.png"))
app._emo_native_dlg.destroy()
app._emo_native_dlg = None

# 4) 克隆页 → 参考音库（16 段内置，含 12 段情绪参考音）
app.nb.select(6)
app.clone_nb.select(3)
raise_win()
pump(0.6)
kids = app.tree_refs.get_children()
app.tree_refs.see(kids[-1])
app.tree_refs.selection_set(kids[5])
app._on_ref_select(None)
raise_win()
pump(0.5)
ImageGrab.grab(bbox=(0, 0, 1320, 900)).save(os.path.join(out, "v170_4_emotion_refs.png"))
print("saved 4; emo_results =", len(app.emo_results))
app.destroy()