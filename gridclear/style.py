"""One figure style for the report (IEEE two-column: 3.5 in single column, 7.16 in full width)."""
from __future__ import annotations

COL = 3.5          # IEEE single-column width (in)
FULL = 7.16        # IEEE double-column width (in)

IEEE = {
    "font.family": "serif",
    "font.serif": ["Times New Roman", "Times", "DejaVu Serif"],
    "font.size": 8, "axes.titlesize": 8, "axes.labelsize": 8, "legend.fontsize": 7,
    "xtick.labelsize": 7, "ytick.labelsize": 7,
    "axes.linewidth": 0.6, "lines.linewidth": 1.1, "lines.markersize": 3.5,
    "savefig.dpi": 300, "savefig.bbox": "tight", "savefig.pad_inches": 0.02,
    "mathtext.fontset": "stix", "pdf.fonttype": 42, "ps.fonttype": 42,
}
