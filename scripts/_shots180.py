# -*- coding: utf-8 -*-
"""截 v1.8.0 界面：情绪引擎包（B/C 档）子页签、F5-TTS 自检/已过检验、A 档子页签仍在。"""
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
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    pass
app.geometry("1500x940+0+0")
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
    user32.SetWindowPos(frame, -1, 0, 0, 1500, 940, 0x0040 | 0x0001)
    user32.SetForegroundWindow(frame)
    app.attributes("-topmost", True)
    app.lift()
    app.focus_force()
    pump(0.7)


out = os.path.join(ROOT, "build_tmp")
os.makedirs(out, exist_ok=True)

# 1) 第 8 页签 → 子页签 ② 情绪引擎包（列表 / 底座 / 情绪按键 / 实测榜）
app.nb.select(7)
app.emo_nb.select(1)
raise_win()
pump(0.5)
# 先把 A 档脚本准备好，情绪按键才有选中句可套
vals = app.cb_emo_model.cget("values")
pick = next((d for d in vals if "xiao_ya" in d), vals[0])
app.emo_model_var.set(pick)
app._on_emo_model_pick(None)
app.emo_editor.delete("1.0", "end")
app.emo_editor.insert("1.0", "太好了！我们终于赶上了。天哪，真没想到会在这里遇见你！")
app._emo_analyze()
app.emo_nb.select(1)
app._refresh_packs()
kids = app.tree_packs.get_children()
# 选中 F5-TTS（C 档，已过检验）
for k in kids:
    if k == "f5tts":
        app.tree_packs.selection_set(k)
raise_win()
pump(0.6)
ImageGrab.grab(bbox=(0, 0, 1520, 990)).save(os.path.join(out, "v180_1_engine_packs.png"))

# 2) F5-TTS 自检通过信息 + 实测榜
app._pack_check_selected()
t0 = time.time()
while time.time() - t0 < 120:
    app.update()
    if ("自检通过" in str(app.lbl_pack_msg.cget("text"))) or ("自检未通过" in str(app.lbl_pack_msg.cget("text"))):
        break
    time.sleep(0.15)
pump(0.5)
raise_win()
pump(0.4)
ImageGrab.grab(bbox=(0, 0, 1520, 990)).save(os.path.join(out, "v180_2_pack_check.png"))

# 3) 情绪按键套用后回到 ① 情绪脚本（下拉开头能看到 B/C 档引擎包）
app.tree_packs.selection_set("f5tts")
app._pack_apply_emotion("happy")
app.update()
raise_win()
pump(0.5)
ImageGrab.grab(bbox=(0, 0, 1520, 990)).save(os.path.join(out, "v180_3_emotion_script.png"))

print("saved 3; packs =", kids, "bench =", len(app.tree_emo_bench.get_children()),
      "msg =", app.lbl_pack_msg.cget("text")[:120])
app.destroy()
