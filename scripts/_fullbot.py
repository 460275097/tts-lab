# -*- coding: utf-8 -*-
"""全按钮巡检机器人：把界面上每个按钮/功能都点一遍，弹窗全部打桩记录，输出异常与可疑行为。"""
import os, sys, time, traceback

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

from app import ui, bench, catalog, texts, player
from app import mirrors, ranking

LOG = []
POPUPS = []
OPENED = []
ACTIONS = []

def rec(kind, **kw):
    LOG.append((kind, kw))

def patch_dialogs():
    def mk(name, ret):
        def f(*a, **k):
            POPUPS.append((name, a[0] if a else "", (a[1] if len(a) > 1 else str(k.get("message", "")))))
            return ret
        return f
    ui.messagebox.showinfo = mk("info", "ok")
    ui.messagebox.showwarning = mk("warn", "ok")
    ui.messagebox.showerror = mk("error", "ok")
    ui.messagebox.askyesno = mk("askyesno", False)
    ui.simpledialog.askstring = mk("askstring", "测试文本_巡检")
    ui.filedialog.asksaveasfilename = mk("asksaveas", "")
    import webbrowser
    ui_webbrowser = webbrowser
    def fake_open(url, *a, **k):
        OPENED.append(url)
        return True
    webbrowser.open = fake_open
    os.startfile = lambda p, *a, **k: OPENED.append("startfile:" + str(p))
    # 镜像测速不真的联网
    mirrors.speed_test = lambda item, size_kb=256: ({"ok": True, "kbps": 1234.0, "ms": 20, "err": ""}
                                                     if item.get("kind") != "web" else
                                                     {"ok": None, "kbps": 0, "ms": 0, "err": "网页工具"})

def step(name, fn):
    try:
        r = fn()
        ACTIONS.append((name, "OK", r if isinstance(r, (str, int, float, bool, type(None))) else ""))
    except Exception as e:
        ACTIONS.append((name, "ERR", f"{type(e).__name__}: {e}"))
        rec("traceback", name=name, tb=traceback.format_exc())

def pump(app, sec=0.2):
    end = time.time() + sec
    while time.time() < end:
        app.update()
        time.sleep(0.02)

def wait_idle(app, timeout=120):
    end = time.time() + timeout
    while time.time() < end:
        app.update()
        if not app.busy:
            break
        time.sleep(0.05)
    pump(app, 0.4)

def main():
    patch_dialogs()
    app = ui.App()
    app.update()
    print("models:", [m["name"] for m in app.models])

    # ---------- 1. 试听台：推荐列表逐个选 ----------
    for iid in app.tree_preset.get_children():
        step(f"preset select {iid}", lambda iid=iid: (app.tree_preset.selection_set(iid),
                                                     app._on_preset_select(None),
                                                     app.preset_note.cget("text"))[2])
    # 推荐列表：下载已存在模型的快捷路径（选推荐里的 huayan → 已存在应直接选中）
    step("preset download existing (huayan)", lambda: (app.tree_preset.selection_set("csukuangfj/vits-piper-zh_CN-huayan-x_low"),
                                                         app._download_preset(), pump(app, 0.5),
                                                         app.current["name"] if app.current else None)[-1])
    # 点击「下载并自动识别」空输入
    step("download empty src", lambda: (app.src_var.set(""), app._download(), POPUPS[-1] if POPUPS else None)[-1])
    step("download bad src", lambda: (app.src_var.set("http://example.com/xx"), app._download(), POPUPS[-1] if POPUPS else None)[-1])

    # ---------- 2. 已下载列表逐个选 ----------
    for iid in app.tree_model.get_children():
        def sel(iid=iid):
            app.tree_model.selection_set(iid)
            app._on_model_select(None)
            pump(app, 1.2)
            return f"{app.lbl_model.cget('text')} | {app.lbl_meta.cget('text')[:90]} | cat={getattr(app,'cat','')} | variants={app.cb_variant.cget('values')}"
        step(f"model select {iid}", sel)
    wait_idle(app, 30)
    print("after load meta:", app.lbl_meta.cget("text")[:140])
    print("sid_max:", app.sid_max, "sid to:", app.sp_sid.cget("to"))

    # 选回 huayan 并试听
    step("select huayan again", lambda: (app.tree_model.selection_set("vits-piper-zh_CN-huayan-x_low"),
                                         app._on_model_select(None), pump(app, 1.0), app.current["name"])[-1])
    wait_idle(app, 30)
    step("random speaker", lambda: (app._random_speaker(), app.status_var.get())[-1])
    step("speed slide", lambda: (app.speed_var.set(1.2), app._on_speed(None), app.lbl_speed.cget("text"))[-1])
    step("variant change", lambda: (app.cb_variant.current(0), app._on_variant(None), pump(app, 0.8), app.current_variant)[-1])

    # 文本库：遍历所有分类、每个分类第 1 条
    for idx, cat in enumerate(texts.CATEGORIES):
        def pick(idx=idx):
            app.lb_cat.selection_clear(0, "end"); app.lb_cat.selection_set(idx); app._on_cat(None); pump(app, 0.15)
            n = app.lb_item.size()
            if n:
                app.lb_item.selection_clear(0, "end"); app.lb_item.selection_set(0); app._on_item(None); pump(app, 0.1)
            return f"{cat}: {n} 条, 当前={getattr(app,'text_title','')}, 字数={app.lbl_count.cget('text')}, oov='{app.lbl_oov.cget('text')[:60]}'"
        step(f"category {cat}", pick)
    step("pick zh news again", lambda: (app._select_category("新闻标题"), pump(app, 0.2), app.text_title)[-1])

    # 编辑框手改文本 → OOV 标注
    def edit_text():
        app.editor.delete("1.0", "end"); app.editor.insert("1.0", "测试一下龘靐齉字，还有子次字和 2026 年 5.2% 的数据。")
        app._on_editor_key(None); pump(app, 0.7)
        return f"count={app.lbl_count.cget('text')} oov={app.lbl_oov.cget('text')[:100]}"
    step("editor edit oov", edit_text)
    step("save custom text", lambda: (app._save_editor_text(), pump(app, 0.2), app.cat, app.lb_item.size())[-1])
    step("delete custom text", lambda: (app.lb_item.selection_clear(0, "end"), app.lb_item.selection_set(app.lb_item.size()-1),
                                        app._delete_custom_text(), pump(app, 0.2), (POPUPS[-1] if POPUPS else None), app.lb_item.size())[-1])

    # ---------- 3. 试听 / 停止 / 播放选中 / 评分 ----------
    step("select zh text", lambda: (app._select_category("新闻标题"), pump(app, 0.2))[0])
    step("test current", lambda: (app._test_current(), wait_idle(app, 90), f"results={len(app.results)} status={app.status_var.get()}")[-1])
    print("results:", len(app.results), list(app.results.values())[-1]["path"] if app.results else None)
    first_iid = next(iter(app.results))
    step("play selected", lambda: (app.tree_res.selection_set(first_iid), app._play_selected(), pump(app, 0.4), app.status_var.get())[-1])
    step("stop all", lambda: (app._stop_all(), pump(app, 0.2), app.status_var.get())[-1])
    step("rate selected", lambda: (app.tree_res.selection_set(first_iid), app._rate_selected(), pump(app, 0.2),
                                   [w for w in app.winfo_children() if isinstance(w, ui.ScoreDialog)][0].destroy() if any(isinstance(w, ui.ScoreDialog) for w in app.winfo_children()) else "no dlg")[-1])
    # 直接测 _save_rating
    step("save rating direct", lambda: (app._save_rating(first_iid, app.results[first_iid], 4, "巡检"), app.tree_res.item(first_iid, "values")[-1])[-1])
    # 全部对比（只留 2 个模型测试：先不真的全部跑完，验证启动+取消）
    step("test all start+cancel", lambda: (app._test_all(), pump(app, 1.0), app._stop_all(), wait_idle(app, 60), f"busy={app.busy} status={app.status_var.get()}")[-1])

    # ---------- 4. 声卡自检 / 修复（修复不联网，用不存在名） ----------
    step("sound check", lambda: (app._sound_check(), pump(app, 1.0), app.status_var.get())[-1])
    step("repair no selection", lambda: (app.tree_model.selection_remove(*app.tree_model.selection()) if app.tree_model.selection() else None,
                                          app._repair_model(), POPUPS[-1] if POPUPS else None)[-1])

    # ---------- 5. 模型档案 ----------
    step("catalog select first", lambda: (app.tree_cat.selection_set(app.tree_cat.get_children()[0]), app._show_entry(), pump(app, 0.2),
                                          app.cat_text.get("1.0", "end")[:80])[-1])
    step("catalog copy url", lambda: (app._copy_entry_url(), app.status_var.get())[-1])
    step("catalog open url", lambda: (app._open_entry_url(), OPENED[-1] if OPENED else None)[-1])
    step("catalog download gh", lambda: (app._download_entry(), POPUPS[-1] if POPUPS else None)[-1])
    for iid in app.tree_cat.get_children():
        def show(iid=iid):
            app.tree_cat.selection_set(iid); app._show_entry(); pump(app, 0.02)
            return len(app.cat_text.get("1.0", "end"))
        act = (iid, "show", show)
        try:
            act[2]()
        except Exception as e:
            ACTIONS.append((f"catalog show {iid}", "ERR", str(e)))
    ACTIONS.append((f"catalog rows shown", "OK", len(app.tree_cat.get_children())))

    # ---------- 6. 测评台 ----------
    step("bench scope enmix", lambda: (app.bench_scope.set("enmix"), app._on_bench_scope(), pump(app, 0.2),
                                       f"models={app.lb_bench.size()} sets={len(app.bench_sets)} table={len(app.tree_bench.get_children())}")[-1])
    step("bench scope zh", lambda: (app.bench_scope.set("zh"), app._on_bench_scope(), pump(app, 0.2),
                                     f"models={app.lb_bench.size()} sets={len(app.bench_sets)} table={len(app.tree_bench.get_children())}")[-1])
    step("bench sync text", lambda: (app._sync_bench_text(), pump(app, 0.1), app.var_custom.get(), len(app.bench_text.get("1.0", "end"))) [-1])
    step("bench save text", lambda: (app._save_bench_text(), pump(app, 0.2), app.status_var.get())[-1])
    step("bench select row → gap", lambda: (app.tree_bench.selection_set(app.tree_bench.get_children()[0]) if app.tree_bench.get_children() else None,
                                             app._show_gap(), pump(app, 0.2), app.gap_label.cget("text")[:100])[-1])
    step("bench detail", lambda: (app._show_bench_detail(), POPUPS[-1] if POPUPS else None)[-1])
    step("bench export gaps", lambda: (app._export_gaps(), app.status_var.get())[-1])
    step("bench export report zh", lambda: (app._export_report(), app.status_var.get())[-1])
    step("bench export report en", lambda: (app._export_report_en(), app.status_var.get())[-1])
    # 真跑一次小测评：1 个模型 × 自定义文本 × 1 次重复，会写库吗？save_result 关掉避免污染
    orig_save = bench.save_result
    bench.save_result = lambda *a, **k: None
    def bench_run():
        app.bench_scope.set("zh"); app._on_bench_scope(); pump(app, 0.2)
        for v in app.bench_set_vars: v.set(False)
        app.var_custom.set(True)
        app.bench_text.delete("1.0", "end"); app.bench_text.insert("1.0", "今天天气不错，我们来测试一下朗读效果。")
        app.var_threads.set(4); app.var_repeat.set(1)
        app.lb_bench.selection_clear(0, "end")
        idx = [i for i, m in enumerate(app.bench_models) if "huayan" in m["name"]]
        app.lb_bench.selection_set(idx[0] if idx else 0)
        app._start_bench(); wait_idle(app, 120)
        return f"busy={app.busy} status={app.status_var.get()} bench_rows={len(app.tree_bench.get_children())}, tree_has={app.tree_bench.get_children()[:3]}"
    step("bench run small", bench_run)
    print("--- bench result keys:", list(bench.load_results().keys())[:6])
    for k, v in list(bench.load_results().items())[:2]:
        print("   ", k, {x: v.get(x) for x in ("ok", "lang", "rtf_avg", "ttfa_ms", "threads")})
    bench.save_result = orig_save
    # 清空测评（askyesno 返回 False 不会清）
    step("bench clear (decline)", lambda: (app._clear_bench(), app.status_var.get())[-1])

    # ---------- 7. 排行榜 ----------
    step("rank detail", lambda: (app.tree_rank.selection_set(app.tree_rank.get_children()[0]), app._rank_detail(), pump(app, 0.2),
                                  [w.title() for w in app.winfo_children() if isinstance(w, ui.EntryDialog)][:1])[-1])
    for w in list(app.winfo_children()):
        if isinstance(w, ui.EntryDialog): w.destroy()
    step("blind zh open", lambda: (app._blind_test(), pump(app, 0.2), app.blind.title() if app.blind else POPUPS[-1])[-1])
    if app.blind:
        wait_blind = time.time() + 60
        while time.time() < wait_blind and not app.blind.paths:
            app.update(); time.sleep(0.05)
        step("blind play a", lambda: (app.blind._play("a"), pump(app, 0.2), player.last_engine())[-1])
        step("blind vote", lambda: (app.blind._vote("a"), pump(app, 0.2), app.blind.voted)[-1])
        step("blind close", lambda: (app.blind._close(), pump(app, 0.2), app.blind)[-1])
    # 盲听会写 data\elo.json —— 记下来后面恢复

    # ---------- 8. 英文/混合页 ----------
    step("en catalog select", lambda: (app.tree_cat_en.selection_set(app.tree_cat_en.get_children()[0]), app._show_entry_en(), pump(app, 0.1),
                                        app.cat_text_en.get("1.0", "end")[:70])[-1])
    step("en copy url", lambda: (app._copy_entry_url_en(), app.status_var.get())[-1])
    step("en open url", lambda: (app._open_entry_url_en(), OPENED[-1] if OPENED else None)[-1])
    step("en download gh", lambda: (app._download_entry_en(), POPUPS[-1] if POPUPS else None)[-1])
    step("en refresh rank", lambda: (app._refresh_rank_en(), len(app.tree_rank_en.get_children()))[-1])
    step("en rank detail", lambda: (app.tree_rank_en.selection_set(app.tree_rank_en.get_children()[0]), app._rank_detail_en(), pump(app, 0.2),
                                     [w.title() for w in app.winfo_children() if isinstance(w, ui.EntryDialog)][:1])[-1])
    for w in list(app.winfo_children()):
        if isinstance(w, ui.EntryDialog): w.destroy()
    step("en blind open", lambda: (app._blind_test_en(), pump(app, 0.2), app.blind.title() if app.blind else POPUPS[-1])[-1])
    if app.blind:
        wb = time.time() + 60
        while time.time() < wb and not app.blind.paths:
            app.update(); time.sleep(0.05)
        step("en blind play seq", lambda: (app.blind._play_seq(), pump(app, 0.4), player.last_engine())[-1])
        app.blind._close(); pump(app, 0.2)
    step("goto bench en", lambda: (app._goto_bench_en(), pump(app, 0.2), app.bench_scope.get(), app.nb.index("current"))[-1])

    # ---------- 9. 镜像与加速 ----------
    step("mirror test all", lambda: (app._mirror_test_all(), pump(app, 0.6), app.status_var.get())[-1])
    step("mirror select+copy", lambda: (app.tree_mirror.selection_set("m0"), app._mirror_copy(), app.status_var.get())[-1])
    step("mirror open", lambda: (app.tree_mirror.selection_set("m0"), app._mirror_open(), OPENED[-1] if OPENED else None)[-1])
    step("mirror apply hf", lambda: (app.tree_mirror.selection_set("m0"), app._mirror_apply(), app.status_var.get())[-1])
    step("mirror apply web (non-hf)", lambda: (app.tree_mirror.selection_set("m3"), app._mirror_apply(), POPUPS[-1] if POPUPS else None)[-1])
    step("mirror make links", lambda: (app.var_link_repo.set("csukuangfj/vits-piper-zh_CN-huayan-x_low"), app._make_links(), app.lb_links.size())[-1])
    step("mirror copy link", lambda: (app.lb_links.selection_set(0), app._copy_link(), app.status_var.get())[-1])

    # ---------- 汇总 ----------
    print("\n===== ACTIONS =====")
    bad = 0
    for n, st, info in ACTIONS:
        if st == "ERR":
            bad += 1
        print(f"[{st}] {n}: {info}")
    print("\n===== POPUPS =====")
    for p in POPUPS:
        print(" -", p[0], "|", str(p[1])[:110], "|", str(p[2])[:110])
    print("\n===== OPENED =====")
    for o in OPENED[:30]:
        print(" *", o)
    print("\n===== ERRORS:", bad, "=====")
    for k, kw in LOG:
        if k == "traceback":
            print("---", kw["name"], "---\n", kw["tb"])
    app.destroy()

if __name__ == "__main__":
    main()