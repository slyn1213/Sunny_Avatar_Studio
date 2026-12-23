"""GNM-Rigged 3D Gaussian Splatting model (GaussianAvatars formulation on GNM v4 Head).

Each 3D Gaussian is bound to a parent triangle of the lower-face + oral cavity
mesh (skin, lips, chin, cheeks, teeth, gums, tongue, mouth_sock). During animation,
triangle frames deform all bound Gaussians in 3D world space and render via gsplat.
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Dict, Tuple

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from gsplat import rasterization


def rotmat_to_quat_wxyz(R: torch.Tensor) -> torch.Tensor:
    """Convert (..., 3, 3) rotation matrices to unit quaternions (..., 4) in (w, x, y, z)."""
    m00, m01, m02 = R[..., 0, 0], R[..., 0, 1], R[..., 0, 2]
    m10, m11, m12 = R[..., 1, 0], R[..., 1, 1], R[..., 1, 2]
    m20, m21, m22 = R[..., 2, 0], R[..., 2, 1], R[..., 2, 2]

    trace = m00 + m11 + m22
    q0 = torch.stack([trace + 1.0, m21 - m12, m02 - m20, m10 - m01], dim=-1)
    q1 = torch.stack([m21 - m12, 1.0 + m00 - m11 - m22, m01 + m10, m02 + m20], dim=-1)
    q2 = torch.stack([m02 - m20, m01 + m10, 1.0 - m00 + m11 - m22, m12 + m21], dim=-1)
    q3 = torch.stack([m10 - m01, m02 + m20, m12 + m21, 1.0 - m00 - m11 + m22], dim=-1)

    c0 = trace > 0.0
    c1 = (~c0) & (m00 >= m11) & (m00 >= m22)
    c2 = (~c0) & (~c1) & (m11 >= m22)

    q = torch.where(c0[..., None], q0, torch.where(c1[..., None], q1, torch.where(c2[..., None], q2, q3)))
    return F.normalize(q, dim=-1, eps=1e-8)


def quat_mul_wxyz(q1: torch.Tensor, q2: torch.Tensor) -> torch.Tensor:
    """Hamilton product of two (..., 4) quaternions in (w, x, y, z)."""
    w1, x1, y1, z1 = q1.unbind(dim=-1)
    w2, x2, y2, z2 = q2.unbind(dim=-1)
    return torch.stack([
        w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2,
        w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2,
        w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2,
        w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2,
    ], dim=-1)


def compute_triangle_frames(
    verts: torch.Tensor, tri_indices: torch.Tensor
) -> Tuple[torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor]:
    """Compute per-triangle centroid, rotation matrix, quaternion (wxyz), and isotropic scale."""
    v0 = verts[tri_indices[:, 0]]
    v1 = verts[tri_indices[:, 1]]
    v2 = verts[tri_indices[:, 2]]

    e0 = v1 - v0
    e1 = v2 - v0

    len0 = e0.norm(dim=-1).clamp(min=1e-7)
    x_axis = e0 / len0.unsqueeze(-1)

    n_raw = torch.cross(e0, e1, dim=-1)
    n_axis = F.normalize(n_raw, dim=-1, eps=1e-8)
    y_axis = torch.cross(n_axis, x_axis, dim=-1)

    height = (e1 * y_axis).sum(dim=-1).abs().clamp(min=1e-7)
    scales = 0.5 * (len0 + height)

    R = torch.stack([x_axis, y_axis, n_axis], dim=-1)
    quats = rotmat_to_quat_wxyz(R)
    centers = (v0 + v1 + v2) / 3.0
    return centers, R, quats, scales


def select_gnm_lowerface_triangles(gnm_npz_path: str | Path) -> Dict[str, np.ndarray]:
    """Select active lower-face + oral cavity + upper-neck triangles from GNM v4 Head."""
    F_data = np.load(str(gnm_npz_path))
    v_mm = F_data["template_vertex_positions"] * 1000.0
    x, y, z = v_mm[:, 0], v_mm[:, 1], v_mm[:, 2]
    tris = F_data["triangles"].astype(np.int64)
    names = list(F_data["vertex_group_names"])
    vg = F_data["vertex_groups"]

    def grp(name: str) -> np.ndarray:
        return vg[names.index(name)] > 0.5

    oral_verts = (
        grp("upper_lip")
        | grp("lower_lip")
        | grp("mouth_sock")
        | grp("tongue")
        | grp("gums")
        | grp("teeth")
        | grp("upper_teeth_and_gums")
        | grp("lower_teeth_and_gums")
    )
    lip_skin_verts = grp("upper_lip_region") | grp("lower_lip_region") | grp("chin_region")

    eye_exclude = (
        grp("eyes") | grp("eye_sockets") | grp("forehead_region") | grp("ears")
        | grp("left_orbital_region") | grp("right_orbital_region")
    )
    skin_lower = (
        grp("skin")
        & (~eye_exclude)
        & (y >= 152.0)
        & (y <= 264.0)
        & (np.abs(x) <= 80.0)
        & (z >= 36.0)
    )

    active_verts = oral_verts | lip_skin_verts | skin_lower
    tri_active_mask = active_verts[tris].all(axis=1)
    active_tris = tris[tri_active_mask]
    tri_oral = oral_verts[active_tris].any(axis=1) | lip_skin_verts[active_tris].all(axis=1)

    def smoothstep(t: np.ndarray) -> np.ndarray:
        t = np.clip(t, 0.0, 1.0)
        return t * t * (3.0 - 2.0 * t)

    feather = (
        smoothstep((262.0 - y) / 18.0)
        * smoothstep((y - 160.0) / 18.0)
        * smoothstep((74.0 - np.abs(x)) / 18.0)
        * smoothstep((z - 48.0) / 22.0)
    )
    feather[oral_verts | lip_skin_verts] = 1.0
    tri_core = feather[active_tris].mean(axis=1) > 0.65

    return {
        "tri_indices": active_tris,
        "is_oral": tri_oral,
        "is_core": tri_core,
        "vert_feather": feather.astype(np.float32),
    }


class GNMRigged3DGS(nn.Module):
    """Triangle-rigged 3D Gaussian Splatting model on GNM v4 Head."""

    def __init__(
        self,
        tri_indices: np.ndarray,
        is_oral: np.ndarray,
        sh_degree: int = 2,
        expr_dim: int = 16,
        k_oral: int = 4,
        k_skin: int = 2,
        device: str = "cuda",
    ):
        super().__init__()
        self.sh_degree = sh_degree
        self.num_sh = (sh_degree + 1) ** 2
        self.expr_dim = expr_dim

        tri_t = torch.from_numpy(tri_indices.astype(np.int64)).to(device)
        oral_t = torch.from_numpy(is_oral.astype(np.bool_)).to(device)
        self.register_buffer("tri_indices", tri_t)
        self.register_buffer("tri_is_oral", oral_t)

        counts = np.where(is_oral, k_oral, k_skin)
        parent_tri = np.repeat(np.arange(len(tri_indices), dtype=np.int64), counts)
        n_gauss = len(parent_tri)

        self.register_buffer("binding", torch.from_numpy(parent_tri).to(device))

        rng = np.random.default_rng(20261223)
        xyz_init = np.zeros((n_gauss, 3), dtype=np.float32)
        xyz_init[:, :2] = rng.uniform(-0.35, 0.35, size=(n_gauss, 2)).astype(np.float32)
        xyz_init[:, 2] = rng.uniform(-0.05, 0.05, size=(n_gauss,)).astype(np.float32)

        scale_init = np.full((n_gauss, 3), math.log(0.65), dtype=np.float32)
        scale_init[:, 2] = math.log(0.35)

        quat_init = np.zeros((n_gauss, 4), dtype=np.float32)
        quat_init[:, 0] = 1.0

        opacity_init = np.full((n_gauss, 1), 1.73, dtype=np.float32)
        sh_dc_init = np.zeros((n_gauss, 1, 3), dtype=np.float32)
        sh_rest_init = np.zeros((n_gauss, self.num_sh - 1, 3), dtype=np.float32)
        expr_w_init = np.zeros((n_gauss, expr_dim, 3), dtype=np.float32)

        self.xyz_local = nn.Parameter(torch.from_numpy(xyz_init).to(device))
        self.scale_local = nn.Parameter(torch.from_numpy(scale_init).to(device))
        self.quat_local = nn.Parameter(torch.from_numpy(quat_init).to(device))
        self.opacity_logit = nn.Parameter(torch.from_numpy(opacity_init).to(device))
        self.sh_dc = nn.Parameter(torch.from_numpy(sh_dc_init).to(device))
        self.sh_rest = nn.Parameter(torch.from_numpy(sh_rest_init).to(device))
        self.expr_color_w = nn.Parameter(torch.from_numpy(expr_w_init).to(device))

    @property
    def num_gaussians(self) -> int:
        return int(self.binding.shape[0])

    def get_world_gaussians(
        self, verts: torch.Tensor, expr_low: torch.Tensor | None = None
    ) -> Tuple[torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor]:
        """Deform local Gaussians into world space for a single frame's posed GNM vertices."""
        centers, R, tri_quats, tri_scales = compute_triangle_frames(verts, self.tri_indices)

        b = self.binding
        t_c = centers[b]
        t_R = R[b]
        t_q = tri_quats[b]
        t_s = tri_scales[b]

        offset_world = torch.bmm(t_R, self.xyz_local.unsqueeze(-1)).squeeze(-1) * t_s.unsqueeze(-1)
        means = t_c + offset_world

        q_loc = F.normalize(self.quat_local, dim=-1, eps=1e-8)
        quats = quat_mul_wxyz(t_q, q_loc)
        scales = torch.exp(self.scale_local.clamp(-6.0, 2.0)) * t_s.unsqueeze(-1)
        opacities = torch.sigmoid(self.opacity_logit).squeeze(-1)

        sh_dc = self.sh_dc
        if expr_low is not None:
            delta_dc = 0.45 * torch.tanh(torch.einsum("nkc,k->nc", self.expr_color_w, expr_low))
            sh_dc = sh_dc + delta_dc.unsqueeze(1)
        colors = torch.cat([sh_dc, self.sh_rest], dim=1)
        return means, quats, scales, opacities, colors

    def render(
        self,
        verts: torch.Tensor,
        viewmat: torch.Tensor,
        K: torch.Tensor,
        width: int,
        height: int,
        bg_color: torch.Tensor,
        expr_low: torch.Tensor | None = None,
        active_sh_degree: int | None = None,
    ) -> Tuple[torch.Tensor, torch.Tensor, Dict[str, torch.Tensor]]:
        """Render frame via gsplat."""
        means, quats, scales, opacities, colors = self.get_world_gaussians(verts, expr_low)
        sh_deg = self.sh_degree if active_sh_degree is None else min(active_sh_degree, self.sh_degree)
        k_use = (sh_deg + 1) ** 2
        colors_use = colors[:, :k_use, :]

        render_colors, render_alphas, meta = rasterization(
            means=means,
            quats=quats,
            scales=scales,
            opacities=opacities,
            colors=colors_use,
            viewmats=viewmat.unsqueeze(0),
            Ks=K.unsqueeze(0),
            width=width,
            height=height,
            sh_degree=sh_deg,
            backgrounds=bg_color.view(1, 3),
            packed=False,
            render_mode="RGB",
            near_plane=0.05,
            far_plane=10.0,
        )
        return render_colors[0], render_alphas[0], meta

    def geometric_regularization(self) -> Tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        """Position tether, scale cap, and expression-shading L2 losses."""
        is_oral = self.tri_is_oral[self.binding]
        pos_thresh = torch.where(is_oral, 0.75, 1.25)
        loss_pos = F.relu(self.xyz_local.norm(dim=-1) - pos_thresh).pow(2).mean()

        scale_exp = torch.exp(self.scale_local.clamp(-6.0, 2.0))
        scale_max = torch.where(is_oral, 0.95, 1.45).unsqueeze(-1)
        loss_scale = F.relu(scale_exp - scale_max).pow(2).mean() + F.relu(0.05 - scale_exp).pow(2).mean()
        loss_expr_w = self.expr_color_w.pow(2).mean()
        return loss_pos, loss_scale, loss_expr_w
