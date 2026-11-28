import torch
import torch.nn.functional as F


def varlen(q, k, v, q_lens, kv_lens=None):
    """[T, H, C] packed sequences -> per-sequence PyTorch SDPA (for machines without xformers / flash_attn)."""
    kv_lens = kv_lens or q_lens
    out, qs, ks = [], 0, 0
    for lq, lk in zip(q_lens, kv_lens):
        a = q[qs:qs + lq].transpose(0, 1)[None]
        b = k[ks:ks + lk].transpose(0, 1)[None]
        c = v[ks:ks + lk].transpose(0, 1)[None]
        out.append(F.scaled_dot_product_attention(a, b, c)[0].transpose(0, 1))
        qs += lq
        ks += lk
    return torch.cat(out, 0)


def batched(q, k, v):
    """[B, N, H, C] -> SDPA."""
    return F.scaled_dot_product_attention(q.transpose(1, 2), k.transpose(1, 2), v.transpose(1, 2)).transpose(1, 2)
