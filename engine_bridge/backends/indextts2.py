# -*- coding: utf-8 -*-
"""IndexTTS2 后端（B 档）：参考音定音色 + 情绪向量 / 情绪参考音定情绪 + emo_alpha 强度。

接口（对照 index-tts main 分支 indextts/infer_v2.py，2026-12 核对）：
    IndexTTS2(cfg_path=..., model_dir=..., use_fp16=False, device="cpu", use_qwen_emo=False)
    infer(spk_audio_prompt, text, output_path, emo_audio_prompt=None, emo_alpha=1.0,
          emo_vector=None, use_emo_text=False, emo_text=None, ...)
说明：
  * emo_vector 8 维顺序 [happy, angry, sad, afraid, disgusted, melancholic, surprised, calm]；
  * 传 emo_vector 或 use_emo_text 时模型会忽略 emo_audio_prompt（源码里显式置空）；
  * emo_alpha 对向量分支内部按 0~1 裁剪，对 emo_audio_prompt 是「音色↔情绪参考」混合权重；
  * 输出 22050 Hz 单声道。
"""
import os
import sys
import time


class Backend(object):
    sr = 22050

    def __init__(self, pack_dir, threads=2, log=None, qwen_emo=False):
        self.log = log or (lambda m: None)
        src = os.path.join(pack_dir, "src", "index-tts")
        if not os.path.isdir(src):
            raise RuntimeError(f"缺少 index-tts 源码目录：{src}")
        if src not in sys.path:
            sys.path.insert(0, src)
        self.ckpt = os.path.join(pack_dir, "checkpoints")
        cfg = os.path.join(self.ckpt, "config.yaml")
        if not os.path.exists(cfg):
            raise RuntimeError(f"缺少权重配置：{cfg}")
        self.log("import indextts.infer_v2 …")
        from indextts.infer_v2 import IndexTTS2  # noqa: E402
        self.log(f"loading IndexTTS2 (cpu, qwen_emo={qwen_emo}) …")
        t0 = time.time()
        # aux_paths=None → 内部 ensure_models_available 会补齐 w2v-bert / MaskGCT / campplus / BigVGAN
        self.tts = IndexTTS2(cfg_path=cfg, model_dir=self.ckpt, use_fp16=False, device="cpu",
                             use_cuda_kernel=False, use_qwen_emo=bool(qwen_emo))
        self.log(f"IndexTTS2 ready in {time.time() - t0:.1f}s")

    def synth(self, req, progress):
        text = (req.get("text") or "").strip()
        if not text:
            raise RuntimeError("空文本")
        ref = req.get("ref_wav") or ""
        if not ref or not os.path.exists(ref):
            raise RuntimeError("缺少参考音频（参考音定音色，必填）")
        emo = req.get("emotion") or {}
        kw = {}
        mode = emo.get("mode") or "none"
        if mode == "vector" and emo.get("vector"):
            kw["emo_vector"] = [float(x) for x in emo["vector"]]
            kw["emo_alpha"] = float(emo.get("alpha", 1.0))
        elif mode == "audio" and emo.get("audio"):
            audio = emo["audio"]
            if not os.path.exists(audio):
                raise RuntimeError(f"情绪参考音不存在：{audio}")
            kw["emo_audio_prompt"] = audio
            kw["emo_alpha"] = float(emo.get("alpha", 1.0))
        elif mode == "text" and emo.get("instruct"):
            if getattr(self.tts, "qwen_emo", None) is None:
                raise RuntimeError("文字情绪指令需要加载 Qwen 情绪模型：本包默认关闭（省内存），"
                                   "请在情绪页签改用「情绪向量」或「情绪参考音」")
            kw["use_emo_text"] = True
            kw["emo_text"] = str(emo.get("instruct"))
            kw["emo_alpha"] = float(emo.get("alpha", 1.0))
        if not kw:
            progress(0.15)
        out = req.get("out") or os.path.join(os.path.dirname(ref), "indextts_out.wav")
        progress(0.25)
        self.tts.infer(spk_audio_prompt=ref, text=text, output_path=out, verbose=False, **kw)
        progress(0.95)
        if not os.path.exists(out):
            raise RuntimeError("模型没有产生音频文件")
        return out, 22050
