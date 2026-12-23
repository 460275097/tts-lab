"""入口：默认启动图形界面；--selftest 用于无界面自检。"""
import os
import sys


def _print(*args):
    """打包成窗口程序后 sys.stdout 为 None，这里做个兜底，避免自检直接崩。"""
    if sys.stdout is not None:
        try:
            print(*args, flush=True)
        except Exception:
            pass


def selftest(argv):
    from app import detect, engine
    root = argv[0] if argv else os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "models",
        "vits-zh-hf-fanchen-C")
    text = argv[1] if len(argv) > 1 else "大家好，这是中文朗读模型的试听测试。"
    out = argv[2] if len(argv) > 2 else os.path.join(
        os.path.dirname(os.path.abspath(sys.argv[0])), "selftest.wav")

    spec = detect.detect(root)
    _print("engine:", spec["type"])
    _print("variants:", spec["variants"])
    _print("tokens:", spec["tokens"], "| lexicon:", spec["lexicon"], "| dict:", spec["dict_dir"])
    err = engine.ensure_ready(root, spec)
    if err:
        _print("NOT READY:", err)
        return 2
    if spec["type"] == "zipvoice":
        # ZipVoice 克隆需要「参考音频 + 对应文字」：命令行第 4/5 个参数可指定；不指定则用内置参考音
        try:
            from app import clone
            if len(argv) > 3 and os.path.exists(argv[3]):
                engine.set_clone_ref({"id": "cli", "path": os.path.abspath(argv[3]),
                                      "text": argv[4] if len(argv) > 4 else ""})
            else:
                clone.ensure_builtin()
        except Exception as e:  # noqa: BLE001
            _print("clone ref warn:", e)
    tts = engine.get_tts(root, spec, spec["variants"][0], 2)
    _print("sample_rate:", tts.sample_rate, "speakers:", tts.num_speakers)
    import time
    t0 = time.time()
    samples, sr = engine.synthesize(tts, text, 0, 1.0)
    engine.save_wav(samples, sr, out)
    dur = len(samples) / sr
    _print(f"ok: {dur:.2f}s audio, {time.time() - t0:.2f}s gen, rtf {(time.time() - t0) / dur:.2f}")
    _print("wav:", os.path.abspath(out))
    return 0


def ui_auto():
    """无人值守自测：自动选模型、选文本、点试听，验证界面到出声的整条链路。"""
    import time
    from app import player
    from app.ui import App

    app = App()
    app.update()
    if not app.models:
        return 3
    target = next((m for m in app.models if "huayan" in m["name"].lower()), app.models[0])
    app.tree_model.selection_set(target["name"])
    app._on_model_select(None)
    app.update()
    app._test_current()

    deadline = time.time() + 240
    while time.time() < deadline and not app.results:
        app.update()
        time.sleep(0.05)
    ok = bool(app.results)
    player.stop()
    app.destroy()
    return 0 if ok else 4


def bench_auto():
    """无人值守自测测评台：2 个模型 × L1 短句，检查结果入库与排行榜渲染（不写盘）。"""
    import time
    from app import bench as bench_mod
    from app import texts
    from app.ui import App

    bench_mod.save_result = lambda *a, **k: None  # 自检不污染正式测评数据
    app = App()
    app.update()
    if len(app.models) < 1:
        return 3
    for i, v in enumerate(app.bench_set_vars):
        v.set(i == 0)
    app.bench_sets[0] = ("L1 短句（自检）", [texts.LADDER[0]])
    app.lb_bench.selection_clear(0, "end")
    for i in range(min(2, len(app.models))):
        app.lb_bench.selection_set(i)
    app._start_bench()
    deadline = time.time() + 240
    while time.time() < deadline and app.busy:
        app.update()
        time.sleep(0.05)
    app.update()
    ok = bool(app.tree_bench.get_children()) and bool(app.tree_rank.get_children())
    _print("bench rows:", len(app.tree_bench.get_children()),
           "rank rows:", len(app.tree_rank.get_children()))
    app.destroy()
    return 0 if ok else 5


def emo_auto():
    """v1.7.0 无人值守自测：情绪页签分析 → 合成 → 检查 16 段内置参考音都在（用于验证打包后的 exe）。"""
    import time
    from app import clone, player
    from app.ui import App

    player.play = lambda path: True  # 自检不出声，只看链路是否跑通
    app = App()
    app.update()
    app.nb.select(7)
    vals = app.cb_emo_model.cget("values")
    pick = next((d for d in vals if "xiao_ya" in d), vals[0] if vals else "")
    if not pick:
        app.destroy()
        return 3
    app.emo_model_var.set(pick)
    app._on_emo_model_pick(None)
    app.emo_editor.delete("1.0", "end")
    app.emo_editor.insert("1.0", "太好了！我们终于赶上了。")
    app._emo_analyze()
    app._emo_test("all")
    deadline = time.time() + 240
    while time.time() < deadline and (app.busy or not app.emo_results):
        app.update()
        time.sleep(0.05)
    app.update()
    ok = bool(app.emo_results) and not app.busy
    if ok:
        it = list(app.emo_results.values())[-1]
        ok = os.path.exists(it["path"]) and it["dur"] > 0.3 and it.get("peak", 0) > 0.01
        try:
            os.remove(it["path"])
        except Exception:
            pass
    refs = [r for r in clone.list_refs() if r.get("builtin")]
    ok = ok and len(refs) == 16
    app.destroy()
    return 0 if ok else 5


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        idx = sys.argv.index("--selftest")
        sys.exit(selftest(sys.argv[idx + 1:]))
    if "--emo-auto" in sys.argv:
        sys.exit(emo_auto())
    if "--ui-auto" in sys.argv:
        sys.exit(ui_auto())
    if "--bench-auto" in sys.argv:
        sys.exit(bench_auto())
    if "--ui-smoke" in sys.argv:
        from app.ui import App
        app = App()
        app.update()
        _print("UI OK:", app.winfo_width(), "x", app.winfo_height(), "models:", len(app.models))
        app.destroy()
        sys.exit(0)
    from app.ui import run
    run()
