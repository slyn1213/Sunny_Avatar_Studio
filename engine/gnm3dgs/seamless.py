"""Seamless un-premultiplied inward-eroded compositor & palindrome plate indexing."""
from __future__ import annotations

from pathlib import Path
import cv2
import numpy as np


def pingpong_indices(base_len: int, target_len: int) -> np.ndarray:
    """Smooth palindrome indexing (0..N-1..1..N-1) so long audio never jump-cuts."""
    if base_len <= 0:
        raise ValueError("base_len must be positive")
    if target_len <= 0:
        return np.empty((0,), dtype=np.int64)
    if base_len == 1:
        return np.zeros((target_len,), dtype=np.int64)
    if target_len <= base_len:
        return np.arange(target_len, dtype=np.int64)
    cycle = np.concatenate([np.arange(base_len), np.arange(base_len - 2, 0, -1)])
    reps = (target_len + len(cycle) - 1) // len(cycle)
    return np.tile(cycle, reps)[:target_len].astype(np.int64)


def read_video_rgb(path: str | Path) -> np.ndarray:
    """Decode all video frames as (N, H, W, 3) uint8 RGB."""
    cap = cv2.VideoCapture(str(path))
    frames = []
    try:
        while True:
            ok, bgr = cap.read()
            if not ok:
                break
            frames.append(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
    finally:
        cap.release()
    if not frames:
        raise ValueError(f"Could not read any frames from {path}")
    return np.stack(frames, axis=0)


def project_points(verts: np.ndarray, w2c: np.ndarray, K: np.ndarray) -> np.ndarray:
    """Project (V, 3) world vertices to (V, 2) pixel coordinates."""
    R = w2c[:3, :3]
    t = w2c[:3, 3]
    vc = verts @ R.T + t[None, :]
    z = np.clip(vc[:, 2:3], 1e-5, None)
    uvw = (vc / z) @ K.T
    return uvw[:, :2].astype(np.float32)


def fill_solid_silhouette(uv: np.ndarray, tris: np.ndarray, height: int, width: int) -> np.ndarray:
    """Rasterize triangles individually (avoiding fillPoly even-odd XOR holes) and fill internal gaps."""
    mask = np.zeros((height, width), dtype=np.uint8)
    pts = np.round(uv[tris]).astype(np.int32)
    for tri in pts:
        cv2.fillConvexPoly(mask, tri, 255)
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, k)
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    solid = np.zeros_like(mask)
    if contours:
        cv2.drawContours(solid, contours, -1, 255, thickness=-1)
    return solid


def build_seamless_comp_mask(
    verts: np.ndarray,
    tris_active: np.ndarray,
    tris_oral: np.ndarray,
    w2c: np.ndarray,
    K: np.ndarray,
    roi_w: int,
    roi_h: int,
    x0: int,
    y0: int,
    render_alpha: np.ndarray,
) -> tuple[np.ndarray, tuple[int, int, int, int]]:
    """Build an interior compositing mask that never samples semi-transparent 3DGS edges."""
    uv = project_points(verts, w2c, K)
    uv[:, 0] -= x0
    uv[:, 1] -= y0

    solid_mesh = fill_solid_silhouette(uv, tris_active, roi_h, roi_w) > 127
    solid_alpha = render_alpha >= 0.90
    sa_u8 = solid_alpha.astype(np.uint8) * 255
    sa_u8 = cv2.morphologyEx(sa_u8, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11)))
    valid_interior = solid_mesh & (sa_u8 > 127)

    dist = cv2.distanceTransform(valid_interior.astype(np.uint8), cv2.DIST_L2, 5)
    t = np.clip((dist - 14.0) / 24.0, 0.0, 1.0)
    comp_mask = (0.5 - 0.5 * np.cos(np.pi * t)).astype(np.float32)

    safe_guard = cv2.GaussianBlur((render_alpha >= 0.94).astype(np.float32), (0, 0), 3.0)
    comp_mask = comp_mask * np.clip((safe_guard - 0.5) * 2.0, 0.0, 1.0)

    oral_uv = uv[tris_oral.ravel()]
    mx0 = max(0, int(np.floor(oral_uv[:, 0].min())) - 24)
    my0 = max(0, int(np.floor(oral_uv[:, 1].min())) - 18)
    mx1 = min(roi_w, int(np.ceil(oral_uv[:, 0].max())) + 24)
    my1 = min(roi_h, int(np.ceil(oral_uv[:, 1].max())) + 28)
    return comp_mask, (mx0, my0, mx1, my1)


def composite_seamless(
    plate_rgb: np.ndarray,
    render_rgb: np.ndarray,
    render_alpha: np.ndarray,
    comp_mask: np.ndarray,
    x0: int,
    y0: int,
    crop_offset_y: int = 330,
) -> np.ndarray:
    """Un-premultiply 3DGS RGB, match low-frequency collar lighting, and linear-blend onto 1080p plate."""
    dst = plate_rgb.copy()
    rh, rw = render_rgb.shape[:2]
    px0, py0 = x0, y0 + crop_offset_y

    p = dst[py0:py0 + rh, px0:px0 + rw].astype(np.float32) / 255.0
    a_safe = np.clip(render_alpha, 0.05, 1.0)[:, :, None]
    f = np.clip(render_rgb / a_safe, 0.0, 1.0).astype(np.float32)

    ring = ((comp_mask > 0.05) & (comp_mask < 0.90) & (render_alpha > 0.92)).astype(np.float32)
    if ring.sum() > 80:
        diff = p - f
        valid = ring * (np.max(np.abs(diff), axis=2) < 0.12).astype(np.float32)
        sm = cv2.resize(
            np.dstack([diff * valid[:, :, None], valid]),
            None, fx=0.25, fy=0.25, interpolation=cv2.INTER_AREA,
        )
        sm = cv2.GaussianBlur(sm, (0, 0), 7.0)
        field = sm[:, :, :3] / (0.03 + sm[:, :, 3:])
        field = cv2.resize(field, (rw, rh), interpolation=cv2.INTER_LINEAR)
        f = np.clip(f + np.clip(field, -0.05, 0.05), 0.0, 1.0)

    w = comp_mask[:, :, None]
    out_lin = (np.maximum(p, 0.0) ** 2.2) * (1.0 - w) + (np.maximum(f, 0.0) ** 2.2) * w
    out_srgb = np.clip(out_lin, 0.0, 1.0) ** (1.0 / 2.2)
    dst[py0:py0 + rh, px0:px0 + rw] = np.round(out_srgb * 255.0).astype(np.uint8)
    return dst
