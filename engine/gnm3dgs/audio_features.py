"""Offline dual-encoder Mandarin speech feature extractor at exact target FPS.

Fuses HuBERT-Large (ll60k) + native Chinese wav2vec2-base + 32-bin log-Mel +
per-frame RMS / dRMS / spectral flux (2,851 dims total) with 0.20s edge padding
and overlap-add chunking for arbitrary-length audio.
"""
from __future__ import annotations

import os
from pathlib import Path

import numpy as np
from scipy.io import wavfile
import torch
import torch.nn.functional as F
import torchaudio
from safetensors.torch import load_file
from transformers import HubertModel, Wav2Vec2Config, Wav2Vec2Model


class DualMandarinAudioEncoder:
    """Extracts complementary Mandarin articulatory + phonetic + acoustic features."""

    def __init__(
        self,
        hubert_dir: str | Path,
        wav2vec2_path: str | Path,
        device: str = "cuda",
    ):
        os.environ.setdefault("HF_HUB_OFFLINE", "1")
        os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
        self.device = torch.device(device)

        self.hubert = HubertModel.from_pretrained(
            str(hubert_dir), local_files_only=True
        ).to(self.device).eval()

        w2v_sd = load_file(str(wav2vec2_path))
        clean_sd = {}
        for k, v in w2v_sd.items():
            nk = k[len("wav2vec2."):] if k.startswith("wav2vec2.") else k
            if nk.startswith(("feature_extractor.", "feature_projection.", "encoder.", "masked_spec_embed")):
                clean_sd[nk] = v.float()
        cfg = Wav2Vec2Config(
            hidden_size=768,
            num_hidden_layers=12,
            num_attention_heads=12,
            intermediate_size=3072,
            feat_extract_norm="group",
            do_stable_layer_norm=("encoder.layer_norm.weight" in clean_sd),
        )
        self.w2v_zh = Wav2Vec2Model(cfg)
        self.w2v_zh.load_state_dict(clean_sd, strict=False)
        self.w2v_zh = self.w2v_zh.to(self.device).eval()

        self.mel_tf = torchaudio.transforms.MelSpectrogram(
            sample_rate=16000, n_fft=512, win_length=400, hop_length=160, n_mels=32
        ).to(self.device)

    @torch.no_grad()
    def extract(self, wav_path: str | Path, num_frames: int, fps: float = 25.0) -> np.ndarray:
        """Return (num_frames, 2851) float32 features aligned to frame centers."""
        sr, pcm = wavfile.read(str(wav_path))
        if pcm.dtype == np.int16:
            arr = pcm.astype(np.float32) / 32768.0
        elif pcm.dtype == np.int32:
            arr = pcm.astype(np.float32) / 2147483648.0
        else:
            arr = pcm.astype(np.float32)
        if arr.ndim == 2:
            arr = arr.mean(axis=1)
        wav = torch.from_numpy(arr).unsqueeze(0)
        if sr != 16000:
            wav = torchaudio.functional.resample(wav, sr, 16000)

        target_samples = int(round(num_frames / fps * 16000))
        if wav.shape[1] < target_samples:
            wav = F.pad(wav, (0, target_samples - wav.shape[1]))
        else:
            wav = wav[:, :target_samples]

        abs_w = wav.abs()
        active = abs_w[abs_w > 0.008]
        if active.numel() > 1600:
            act_rms = float(active.pow(2).mean().sqrt().item())
            gain = min(4.0, 0.106 / max(act_rms, 1e-4))
            peak = float(abs_w.max().item())
            if peak * gain > 0.98:
                gain = 0.98 / max(peak, 1e-5)
            wav = wav * gain

        wav_gpu = wav.to(self.device)
        hop_frame = max(1, int(round(16000.0 / fps)))
        rms_raw = wav_gpu.pow(2).unfold(1, hop_frame, hop_frame).mean(dim=-1).sqrt()
        if rms_raw.shape[1] != num_frames:
            rms_raw = F.interpolate(
                rms_raw.unsqueeze(1), size=num_frames, mode="linear", align_corners=False
            ).squeeze(1)
        log_rms = torch.log1p(rms_raw[0] * 30.0).unsqueeze(-1)
        d_rms = torch.cat([torch.zeros(1, 1, device=self.device), log_rms[1:] - log_rms[:-1]], dim=0)

        mel = torch.log1p(self.mel_tf(wav_gpu) * 10.0)
        mel_25 = F.interpolate(mel, size=num_frames, mode="linear", align_corners=False)[0].T
        flux = torch.cat(
            [torch.zeros(1, 1, device=self.device), (mel_25[1:] - mel_25[:-1]).clamp(min=0).mean(dim=-1, keepdim=True)],
            dim=0,
        )

        pad_frames = 5
        pad_samples = int(round(pad_frames / fps * 16000))
        wav_pad = F.pad(wav_gpu, (pad_samples, pad_samples))
        w_norm = (wav_pad - wav_pad.mean()) / (wav_pad.std() + 1e-6)
        total_f = num_frames + 2 * pad_frames

        def run_ssl_chunked(model, w_in, layers_fn):
            max_s = 16000 * 24
            if w_in.shape[1] <= max_s:
                out = model(w_in, output_hidden_states=True)
                return layers_fn(out.hidden_states)
            step = 16000 * 20
            chunks = []
            for st in range(0, w_in.shape[1], step):
                ed = min(w_in.shape[1], st + max_s)
                out = model(w_in[:, st:ed], output_hidden_states=True)
                chunks.append((st, ed, layers_fn(out.hidden_states)))
            total_t = int(round(w_in.shape[1] / 320.0))
            acc = torch.zeros(1, total_t, chunks[0][2].shape[-1], device=self.device)
            cnt = torch.zeros(1, total_t, 1, device=self.device)
            for st, ed, feat in chunks:
                t0_i = int(round(st / 320.0))
                t1_i = min(total_t, int(round(ed / 320.0)))
                f_rs = F.interpolate(
                    feat.transpose(1, 2), size=max(1, t1_i - t0_i), mode="linear", align_corners=False
                ).transpose(1, 2)
                acc[:, t0_i:t1_i] += f_rs
                cnt[:, t0_i:t1_i] += 1.0
            return acc / cnt.clamp(min=1.0)

        h_cat = run_ssl_chunked(
            self.hubert,
            w_norm,
            lambda hs: torch.cat([(hs[8] + hs[12] + hs[16]) / 3.0, (hs[20] + hs[24]) / 2.0], dim=-1),
        )
        h_25 = F.interpolate(
            h_cat.transpose(1, 2), size=total_f, mode="linear", align_corners=False
        )[0].T[pad_frames:pad_frames + num_frames]

        w_mid = run_ssl_chunked(
            self.w2v_zh, w_norm, lambda hs: (hs[5] + hs[8] + hs[11]) / 3.0
        )
        w_25 = F.interpolate(
            w_mid.transpose(1, 2), size=total_f, mode="linear", align_corners=False
        )[0].T[pad_frames:pad_frames + num_frames]

        feats = torch.cat([h_25, w_25, mel_25, log_rms, d_rms, flux], dim=-1)
        return feats.cpu().numpy().astype(np.float32)
