"""Personal Mandarin Audio -> GNM v4 lower-face + tongue expression network."""
from __future__ import annotations

import torch
import torch.nn as nn
import torch.nn.functional as F


class ResDilatedBlock(nn.Module):
    def __init__(self, dim: int, dilation: int, dropout: float = 0.2):
        super().__init__()
        self.conv1 = nn.Conv1d(dim, dim, kernel_size=3, padding=dilation, dilation=dilation)
        self.norm1 = nn.GroupNorm(8, dim)
        self.conv2 = nn.Conv1d(dim, dim, kernel_size=3, padding=dilation, dilation=dilation)
        self.norm2 = nn.GroupNorm(8, dim)
        self.drop = nn.Dropout(dropout)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        h = self.drop(F.gelu(self.norm1(self.conv1(x))))
        h = self.drop(F.gelu(self.norm2(self.conv2(h))))
        return x + h


class Audio2GNMNet(nn.Module):
    """Regularized Multi-Scale Dilated TCN + 2-layer BiGRU for Audio -> GNM expression[200:382]."""

    def __init__(self, in_dim: int, out_dim: int = 182, hidden: int = 256, dropout: float = 0.25):
        super().__init__()
        self.in_norm = nn.LayerNorm(in_dim)
        self.in_proj = nn.Sequential(
            nn.Linear(in_dim, hidden),
            nn.GELU(),
            nn.Dropout(dropout),
        )
        self.tcn = nn.Sequential(
            ResDilatedBlock(hidden, dilation=1, dropout=dropout * 0.8),
            ResDilatedBlock(hidden, dilation=2, dropout=dropout * 0.8),
            ResDilatedBlock(hidden, dilation=4, dropout=dropout * 0.8),
        )
        self.gru = nn.GRU(
            input_size=hidden,
            hidden_size=hidden // 2,
            num_layers=2,
            batch_first=True,
            bidirectional=True,
            dropout=dropout * 0.8,
        )
        self.head = nn.Sequential(
            nn.LayerNorm(hidden),
            nn.Linear(hidden, hidden),
            nn.GELU(),
            nn.Dropout(dropout * 0.5),
            nn.Linear(hidden, out_dim),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        h = self.in_proj(self.in_norm(x))
        h = self.tcn(h.transpose(1, 2)).transpose(1, 2)
        h_gru, _ = self.gru(h)
        return self.head(h + h_gru)
