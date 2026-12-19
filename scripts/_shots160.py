# -*- coding: utf-8 -*-
"""截 v1.6.0 界面：试听台状态列、克隆试听、克隆目录、克隆实测榜、克隆调研榜、参考音库、克隆文本库、支持范围弹窗。"""
import os, sys, time, ctypes
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
from PIL import ImageGrab
from app import ui, player

user32 = ctypes.windll.user32
app = ui.App(); app.geometry("1320x860+0+0"); app.attributes("-topmost", True); app.update(); app.lift(); app.focus_force()

def pump(sec=0.6):
    end = time.time() + sec
    while time.time() < end:
        app.update(); time.sleep(0.03)

def nbs_in(w, acc=None):
    acc = [] if acc is None else acc
    for c in w.winfo_children():
        if c.winfo_class() == "TNotebook":
            acc.append(c)
        nbs_in(c, acc)
    return acc

def raise_win():
    frame = int(app.wm_frame(), 16)
    user32.ShowWindow(frame, 9)
    user32.SetWindowPos(frame, -1, 0, 0, 1320, 860, 0x0040 | 0x0001)
    user32.SetForegroundWindow(frame)
    app.attributes("-topmost", True); app.lift(); app.focus_force()
    pump(0.7)

out = os.path.join(ROOT, "build_tmp")

# 1) 试听台：左栏推荐列表滚到已下载的模型，显示「状态」列
app.nb.select(0); raise_win()
kids = app.tree_preset.get_children()
app.tree_preset.see(kids[8]); app.tree_preset.see(kids[14]); pump(0.3)
app.tree_preset.selection_set(kids[9]); app._on_preset_select(None); pump(0.4)
mk = app.tree_model.get_children()
if mk:
    app.tree_model.see(mk[-1]); app.tree_model.selection_set(mk[-1]); app._on_model_select(None); pump(0.6)
raise_win(); ImageGrab.grab(bbox=(0, 0, 1320, 900)).save(os.path.join(out, "v160_1_tts_status.png"))
print("saved 1")

# 2) 第 7 页签 → 克隆试听：选 Pocket（已下载）真实合成一句
app.nb.select(6); app.clone_nb.select(0); raise_win(); pump(0.4)
disp = ""
for i, d in enumerate(app.cb_clone_model.cget("values")):
    if "Pocket" in str(d) and "int8" in str(d):
        disp = str(d); break
print("pocket disp", disp[:50])
if disp:
    app.clone_model_var.set(disp); app._on_clone_model_pick(None); pump(0.5)
    app.clone_text_cat.set("克隆·英文"); app._clone_fill_texts(); pump(0.3)
    if app.lb_clone_items.curselection():
        app.lb_clone_items.selection_clear(0, "end")
    app.lb_clone_items.selection_set(0); app._on_clone_text_pick(None); pump(0.3)
    app._clone_test_current()
    t0 = time.time()
    n0 = len(app.clone_results)
    while time.time() - t0 < 40 and len(app.clone_results) == n0:
        app.update(); time.sleep(0.05)
    pump(1.2)
    player.stop()
raise_win(); ImageGrab.grab(bbox=(0, 0, 1320, 900)).save(os.path.join(out, "v160_2_clone_audition.png"))
print("saved 2", "clone results", len(app.clone_results))

# 3) 克隆目录（可下载）
app.clone_nb.select(1); raise_win(); pump(0.5)
ImageGrab.grab(bbox=(0, 0, 1320, 900)).save(os.path.join(out, "v160_3_clone_catalog.png"))
print("saved 3", "rows", len(app.tree_clone_cat.get_children()))

# 4) 克隆排行榜：实测榜 / 调研榜
app.clone_nb.select(2); pump(0.4)
nbs = nbs_in(app)
rk = [nb for nb in nbs if nb is not app.nb and nb is not app.clone_nb and any("克隆调研榜" in nb.tab(i, "text") for i in range(nb.index("end")))]
print("rank notebooks", len(rk))
if rk:
    rk[0].select(0); pump(0.4); raise_win()
    ImageGrab.grab(bbox=(0, 0, 1320, 900)).save(os.path.join(out, "v160_4_clone_rank_live.png"))
    print("saved 4", "rank rows", len(app.tree_clone_rank.get_children()))
    rk[0].select(1); pump(0.4); raise_win()
    ImageGrab.grab(bbox=(0, 0, 1320, 900)).save(os.path.join(out, "v160_5_clone_rank_research.png"))
    print("saved 5", "research rows", len(app.tree_clone_research.get_children()))

# 6) 参考音库：选中内置中文女声
app.clone_nb.select(3); pump(0.4)
refs = app.tree_refs.get_children()
if refs:
    app.tree_refs.selection_set(refs[0]); app._on_ref_select(None); pump(0.4)
raise_win(); ImageGrab.grab(bbox=(0, 0, 1320, 900)).save(os.path.join(out, "v160_6_refs.png"))
print("saved 6", "refs", len(refs))

# 7) 克隆文本库
app.clone_nb.select(4); pump(0.4)
if hasattr(app, "ctext_cat") and hasattr(app.ctext_cat, "selection_set"):
    try:
        app.ctext_cat.selection_clear(0, "end"); app.ctext_cat.selection_set(2)
        app.ctext_cat.event_generate("<<ListboxSelect>>"); pump(0.3)
    except Exception as e:
        print("ctext cat warn", e)
if app.lb_ctext_items.size() if hasattr(app.lb_ctext_items, "size") else app.lb_ctext_items.curselection():
    pass
try:
    app.lb_ctext_items.selection_clear(0, "end")
    items = app.lb_ctext_items.get(0, "end")
    if items:
        app.lb_ctext_items.selection_set(0); app._ctext_pick(None); pump(0.3)
except Exception as e:
    print("ctext pick warn", e)
raise_win(); ImageGrab.grab(bbox=(0, 0, 1320, 900)).save(os.path.join(out, "v160_7_clone_texts.png"))
print("saved 7")

# 8) 支持范围弹窗（七类）
app._show_support_scope(); pump(0.6)
tops = [w for w in app.winfo_children() if w.winfo_class() == "Toplevel"]
if tops:
    t = tops[-1]; t.geometry("980x700+20+20"); t.attributes("-topmost", True); t.lift(); pump(0.5)
    ImageGrab.grab(bbox=(10, 10, 1030, 760)).save(os.path.join(out, "v160_8_support.png"))
    t.destroy(); pump(0.2)
print("saved 8")
app.destroy()