"""Figure 1 (revised): Audit-Lens anchors, the four inputs of a verdict, and the client-side verdict."""
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "figures", "fig1_architecture.png")
INK, MUTED, LINE = "#1f2328", "#57606a", "#8c959f"
CHAIN, OFF, CTX = "#ddeaf7", "#f6f8fa", "#fbefd9"
plt.rcParams.update({"font.family": "DejaVu Sans"})
fig, ax = plt.subplots(figsize=(7.2, 5.0), dpi=300)
ax.set_xlim(-6, 100); ax.set_ylim(-1, 79); ax.axis("off")


def box(x, y, w, h, fc, title, lines, ec=LINE, dy=2.6):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.4,rounding_size=1.2", fc=fc, ec=ec, lw=0.9))
    ax.text(x + 1.0, y + h - 1.6, title, fontsize=7.0, fontweight="bold", color=INK, va="top")
    for i, s in enumerate(lines):
        ax.text(x + 1.0, y + h - 5.0 - i * dy, s, fontsize=5.9, color=MUTED, va="top")


def arrow(x1, y1, x2, y2, txt=None, dx=0.0, dy=0.0, ls="-"):
    ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>", mutation_scale=7, lw=0.8, color=INK, linestyle=ls))
    if txt:
        ax.text((x1 + x2) / 2 + dx, (y1 + y2) / 2 + dy, txt, fontsize=5.6, color=INK, ha="center", va="center")


# band labels and separators
ax.text(-4.0, 66.0, "On-chain\n(OGORI, PoA)", fontsize=6.0, color=INK, fontweight="bold", rotation=90, ha="center", va="center")
ax.text(-4.0, 37.5, "Off-chain inputs\n(content-addressed)", fontsize=6.0, color=INK, fontweight="bold", rotation=90, ha="center", va="center")
ax.text(-4.0, 9.0, "Client", fontsize=6.0, color=INK, fontweight="bold", rotation=90, ha="center", va="center")
ax.plot([-6, 99.5], [53.5, 53.5], color=LINE, lw=0.6, ls=(0, (3, 2)))
ax.plot([-6, 99.5], [22.5, 22.5], color=LINE, lw=0.6, ls=(0, (3, 2)))

# on-chain anchors
box(1.0, 57.5, 31, 19.5, CHAIN, "1  Evidence anchor",
    ["in production; one contract per lot", "per record: document URL + SHA-256",
     "production receipts:", "312,424-358,204 gas per transaction"])
box(34.5, 57.5, 31, 19.5, CHAIN, "2  Rule-set anchor",
    ["prototype: LensRegistry.publish", "(lensId, digest); log only",
     "superseded, never edited", "Hardhat: 24,518 gas per lens version"])
box(68.0, 57.5, 31, 19.5, CHAIN, "3  Context anchor",
    ["production: plot registration tx", "prototype: ContextRegistry.bind",
     "(evidence, plot, algorithm digests)", "Hardhat: ~25,400 gas per event"])

# off-chain inputs
W, Y, H = 22.6, 29.0, 19.0
xs = [1.0, 26.2, 51.4, 76.6]
box(xs[0], Y, W, H, OFF, r"Evidence document $\mathbf{D_e}$",
    ["capture coordinates,", "timestamps, image hashes", "plot in force (id + geometry)"])
box(xs[1], Y, W, H, OFF, "Rule-set document L",
    ["lensId, version", "greenMaxMeters,", "yellowMaxMeters"])
box(xs[2], Y, W, H, OFF, r"Plot version $\mathbf{P_k}$",
    ["boundary geometry", "identified by its digest,", "not by plot id;", r"embedded in $D_e$ in OGORI"])
box(xs[3], Y, W, H, OFF, "Algorithm version α",
    ["distance implementation,", "incl. Earth model and", "rounding; identified by", "release or code digest"])

c = [x + W / 2 for x in xs]
arrow(c[0], Y + H + 0.5, c[0], 57.0, "digest", dx=3.4, dy=0.4)
arrow(c[1] + 4, Y + H + 0.5, 46.0, 57.0, "digest", dx=3.6, dy=0.4)
arrow(c[2] + 3, Y + H + 0.5, 74.0, 57.0, "digest", dx=-3.6, dy=0.4)
arrow(c[3], Y + H + 0.5, 90.0, 57.0, "digest", dx=3.4, dy=0.4)

# verdict
box(14.0, 1.5, 72.0, 16.5, CTX, r"Verdict  $\mathbf{V(e) = class_L(\,d_\alpha(e, P_k)\,)}$",
    ["computed by the client from the four inputs, with no write transaction",
     "reported with the identifiers of its four inputs (Definition 1);",
     "context drift: an input read from mutable state can change the verdict"], dy=3.0)
for i, x in enumerate(c):
    tx = 22.0 + i * 18.7
    arrow(x, Y - 0.5, tx, 18.4)

fig.tight_layout(pad=0.2)
fig.savefig(OUT)
fig.savefig(os.path.splitext(OUT)[0] + ".pdf")
print(OUT)
