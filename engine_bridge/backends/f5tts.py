# -*- coding: utf-8 -*-
"""F5-TTS 后端（C 档）：情绪与音色都由「参考音」决定（12 段内置情绪参考音直接用）。

接口（对照 SWivid/F5-TTS main 分支 src/f5_tts/api.py，2026-12 核对）：
    F5TTS(model="F5TTS_v1_Base", ckpt_file=..., vocoder_local_path=..., device="cpu")
    infer(ref_file, ref_text, gen_text, speed=1.0, nfe_step=32, cfg_strength=2.0, file_wave=...)
"""
import os
import sys
import time


def _patch_torchaudio_io(log=None):
    """torchaudio 2.11 的音频 I/O 走 torchcodec，需要系统 FFmpeg 7 的 DLL；
    这里改用 soundfile 顶上（只读参考音 / 写结果 wav），避免再拖一个 100 MB 的 FFmpeg。"""
    try:
        import numpy as np
        import soundfile as sf
        import torch
        import torchaudio
    except Exception as e:  # pragma: no cover
        if log:
            log(f"torchaudio 补丁跳过：{e}")
        return

    def _load(path, **kw):
        data, sr = sf.read(str(path), always_2d=True, dtype="float32")
        return torch.from_numpy(data.T.copy()), int(sr)

    def _save(path, src, sr, **kw):
        x = src.detach().cpu().numpy()
        if x.ndim == 2:
            x = x.T
        sf.write(str(path), np.clip(x, -1.0, 1.0), int(sr))

    torchaudio.load = _load
    torchaudio.save = _save
    if log:
        log("torchaudio I/O 已改用 soundfile（不需要 FFmpeg DLL）")


class Backend(object):
    sr = 24000

    def __init__(self, pack_dir, threads=2, log=None):
        self.log = log or (lambda m: None)
        _patch_torchaudio_io(self.log)
        ckpt = os.path.join(pack_dir, "ckpt", "model_1250000.safetensors")
        if not os.path.exists(ckpt):
            alt = os.path.join(pack_dir, "ckpt", "F5TTS_v1_Base", "model_1250000.safetensors")
            if os.path.exists(alt):
                ckpt = alt
        voc = os.path.join(pack_dir, "ckpt", "vocos")
        if not os.path.exists(ckpt):
            raise RuntimeError(f"缺少 F5-TTS 权重：{ckpt}")
        self.log("import f5_tts.api …")
        from f5_tts.api import F5TTS  # noqa: E402
        self.log("loading F5-TTS (F5TTS_v1_Base, cpu) …")
        t0 = time.time()
        self.tts = F5TTS(model="F5TTS_v1_Base", ckpt_file=ckpt,
                         vocoder_local_path=voc if os.path.isdir(voc) else None, device="cpu")
        self.log(f"F5-TTS ready in {time.time() - t0:.1f}s")

    def synth(self, req, progress):
        text = (req.get("text") or "").strip()
        if not text:
            raise RuntimeError("空文本")
        emo = req.get("emotion") or {}
        ref = emo.get("audio") or req.get("ref_wav") or ""
        if not ref or not os.path.exists(ref):
            raise RuntimeError("缺少参考音频（F5-TTS 的音色和情绪都来自参考音）")
        ref_text = (req.get("emotion") or {}).get("audio_text") or req.get("ref_text") or ""
        if not ref_text.strip():
            raise RuntimeError("缺少参考文本：F5-TTS 需要参考音里念的字（参考音库里的 .txt）")
        out = req.get("out") or os.path.join(os.path.dirname(ref), "f5_out.wav")
        speed = float(req.get("speed", 1.0) or 1.0)
        nfe = int(req.get("nfe_step", 8) or 8)
        progress(0.2)
        wav, sr, _spec = self.tts.infer(ref_file=ref, ref_text=ref_text, gen_text=text,
                                        speed=max(0.5, min(2.0, speed)), nfe_step=nfe,
                                        file_wave=out, show_info=lambda *a, **k: None)
        progress(0.95)
        if not os.path.exists(out):
            raise RuntimeError("模型没有产生音频文件")
        return out, int(sr or 24000)
