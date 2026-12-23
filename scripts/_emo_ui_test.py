# -*- coding: utf-8 -*-
"""v1.7.0 情绪 / 台词页签自动化巡检：界面构建 + 分析/编辑/JSON + 原生标记预览 + 中英情绪合成 + A/B + ZipVoice 隔离验证。"""
import json
import os
import sys
import tempfile
import time
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

from app import clone, config, emotion, player, texts  # noqa: E402
from app import ui  # noqa: E402

POPUPS = []


def patch():
    def mk(name, ret):
        def f(*a, **k):
            POPUPS.append((name, str(a[0])[:60] if a else "", str(a[1])[:160] if len(a) > 1 else ""))
            return ret
        return f

    ui.messagebox.showinfo = mk("info", "ok")
    ui.messagebox.showwarning = mk("warn", "ok")
    ui.messagebox.showerror = mk("error", "ok")
    ui.messagebox.askyesno = mk("askyesno", False)
    ui.filedialog.asksaveasfilename = mk("asksave", "")
    ui.filedialog.askopenfilename = mk("askopen", "")
    player.play = lambda path: True


def wait_idle(app, timeout=180):
    t0 = time.time()
    while time.time() - t0 < timeout and app.busy:
        app.update()
        time.sleep(0.05)
    for _ in range(10):
        app.update()
        time.sleep(0.02)


def main():
    patch()
    errs = []
    app = ui.App()
    app.update()

    def chk(name, cond, detail=""):
        print(("PASS " if cond else "FAIL ") + name + ((" · " + str(detail)) if detail != "" else ""))
        if not cond:
            errs.append(name)

    try:
        # 1) 页签与隔离
        chk("页签数=8", len(app.nb.tabs()) == 8, len(app.nb.tabs()))
        chk("第8页签标题含情绪", "情绪" in app.nb.tab(app.nb.tabs()[7], "text"), app.nb.tab(app.nb.tabs()[7], "text"))
        chk("原有已下载模型数不变", len(app.models) >= 30, len(app.models))
        refs = clone.list_refs()
        bi = [r for r in refs if r.get("builtin")]
        emo_refs = [r for r in refs if r.get("emotion")]
        chk("内置参考音=16（4 普通 + 12 情绪）", len(bi) == 16 and len(emo_refs) == 12, (len(bi), len(emo_refs)))
        chk("情绪参考音中英各 6", sum(1 for r in emo_refs if r["lang"] == "zh") == 6
            and sum(1 for r in emo_refs if r["lang"] == "en") == 6, [r["id"] for r in emo_refs])
        chk("情绪参考音均 2-15s", all(clone.MIN_SEC <= float(r["duration"]) <= clone.MAX_SEC for r in emo_refs),
            [(r["id"], r["duration"]) for r in emo_refs])

        # 2) 分析 + 结构
        app.nb.select(7)
        app.update()
        vals = app.cb_emo_model.cget("values")
        chk("情绪页模型下拉非空", len(vals) >= 10, len(vals))
        pick = next((d for d in vals if "xiao_ya" in d), vals[0])
        app.emo_model_var.set(pick)
        app._on_emo_model_pick(None)
        app.emo_editor.delete("1.0", "end")
        app.emo_editor.insert("1.0", "太好了！我们终于赶上了。")
        app._emo_analyze()
        segs = app.emo_segments
        chk("分析出 2 句", len(segs) == 2, [s["text"] for s in segs])
        chk("脚本字段=6 个", all(set(s.keys()) == {"text", "emotion", "intensity", "emphasis", "rate", "pitch"} for s in segs),
            segs)
        chk("情绪可识别（开心/平静等）", all(s["emotion"] in emotion.EMOTIONS for s in segs), [s["emotion"] for s in segs])
        chk("「终于」被标为重读", "终于" in segs[1]["emphasis"], segs[1]["emphasis"])
        chk("脚本表格=2 行", len(app.tree_emo.get_children()) == 2, app.tree_emo.get_children())

        # 3) 编辑 / 重置
        app.tree_emo.selection_set("0")
        app._emo_on_select(None)
        app.emo_edit_emo_var.set("悲伤（sad）")
        app.emo_edit_int_var.set(0.9)
        app.emo_edit_emph_var.set("太好了，终于")
        app.emo_edit_rate_var.set(0.88)
        app.emo_edit_pitch_var.set(-2.0)
        app._emo_apply_edit()
        s0 = app.emo_segments[0]
        chk("编辑生效", s0["emotion"] == "sad" and s0["intensity"] == 0.9 and s0["emphasis"] == ["太好了", "终于"]
            and s0["rate"] == 0.88 and s0["pitch"] == -2.0, s0)
        app._emo_reset_selected_neutral()
        s0 = app.emo_segments[0]
        chk("重置单句为平静", s0["emotion"] == "neutral" and s0["rate"] == 1.0 and s0["pitch"] == 0.0, s0)

        # 4) JSON 往返 + 导出/导入
        app._emo_analyze()
        js = emotion.to_json(app.emo_segments)
        back = emotion.from_json(js)
        chk("JSON 往返一致", back == emotion.normalize_script(app.emo_segments), len(js))
        tmp = os.path.join(tempfile.gettempdir(), "emo_script_test.json")
        ui.filedialog.asksaveasfilename = lambda *a, **k: tmp
        app._emo_export_json()
        chk("导出 JSON 文件存在", os.path.exists(tmp) and os.path.getsize(tmp) > 20, tmp)
        app.emo_segments = []
        app._emo_fill_tree(None)
        ui.filedialog.askopenfilename = lambda *a, **k: tmp
        app._emo_import_json()
        chk("导入 JSON 恢复 2 句", len(app.emo_segments) == 2, len(app.emo_segments))

        # 5) 原生标记预览
        app._emo_show_native()
        app.update()
        chk("原生对照窗口后端数量与 NATIVE_BACKENDS 一致", app.lb_emo_native.size() == len(emotion.NATIVE_BACKENDS),
            app.lb_emo_native.size())
        app.lb_emo_native.selection_set(0)
        app._emo_native_show_index()
        t0 = app.txt_emo_native.get("1.0", "end")
        chk("KittenTTS 2 预览含情绪标签与重读括号", "[" in t0 and "(((" in t0 and "KittenML" in t0, t0[:160].replace("\n", " "))
        app.lb_emo_native.selection_clear(0, "end")
        app.lb_emo_native.selection_set(1)
        app.lb_emo_native.see(1)
        app.update()
        app._emo_native_show_index()
        t1 = app.txt_emo_native.get("1.0", "end")
        chk("IndexTTS2 预览含 emo_vector / emo_alpha", "emo_vector" in t1 and "emo_alpha" in t1, t1[:160].replace("\n", " "))
        app._emo_native_copy()
        chk("复制原生标记到剪贴板", len(app.clipboard_get()) > 50, len(app.clipboard_get()))
        app._emo_native_dlg.destroy()
        app._emo_native_dlg = None

        # 6) 情绪合成：全部句子 / 当前句 / A/B（中文 xiao_ya）
        iso_before = (len(app.results), len(app.tree_res.get_children()))
        app._emo_analyze()
        app.emo_on_var.set(True)
        app.emo_strength_var.set(0.8)
        app._emo_test("all")
        wait_idle(app, 180)
        chk("情绪合成（全部句）有结果", len(app.emo_results) >= 1 and not app.busy,
            f"busy={app.busy} results={len(app.emo_results)} status={app.status_var.get()}")
        it = list(app.emo_results.values())[-1]
        chk("输出 wav 存在且非静音", os.path.exists(it["path"]) and it["dur"] > 0.5 and it.get("peak", 0) > 0.01,
            (it["path"], round(it["dur"], 2), round(it.get("peak", 0), 3)))
        chk("记录标明近似适配", "近似" in it.get("adapter", ""), it.get("adapter"))
        n_all = len(app.emo_results)
        app.tree_emo.selection_set("0")
        app._emo_test("current")
        wait_idle(app, 120)
        chk("情绪合成（仅当前句）新增 1 条", len(app.emo_results) == n_all + 1, (n_all, len(app.emo_results)))
        n_cur = len(app.emo_results)
        app._emo_test("ab")
        wait_idle(app, 180)
        chk("A/B 对照新增 2 条（原声+情绪）", len(app.emo_results) == n_cur + 2,
            [v["title"] for v in list(app.emo_results.values())[-3:]])
        chk("情绪合成不污染原听感记录", (len(app.results), len(app.tree_res.get_children())) == iso_before, iso_before)

        # 7) TTS_EMOTION 关闭 = 中性原声
        app.emo_on_var.set(False)
        app._emo_update_hint()
        chk("关闭开关提示已注明", "TTS_EMOTION=0" in app.lbl_emo_hint.cget("text"), app.lbl_emo_hint.cget("text")[:80])
        n_off = len(app.emo_results)
        app._emo_test("current")
        wait_idle(app, 120)
        last = list(app.emo_results.values())[-1]
        chk("关闭后按中性原声合成", len(app.emo_results) == n_off + 1 and "原声" in last["emotion"], last["emotion"])
        app.emo_on_var.set(True)

        # 8) 英文模型（amy）+ 英文文本
        vals2 = app.cb_emo_model.cget("values")
        pick_en = next((d for d in vals2 if "en_US-amy-medium" in d), "")
        chk("英文模型在下拉里", bool(pick_en), pick_en)
        app.emo_model_var.set(pick_en)
        app._on_emo_model_pick(None)
        app.emo_editor.delete("1.0", "end")
        app.emo_editor.insert("1.0", "Good night, my dear. Don't worry, I am right here with you!")
        app._emo_analyze()
        chk("英文句子识别为温柔", app.emo_segments[0]["emotion"] == "gentle", app.emo_segments[0])
        n_en = len(app.emo_results)
        app._emo_test("all")
        wait_idle(app, 120)
        chk("英文情绪合成成功", len(app.emo_results) == n_en + 1 and len(app.emo_results) > 0,
            app.status_var.get())

        # 9) ZipVoice + 情绪参考音
        pick_zv = next((d for d in app.cb_emo_model.cget("values") if "zipvoice" in d), "")
        chk("ZipVoice 在情绪页模型下拉里", bool(pick_zv), pick_zv)
        if pick_zv:
            app.emo_model_var.set(pick_zv)
            app._on_emo_model_pick(None)
            rv = app.cb_emo_ref.cget("values")
            pick_ref = next((d for d in rv if "emo-zh-happy" in d or "中文·开心" in d), rv[0] if rv else "")
            app.emo_ref_var.set(pick_ref)
            app.emo_editor.delete("1.0", "end")
            app.emo_editor.insert("1.0", "太好了！我们终于赶上了。")
            app._emo_analyze()
            n_zv = len(app.emo_results)
            app._emo_test("current")
            wait_idle(app, 240)
            chk("ZipVoice 用情绪参考音合成成功", len(app.emo_results) == n_zv + 1, app.status_var.get())
            if len(app.emo_results) == n_zv + 1:
                z = list(app.emo_results.values())[-1]
                chk("ZipVoice 情绪音频非静音", z["dur"] > 0.5 and z["peak"] > 0.01, (round(z["dur"], 2), round(z["peak"], 3)))

        # 9.5) B/C 档：情绪引擎包面板
        chk("情绪页签分成两个子页签（A 档脚本 / B·C 档引擎包）", len(app.emo_nb.tabs()) == 2, len(app.emo_nb.tabs()))
        chk("引擎包列表 2 行（IndexTTS2 / F5-TTS）", len(app.tree_packs.get_children()) == 2,
            len(app.tree_packs.get_children()))
        chk("实测榜有真实出声记录", len(app.tree_emo_bench.get_children()) >= 1,
            len(app.tree_emo_bench.get_children()))
        _p, _t = app._emo_ref_for_emotion("happy")
        chk("情绪按键能查到同说话人的情绪参考音", bool(_p) and os.path.exists(_p), (_p, str(_t)[:12]))
        chk("F5-TTS 出现在情绪页模型下拉里",
            any("F5-TTS" in str(d) for d in app.cb_emo_model.cget("values")), "")
        chk("引擎包面板有底座状态文字", "底座" in app.lbl_pack_rt.cget("text"), app.lbl_pack_rt.cget("text")[:40])

        # 10) 原有文本库/页签未被改动
        chk("主试听文本分类数不变", len(texts.CATEGORIES) >= 7, len(texts.CATEGORIES))
        chk("面板顶部解释含近似声明", "近似效果" in app.lbl_emo_hint.cget("text"), app.lbl_emo_hint.cget("text")[:60])
    except Exception:
        traceback.print_exc()
        errs.append("EXCEPTION")
    finally:
        print("\nPOPUPS:", POPUPS)
        print("ERRORS:", errs)
        try:
            app.destroy()
        except Exception:
            pass
    print("EMO UI TEST", "OK" if not errs else "FAIL")
    return 0 if not errs else 1


if __name__ == "__main__":
    sys.exit(main())