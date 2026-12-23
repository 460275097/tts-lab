# -*- coding: utf-8 -*-
"""引擎包常驻子进程（由 app/engine_pack.py 用底座 Python 启动）。

协议：stdin / stdout 都是 JSON Lines。
    ← {"event":"ready","pack":"indextts2","sr":22050,"load_sec":12.3}
    → {"id":1,"action":"tts","text":"...","speed":1.0,"ref_wav":"...","ref_text":"...",
       "emotion":{"mode":"vector|audio|none","vector":[...],"alpha":0.8,"audio":"...","instruct":"..."},"out":"x.wav"}
    ← {"id":1,"event":"progress","pct":0.3}
    ← {"id":1,"event":"done","wav":"x.wav","sr":22050,"sec":12.0}
    ← {"id":1,"event":"error","msg":"..."}
    → {"action":"quit"}

所有库的 print 都被改道到 stderr，stdout 只留协议行，避免解析错乱。
"""
import argparse
import json
import os
import sys
import time
import traceback

_OUT = sys.stdout


def emit(obj: dict):
    try:
        _OUT.write(json.dumps(obj, ensure_ascii=False) + "\n")
        _OUT.flush()
    except Exception:
        pass


def log(msg):
    emit({"event": "log", "msg": str(msg)})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pack", required=True)
    ap.add_argument("--pack-dir", required=True)
    ap.add_argument("--threads", type=int, default=2)
    ap.add_argument("--qwen-emo", type=int, default=0)
    a = ap.parse_args()

    # stdout 只给协议用，库的 print 全部转到 stderr
    sys.stdout = sys.stderr

    here = os.path.dirname(os.path.abspath(__file__))
    for p in (here, os.path.join(here, "backends")):
        if p not in sys.path:
            sys.path.insert(0, p)

    os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
    os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
    os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
    try:
        import torch
        torch.set_num_threads(max(1, int(a.threads)))
        try:
            torch.set_num_interop_threads(1)
        except Exception:
            pass
    except Exception:
        pass

    t0 = time.time()
    try:
        if a.pack == "indextts2":
            import indextts2 as be
            backend = be.Backend(a.pack_dir, a.threads, log, qwen_emo=bool(a.qwen_emo))
        elif a.pack == "f5tts":
            import f5tts as be
            backend = be.Backend(a.pack_dir, a.threads, log)
        else:
            emit({"event": "error", "msg": f"未知引擎包 {a.pack}"})
            return 2
    except Exception as e:
        emit({"event": "error", "msg": f"{type(e).__name__}: {e}",
              "trace": traceback.format_exc()[-2500:]})
        return 3

    emit({"event": "ready", "pack": a.pack, "sr": int(getattr(backend, "sr", 0)),
          "load_sec": round(time.time() - t0, 1)})

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except Exception:
            continue
        if req.get("action") == "quit":
            break
        if req.get("action") != "tts":
            emit({"id": req.get("id"), "event": "error", "msg": "不支持的动作"})
            continue
        rid = req.get("id")
        t1 = time.time()

        def progress(pct, _rid=rid):
            emit({"id": _rid, "event": "progress", "pct": round(float(pct), 3)})

        try:
            out, sr = backend.synth(req, progress)
            emit({"id": rid, "event": "done", "wav": out, "sr": int(sr or backend.sr),
                  "sec": round(time.time() - t1, 2)})
        except Exception as e:
            log(traceback.format_exc()[-2000:])
            emit({"id": rid, "event": "error", "msg": f"{type(e).__name__}: {e}"})
    return 0


if __name__ == "__main__":
    sys.exit(main())
