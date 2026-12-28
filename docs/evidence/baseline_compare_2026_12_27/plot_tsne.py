"""Vẽ feature space (t-SNE) từ figures.json bằng matplotlib -> tsne.svg, tsne.png."""
import json
from pathlib import Path
import numpy as np, matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patheffects import withStroke
from scipy.stats import gaussian_kde
H = Path(__file__).parent; F = json.loads((H / 'figures.json').read_text(encoding='utf-8')); y = np.array(F['y'])
W = ['Tôi', 'Giúp đỡ', 'Cấp cứu', 'Nguy hiểm', 'Gọi điện', 'Chảy máu', 'Bác sĩ', 'Đau mắt', 'Đau bụng', 'Ốm đau', 'Khó thở', 'Nôn ói', 'Ho', 'Tiêu chảy', 'Sổ mũi', 'Mệt mỏi']
C = ['#1f5fa8', '#e07b1f', '#138a72', '#8a5a00', '#d1569a', '#2c8a2c', '#6a4ce2', '#d23b3b']; MK = ['o', '^']
plt.rcParams.update({'font.family': ['Segoe UI', 'DejaVu Sans'], 'font.size': 12, 'svg.fonttype': 'path', 'svg.hashsalt': 'earconnex', 'axes.linewidth': .9})
fig, axs = plt.subplots(2, 1, figsize=(9.4, 13.2), constrained_layout=True)
for ax, k, tag, name in zip(axs, ('RAW', 'A6'), 'ab', ('Toạ độ thô (126 chiều)', 'Biểu diễn Φ (317 chiều)')):
    P = np.array(F[k]['xy'], float); lo, hi = P.min(0), P.max(0); m = (hi - lo) * .07; lo -= m; hi += m
    gx, gy = np.meshgrid(np.linspace(lo[0], hi[0], 220), np.linspace(lo[1], hi[1], 180)); G = np.vstack([gx.ravel(), gy.ravel()]); s = (hi - lo).max() * .016
    boxes = []
    for c in range(16):
        q = P[y == c]; Z = np.exp(-((G[:, :, None] - q.T[:, None, :]) ** 2).sum(0) / (2 * s * s)).sum(1).reshape(gx.shape)
        ax.contourf(gx, gy, Z, levels=[.6, Z.max() + 1], colors=[C[c % 8]], alpha=.13, zorder=1); ax.contour(gx, gy, Z, levels=[.6], colors=[C[c % 8]], linewidths=.8, alpha=.55, zorder=2)
        ax.scatter(*q.T, s=24, c=C[c % 8], marker=MK[c // 8], edgecolors='white', linewidths=.45, zorder=3)
    ax.set(xlim=(lo[0], hi[0]), ylim=(lo[1], hi[1]), xlabel='t-SNE dimension 1', ylabel='t-SNE dimension 2'); ax.grid(color='#e6e9ee', lw=.7, zorder=0); ax.set_axisbelow(True)
    fig.canvas.draw(); inv = ax.transData
    pts = inv.transform(P); B = ax.get_window_extent()
    # nhãn: cạnh tâm cụm lớn nhất, chọn vị trí ít đè điểm và nhãn khác nhất
    for c in sorted(range(16), key=lambda c: -(y == c).sum()):
        q = pts[y == c]; d = np.linalg.norm(q[:, None] - q[None], axis=2); core = q[d[(d < 45).sum(1).argmax()] < 45]; ctr = core.mean(0)
        t = ax.text(0, 0, W[c], fontsize=12.5, fontweight='semibold', color=C[c % 8], ha='center', va='center', zorder=6, path_effects=[withStroke(linewidth=3.2, foreground='white')]); e = t.get_window_extent(); w, h = e.width / 2 + 3, e.height / 2 + 1; best = None
        for r in np.arange(16, 100, 5):
            for a in np.arange(0, 2 * np.pi, np.pi / 12):
                x, z = ctr + r * np.array([1.5 * np.cos(a), np.sin(a)])
                if x - w < B.x0 + 4 or x + w > B.x1 - 4 or z - h < B.y0 + 4 or z + h > B.y1 - 4: continue
                n = ((abs(pts[:, 0] - x) < w + 3) & (abs(pts[:, 1] - z) < h + 3)).sum(); o = sum(abs(x - u) < w + p and abs(z - v) < h + g for u, v, p, g in boxes)
                near = np.argmin(((pts - (x, z)) ** 2).sum(1)); cost = 6 * n + 200 * o + .12 * r + (4 if y[near] != c else 0)
                if best is None or cost < best[0]: best = (cost, x, z)
        t.set_position(inv.inverted().transform(best[1:])); boxes.append((best[1], best[2], w, h))
    ax.set_title(f'({tag}) {name}', loc='left', fontsize=15, fontweight='semibold', pad=10)
    f = lambda v: f'{v:.3f}'.replace('.', ',')
    ax.set_title(f"Silhouette = {f(F[k]['silhouette_word'])}   |   Láng giềng gần nhất cùng từ, khác người = {F[k]['nn1_other_signer']}/757", loc='right', fontsize=11.5, color='#4d5665', pad=10)
    ax.spines[['top', 'right']].set_visible(False)
fig.savefig(H / 'tsne.svg', metadata={'Date': None}); fig.savefig(H / 'tsne.png', dpi=110)
