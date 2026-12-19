import sys, os, json, time
sys.path.insert(0, r"E:\AI\doubao\TTS-LAB")
from app import clone, clone_rank, config, detect, engine, texts
which = sys.argv[1:] or ["zipvoice", "pocket"]
if "zipvoice" in which:
    root = r"E:\AI\doubao\TTS-LAB\models\sherpa-onnx-zipvoice-distill-int8-zh-en-emilia"
    spec = detect.detect(root)
    ref = [r for r in clone.list_refs() if r["id"] == "builtin-zh-female"][0]
    engine.set_clone_ref(ref)
    ts = [tuple(texts.clone_items("克隆·中文")[0]), tuple(texts.clone_items("克隆·英文")[0]), tuple(texts.clone_items("克隆·中英混合")[0])]
    t0 = time.time()
    res = clone_rank.bench_clone(root, spec, ts, ref_path=ref["path"], threads=config.auto_threads(), repeats=2,
                                 progress=lambda i, n, t: print(f"[zv {i+1}/{n}] {t}", flush=True))
    print("zv done", round(time.time()-t0), "s ok=", res.get("ok"), res.get("error", ""), flush=True)
    if res.get("ok"):
        clone_rank.save_result("sherpa-onnx-zipvoice-distill-int8-zh-en-emilia", res)
        print("ZV score:", clone_rank.score_row(res), "rtf", res["rtf_avg"], "sim", res["sim_avg"], "gap", res["oov_score"], flush=True)
if "pocket" in which:
    root = r"E:\AI\doubao\TTS-LAB\models\sherpa-onnx-pocket-tts-int8-2026-01-26"
    spec = detect.detect(root)
    ts = [tuple(texts.clone_items("克隆·英文")[0]), tuple(texts.clone_items("克隆·英文")[1]), tuple(texts.clone_items("克隆·英文")[2])]
    t0 = time.time()
    res = clone_rank.bench_clone(root, spec, ts, threads=config.auto_threads(), repeats=2,
                                 progress=lambda i, n, t: print(f"[pk {i+1}/{n}] {t}", flush=True))
    print("pk done", round(time.time()-t0), "s ok=", res.get("ok"), res.get("error", ""), flush=True)
    if res.get("ok"):
        clone_rank.save_result("sherpa-onnx-pocket-tts-int8-2026-01-26", res)
        print("PK score:", clone_rank.score_row(res), "rtf", res["rtf_avg"], "sim", res["sim_avg"], "gap", res["oov_score"], flush=True)
