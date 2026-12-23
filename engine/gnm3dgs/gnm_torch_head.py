"""Standalone PyTorch GPU implementation of Google GNM v4 Head forward model.

Matches exact forward kinematics, linear identity/expression blendshapes,
pose correctives, and 4-joint LBS skinning directly from gnm_head.npz.
"""
from __future__ import annotations

from pathlib import Path
import numpy as np
import torch
import torch.nn as nn


def axis_angle_to_rotmat(axis_angle: torch.Tensor) -> torch.Tensor:
    """Rodrigues formula: (..., 3) axis-angle -> (..., 3, 3) rotation matrix."""
    theta2 = (axis_angle * axis_angle).sum(dim=-1, keepdim=True)
    theta = torch.sqrt(theta2 + 1e-12)
    small = theta2 < 1e-8
    k = axis_angle / theta
    kx, ky, kz = k.unbind(dim=-1)
    zeros = torch.zeros_like(kx)
    K = torch.stack([
        torch.stack([zeros, -kz, ky], dim=-1),
        torch.stack([kz, zeros, -kx], dim=-1),
        torch.stack([-ky, kx, zeros], dim=-1),
    ], dim=-2)
    K2 = K @ K
    sin_t = torch.sin(theta).unsqueeze(-1)
    cos_t = torch.cos(theta).unsqueeze(-1)
    eye = torch.eye(3, dtype=axis_angle.dtype, device=axis_angle.device)
    R_rodrigues = eye + sin_t * K + (1.0 - cos_t) * K2

    ax, ay, az = axis_angle.unbind(dim=-1)
    W = torch.stack([
        torch.stack([zeros, -az, ay], dim=-1),
        torch.stack([az, zeros, -ax], dim=-1),
        torch.stack([-ay, ax, zeros], dim=-1),
    ], dim=-2)
    R_small = eye + W + 0.5 * (W @ W)
    return torch.where(small.unsqueeze(-1), R_small, R_rodrigues)


class GNMHeadTorch(nn.Module):
    """Differentiable GPU GNM v4 Head model (world-aligned joint rotations)."""

    def __init__(self, npz_path: str | Path, device: str = "cuda"):
        super().__init__()
        F_data = np.load(str(npz_path))
        self.register_buffer("v_template", torch.from_numpy(F_data["template_vertex_positions"].astype(np.float32)).to(device))
        self.register_buffer("j_template", torch.from_numpy(F_data["template_joint_positions"].astype(np.float32)).to(device))
        self.register_buffer("id_basis", torch.from_numpy(F_data["vertex_identity_basis"].astype(np.float32)).to(device))
        self.register_buffer("j_id_basis", torch.from_numpy(F_data["joint_identity_basis"].astype(np.float32)).to(device))
        self.register_buffer("exp_basis", torch.from_numpy(F_data["expression_basis"].astype(np.float32)).to(device))
        self.register_buffer("lbs_weights", torch.from_numpy(F_data["skinning_weights"].astype(np.float32)).to(device))
        self.joint_parents = [int(p) for p in F_data["joint_parent_indices"]]
        self.num_joints = len(self.joint_parents)
        self.num_vertices = int(self.v_template.shape[0])
        if "pose_correctives_regressor" in F_data:
            pcr = F_data["pose_correctives_regressor"].astype(np.float32)
            self.register_buffer("pose_correctives", torch.from_numpy(pcr).to(device))
        else:
            self.pose_correctives = None

    def forward(
        self,
        identity: torch.Tensor,
        expression: torch.Tensor,
        rotations: torch.Tensor,
        translation: torch.Tensor,
        vertex_subset: torch.Tensor | None = None,
    ) -> torch.Tensor:
        """Compute posed 3D vertices (B, V_or_L, 3) in world space."""
        B = expression.shape[0]
        identity_b = identity.expand(B, -1) if (identity.shape[0] == 1 and B > 1) else identity

        joints = self.j_template.unsqueeze(0) + torch.einsum("bi,ijc->bjc", identity_b, self.j_id_basis)
        rot_mats = axis_angle_to_rotmat(rotations)

        if vertex_subset is not None:
            v_tpl = self.v_template[vertex_subset]
            id_b = self.id_basis[:, vertex_subset, :]
            exp_b = self.exp_basis[:, vertex_subset, :]
            lbs_w = self.lbs_weights[:, vertex_subset]
        else:
            v_tpl = self.v_template
            id_b = self.id_basis
            exp_b = self.exp_basis
            lbs_w = self.lbs_weights

        verts = (
            v_tpl.unsqueeze(0)
            + torch.einsum("bi,ivc->bvc", identity_b, id_b)
            + torch.einsum("be,evc->bvc", expression, exp_b)
        )

        if self.pose_correctives is not None:
            eye = torch.eye(3, dtype=rot_mats.dtype, device=rot_mats.device)
            pose_feat = (rot_mats - eye).reshape(B, self.num_joints * 9)
            if vertex_subset is not None:
                pcr_v = self.pose_correctives.view(self.num_joints * 9, self.num_vertices, 3)[:, vertex_subset, :]
            else:
                pcr_v = self.pose_correctives.view(self.num_joints * 9, self.num_vertices, 3)
            verts = verts + torch.einsum("bf,fvc->bvc", pose_feat, pcr_v)

        root_t = joints[:, 0, :] + translation
        local_t_list = [root_t]
        for j in range(1, self.num_joints):
            p = self.joint_parents[j]
            local_t_list.append(joints[:, j, :] - joints[:, p, :])
        local_t = torch.stack(local_t_list, dim=1)

        world_R = [rot_mats[:, 0]]
        world_t = [local_t[:, 0]]
        for j in range(1, self.num_joints):
            p = self.joint_parents[j]
            Rp = world_R[p]
            tp = world_t[p]
            world_R.append(Rp @ rot_mats[:, j])
            world_t.append((Rp @ local_t[:, j].unsqueeze(-1)).squeeze(-1) + tp)

        R_w = torch.stack(world_R, dim=1)
        t_w = torch.stack(world_t, dim=1)

        deltas = (R_w @ joints.unsqueeze(-1)).squeeze(-1)
        t_b2w = t_w - deltas

        per_v_R = torch.einsum("jv,bjmn->bvmn", lbs_w, R_w)
        per_v_t = torch.einsum("jv,bjm->bvm", lbs_w, t_b2w)

        return (per_v_R @ verts.unsqueeze(-1)).squeeze(-1) + per_v_t
