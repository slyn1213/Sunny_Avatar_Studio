"""Production CLI for Sunny Avatar Studio v0.2.0 GNM-Rigged 3DGS + Audio2GNM engine.

All paths are supplied via CLI flags or settings.json — no personal paths or model
weights are bundled in this repository.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import numpy as np


def select_closed_rest_expr(base_fit, gnm_head_path: Path | None = None, k_closed: int = 5) -> np.ndarray:
    """Find the person's closed-lip rest expression[200:382] from base_fit (with or without vertices)."""
    expr_all = base_fit["expression"]
    if "vertices" in base_fit:
        v_fit = base_fit["vertices"]
        lip_gap = np.abs(v_fit[:, 12280, 1] - v_fit[:, 12282, 1])
    elif gnm_head_path is not None:
        head = np.load(str(gnm_head_path))
        v_tpl = head["template_vertex_positions"]
        exp_b = head["expression_basis"]
        tpl_gap = float(v_tpl[12280, 1] - v_tpl[12282, 1])
        gap_basis = (exp_b[:, 12280, 1] - exp_b[:, 12282, 1]).astype(np.float32)
        lip_gap = np.abs(tpl_gap + expr_all.astype(np.float32) @ gap_basis)
    else:
        raise ValueError("Need either vertices in base_fit or gnm_head_path to select closed rest pose")
    k = min(k_closed, len(lip_gap))
    closed_idx = np.argsort(lip_gap)[:k]
    return expr_all[closed_idx, 200:382].mean(axis=0).astype(np.float32)


def compute_frame_rms_db(audio_path: Path, num_frames: int, fps: float = 25.0) -> tuple[np.ndarray, np.ndarray]:
    """Compute exact per-frame full RMS and first-half RMS in dBFS (handles cross-frame onsets)."""
    from scipy.io import wavfile
    sr, pcm = wavfile.read(str(audio_path))
    if pcm.dtype == np.int16:
        arr = pcm.astype(np.float32) / 32768.0
    elif pcm.dtype == np.int32:
        arr = pcm.astype(np.float32) / 2147483648.0
    else:
        arr = pcm.astype(np.float32)
    if arr.ndim == 2:
        arr = arr.mean(axis=1)
    active = np.abs(arr)[np.abs(arr) > 0.008]
    if active.size > int(sr * 0.1):
        act_rms = float(np.sqrt(np.mean(active * active)))
        gain = min(4.0, 0.106 / max(act_rms, 1e-4))
        peak = float(np.max(np.abs(arr)))
        if peak * gain > 0.98:
            gain = 0.98 / max(peak, 1e-5)
        arr = arr * gain
    rms_db = np.full((num_frames,), -100.0, dtype=np.float32)
    first_half_db = np.full((num_frames,), -100.0, dtype=np.float32)
    for i in range(num_frames):
        s0 = int(round(i * sr / fps))
        s1 = int(round((i + 1) * sr / fps))
        sm = max(s0 + 1, (s0 + s1) // 2)
        seg = arr[s0:max(s0 + 1, min(len(arr), s1))]
        seg_h = arr[s0:min(len(arr), sm)]
        if len(seg) > 0:
            rms_db[i] = 20.0 * np.log10(max(float(np.sqrt(np.mean(seg * seg))), 1e-5))
        if len(seg_h) > 0:
            first_half_db[i] = 20.0 * np.log10(max(float(np.sqrt(np.mean(seg_h * seg_h))), 1e-5))
    return rms_db, first_half_db


def scale_expression_around_rest(
    pred_expr_182: np.ndarray,
    rest_expr_182: np.ndarray,
    expr_gain: float = 1.15,
) -> np.ndarray:
    """Scale active lower-face articulation around the closed-lip rest pose."""
    gain = float(expr_gain)
    if abs(gain - 1.0) <= 1e-4:
        return pred_expr_182.astype(np.float32)
    return (rest_expr_182[None, :] + (pred_expr_182 - rest_expr_182[None, :]) * gain).astype(np.float32)


def apply_silence_lip_closure(
    pred_expr_182: np.ndarray,
    rest_expr_182: np.ndarray,
    rms_db: np.ndarray,
    first_half_db: np.ndarray | None = None,
    sil_db: float = -42.0,
    voice_db: float = -32.0,
) -> np.ndarray:
    """Gate genuine silence frames and late cross-frame onsets to closed-lip rest pose.

    Prevents bidirectional GRU lookahead from pre-opening lips during silent stop-holds
    before sentence-initial bilabials (b/p/m), mid-frame onset crossings, or trailing silence.
    """
    eff_db = rms_db.astype(np.float32).copy()
    if first_half_db is not None:
        # When previous frame is silent and the first half of the current frame is still silent,
        # use the first-half level so mid-frame onsets don't pre-open lips 20ms early.
        prev_sil = np.concatenate([[True], rms_db[:-1] <= sil_db])
        late_onset = prev_sil & (first_half_db <= sil_db)
        eff_db = np.where(late_onset, first_half_db, eff_db)
    t = np.clip((voice_db - eff_db) / max(voice_db - sil_db, 1e-3), 0.0, 1.0)
    w_sil = (t * t * (3.0 - 2.0 * t)).astype(np.float32)[:, None]
    return (pred_expr_182 * (1.0 - w_sil) + rest_expr_182[None, :] * w_sil).astype(np.float32)


def _resolve_person_files(person_dir: Path) -> dict[str, Path]:
    base = person_dir / "model" / "gnm3dgs"
    return {
        "a2g_ckpt": base / "audio2gnm_ens.pt",
        "gs_ckpt": base / "gnm_3dgs_model.pt",
        "base_fit": base / "base_fit.npz",
        "base_plate": base / "base_plate.mp4",
    }


def render_avatar(
    audio_path: Path,
    out_path: Path,
    a2g_ckpt: Path,
    gs_ckpt: Path,
    base_fit_path: Path,
    base_plate_path: Path,
    gnm_head_path: Path,
    hubert_dir: Path,
    wav2vec2_path: Path,
    crop_1080x1040: bool = False,
    fps: float = 25.0,
    expr_gain: float = 1.15,
    step_file: Path | None = None,
) -> dict:
    """Drive a GNM-Rigged 3DGS avatar from any Mandarin WAV and write an H.264/AAC MP4."""
    from scipy.io import wavfile
    import torch
    from .audio_features import DualMandarinAudioEncoder
    from .gnm_torch_head import GNMHeadTorch
    from .gnm_3dgs_model import GNMRigged3DGS
    from .audio2gnm import Audio2GNMNet
    from .seamless import read_video_rgb, pingpong_indices, build_seamless_comp_mask, composite_seamless

    def note(msg: str) -> None:
        print(msg, flush=True)
        if step_file is not None:
            tmp = step_file.with_suffix(".tmp")
            tmp.write_text(msg, encoding="utf-8")
            tmp.replace(step_file)

    if not torch.cuda.is_available():
        raise RuntimeError("GNM-3DGS 渲染需要 NVIDIA CUDA 显卡。")

    t0 = time.time()
    device = torch.device("cuda")
    sr, pcm = wavfile.read(str(audio_path))
    dur_s = len(pcm) / float(sr)
    num_frames = max(1, int(round(dur_s * fps)))

    note("提取双编码器中文语音特征")
    enc = DualMandarinAudioEncoder(hubert_dir=hubert_dir, wav2vec2_path=wav2vec2_path, device="cuda")
    feats = enc.extract(audio_path, num_frames, fps=fps)
    del enc
    torch.cuda.empty_cache()

    note("预测 3D 口型与下颌表情")
    a2g_ck = torch.load(str(a2g_ckpt), map_location=device, weights_only=False)
    x_norm = (feats - a2g_ck["x_mean"]) / a2g_ck["x_std"]
    x_t = torch.from_numpy(x_norm.astype(np.float32)).to(device).unsqueeze(0)
    y_mean_t = torch.from_numpy(a2g_ck["y_mean"].astype(np.float32)).to(device)

    net = Audio2GNMNet(a2g_ck["in_dim"], a2g_ck["out_dim"], a2g_ck["hidden"], dropout=0.0).to(device)
    preds = []
    with torch.no_grad():
        sds = a2g_ck.get("ensemble_state_dicts") or [a2g_ck["state_dict"]]
        for sd in sds:
            net.load_state_dict({k: v.to(device) for k, v in sd.items()})
            net.eval()
            preds.append((net(x_t)[0] + y_mean_t).cpu().numpy())
    pred_expr_182 = np.mean(preds, axis=0).astype(np.float32)

    base_fit = np.load(str(base_fit_path))
    rest_expr_182 = select_closed_rest_expr(base_fit, gnm_head_path=gnm_head_path)
    pred_expr_182 = scale_expression_around_rest(pred_expr_182, rest_expr_182, expr_gain=expr_gain)
    rms_db, first_half_db = compute_frame_rms_db(audio_path, num_frames, fps=fps)
    pred_expr_182 = apply_silence_lip_closure(pred_expr_182, rest_expr_182, rms_db, first_half_db=first_half_db)

    base_plates = read_video_rgb(base_plate_path)
    base_n = min(len(base_plates), len(base_fit["expression"]))
    pidx = pingpong_indices(base_n, num_frames)

    gnm = GNMHeadTorch(gnm_head_path, device="cuda")
    ident = torch.from_numpy(base_fit["identity"][None, :].astype(np.float32)).to(device)
    expr_full = base_fit["expression"][pidx].copy().astype(np.float32)
    expr_full[:, 200:382] = pred_expr_182
    rots = torch.from_numpy(base_fit["rotations"][pidx].astype(np.float32)).to(device)
    trans = torch.from_numpy(base_fit["translation"][pidx].astype(np.float32)).to(device)

    verts_list = []
    with torch.no_grad():
        for s in range(0, num_frames, 128):
            e = min(num_frames, s + 128)
            verts_list.append(gnm(ident, torch.from_numpy(expr_full[s:e]).to(device), rots[s:e], trans[s:e]))
        verts_seq = torch.cat(verts_list, dim=0)

    note("渲染 3DGS 下半脸并无痕合成")
    ck = torch.load(str(gs_ckpt), map_location=device, weights_only=False)
    model_3dgs = GNMRigged3DGS(
        ck["tri_indices"], ck["is_oral"], sh_degree=ck["sh_degree"], expr_dim=ck["expr_dim"], device="cuda"
    )
    model_3dgs.binding = ck["state_dict"]["binding"]
    for k in ["xyz_local", "scale_local", "quat_local", "opacity_logit", "sh_dc", "sh_rest", "expr_color_w"]:
        setattr(model_3dgs, k, torch.nn.Parameter(ck["state_dict"][k]))
    model_3dgs.eval()

    x0, y0, rw, rh = ck["roi"]
    crop_y = int(ck["crop_offset_y"])
    K_full = ck["K_full"].astype(np.float32)
    K_roi_t = torch.from_numpy(ck["K_roi"].astype(np.float32)).to(device)
    w2c_np = ck["world_to_camera"].astype(np.float32)
    w2c_t = torch.from_numpy(w2c_np).to(device)
    tris = ck["tri_indices"]
    tris_oral = tris[ck["is_oral"]]
    bg_black = torch.zeros(3, device=device)
    expr_low_t = torch.from_numpy(expr_full[:, 200:216] / 3.0).to(device)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    w_out, h_out = (1080, 1040) if crop_1080x1040 else (base_plates.shape[2], base_plates.shape[1])

    cmd = [
        "ffmpeg", "-v", "error", "-y",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w_out}x{h_out}", "-r", f"{fps:.3f}", "-i", "-",
        "-i", str(audio_path), "-map", "0:v", "-map", "1:a",
        "-c:v", "libx264", "-crf", "14", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-ar", "48000", "-b:a", "160k",
        "-shortest", "-movflags", "+faststart", str(out_path),
    ]
    pipe = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    try:
        with torch.no_grad():
            for i in range(num_frames):
                r_t, a_t, _ = model_3dgs.render(
                    verts_seq[i], w2c_t, K_roi_t, rw, rh, bg_black, expr_low_t[i], model_3dgs.sh_degree
                )
                r_np = r_t.cpu().numpy()
                a_np = a_t.cpu().numpy()[:, :, 0]
                cm, _ = build_seamless_comp_mask(
                    verts_seq[i].cpu().numpy(), tris, tris_oral, w2c_np, K_full, rw, rh, x0, y0, a_np
                )
                comp = composite_seamless(base_plates[pidx[i]], r_np, a_np, cm, x0, y0, crop_y)
                if crop_1080x1040:
                    comp = comp[crop_y:crop_y + 1040, 0:1080]
                pipe.stdin.write(comp.tobytes())
    finally:
        if pipe.stdin:
            pipe.stdin.close()
    if pipe.wait() != 0:
        raise RuntimeError("FFmpeg 封装 GNM-3DGS 视频失败。")

    elapsed = time.time() - t0
    return {
        "engine": "gnm3dgs",
        "frames": num_frames,
        "width": w_out,
        "height": h_out,
        "fps": fps,
        "elapsed_sec": round(elapsed, 2),
        "output": str(out_path),
    }


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="Sunny Avatar Studio v0.2.0 GNM-3DGS CLI")
    sub = ap.add_subparsers(dest="command", required=True)

    r = sub.add_parser("render", help="Render a Mandarin WAV onto a GNM-3DGS avatar profile")
    r.add_argument("--audio", required=True, type=Path, help="Input Mandarin WAV")
    r.add_argument("--out", required=True, type=Path, help="Output MP4 path")
    r.add_argument("--person-dir", type=Path, help="Person profile directory containing model/gnm3dgs/")
    r.add_argument("--a2g-ckpt", type=Path, help="Override Audio2GNM checkpoint path")
    r.add_argument("--gs-ckpt", type=Path, help="Override GNM-3DGS checkpoint path")
    r.add_argument("--base-fit", type=Path, help="Override base GNM fit .npz path")
    r.add_argument("--base-plate", type=Path, help="Override base 1080x1920 plate .mp4 path")
    r.add_argument("--gnm-head", type=Path, help="Path to gnm_head.npz")
    r.add_argument("--hubert-dir", type=Path, help="Path to local hubert-large-ll60k directory")
    r.add_argument("--wav2vec2", type=Path, help="Path to wav2vec2-chinese-base_fp16.safetensors")
    r.add_argument("--crop-1080x1040", action="store_true", help="Output clean 1080x1040 half-body framing")
    r.add_argument("--fps", type=float, default=25.0)
    r.add_argument("--expr-gain", type=float, default=1.15, help="Lower-face articulation gain around closed rest pose")
    r.add_argument("--step-file", type=Path, help="Optional status step file")
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "render":
        cfg = {}
        settings_env = os.environ.get("SAS_SETTINGS")
        if settings_env and Path(settings_env).is_file():
            cfg = json.loads(Path(settings_env).read_text("utf-8-sig"))
        gcfg = cfg.get("gnm3dgs") if isinstance(cfg.get("gnm3dgs"), dict) else {}

        pfiles = _resolve_person_files(args.person_dir) if args.person_dir else {}
        a2g_ckpt = args.a2g_ckpt or pfiles.get("a2g_ckpt")
        gs_ckpt = args.gs_ckpt or pfiles.get("gs_ckpt")
        base_fit = args.base_fit or pfiles.get("base_fit")
        base_plate = args.base_plate or pfiles.get("base_plate")
        gnm_head = args.gnm_head or (Path(gcfg["gnm_head"]) if gcfg.get("gnm_head") else None)
        hubert_dir = args.hubert_dir or (Path(gcfg["hubert"]) if gcfg.get("hubert") else None)
        wav2vec2 = args.wav2vec2 or (Path(cfg["encoder"]) if cfg.get("encoder") else None)

        missing = [
            name for name, val in (
                ("a2g_ckpt", a2g_ckpt),
                ("gs_ckpt", gs_ckpt),
                ("base_fit", base_fit),
                ("base_plate", base_plate),
                ("gnm_head", gnm_head),
                ("hubert_dir", hubert_dir),
                ("wav2vec2", wav2vec2),
            )
            if val is None or not Path(val).exists()
        ]
        if missing:
            raise SystemExit(f"缺少 GNM-3DGS 必需文件: {', '.join(missing)}")

        meta = render_avatar(
            audio_path=args.audio,
            out_path=args.out,
            a2g_ckpt=Path(a2g_ckpt),
            gs_ckpt=Path(gs_ckpt),
            base_fit_path=Path(base_fit),
            base_plate_path=Path(base_plate),
            gnm_head_path=Path(gnm_head),
            hubert_dir=Path(hubert_dir),
            wav2vec2_path=Path(wav2vec2),
            crop_1080x1040=args.crop_1080x1040,
            fps=args.fps,
            expr_gain=args.expr_gain,
            step_file=args.step_file,
        )
        print(json.dumps(meta, ensure_ascii=False), flush=True)
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
