import numpy as np
import torch
from skimage import measure


class DiffDMC(torch.nn.Module):
    """CPU stand-in for diso.DiffDMC (CUDA-only): marching cubes on the SDF, NaN = outside."""

    def __init__(self, dtype=torch.float32):
        super().__init__()

    def forward(self, sdf, deform=None, return_quads=False, normalize=False):
        s = sdf.detach().float().cpu().numpy()
        s = np.where(np.isnan(s), 1.0, s)
        v, f, _, _ = measure.marching_cubes(s, 0.0, method="lewiner")
        return torch.from_numpy(v.astype(np.float32)), torch.from_numpy(f[:, ::-1].astype(np.int64).copy())
