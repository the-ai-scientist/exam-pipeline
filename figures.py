"""Charts of the comparison of decomposers (decomposer-report), written as SVG text so that no plotting library is
needed. They show how well models outline and decompose the exams, not how well they answer them.

Each chart is one self-contained .svg file that a browser, GitHub or VS Code's Markdown preview displays, with a
light and a dark version chosen by the viewer's colour scheme. The colours come from a validated reference palette
for charts: one blue scale, light to dark, for shares, and a single colour with a name beside each point where
points are identified by name. The charts contain model names, exam names and numbers only.
"""

from html import escape
from pathlib import Path

# Five classes of a share (0-20%, ..., 80-100%) in sequential blue from the reference palette: darker for a
# larger share on the light background, lighter on the dark one. Five steps, because the palette's validator
# requires visibly different neighbours and a lightest class that stands out from the background (steps 250 to
# 700 on light, 600 to 100 on dark), and only five steps fit both rules.
RAMP_LIGHT = ("#86b6ef", "#5598e7", "#2a78d6", "#1c5cab", "#0d366b")
RAMP_DARK = ("#184f95", "#256abf", "#3987e5", "#86b6ef", "#cde2fb")
LEVELS = len(RAMP_LIGHT)


def _luminance(colour: str) -> float:
    """Relative luminance of a #rrggbb colour, as in the WCAG contrast formula."""
    channels = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _ink(fill: str, dark: str, light: str) -> str:
    """The text colour, of the two given, with the higher contrast on the fill."""
    def contrast(a: str, b: str) -> float:
        high, low = sorted((_luminance(a), _luminance(b)), reverse=True)
        return (high + 0.05) / (low + 0.05)
    return dark if contrast(fill, dark) >= contrast(fill, light) else light


def _style() -> str:
    light = "".join(f".c{i}{{fill:{colour}}}" for i, colour in enumerate(RAMP_LIGHT))
    dark = "".join(f".c{i}{{fill:{colour}}}" for i, colour in enumerate(RAMP_DARK))
    light_ink = "".join(f".l{i}{{fill:{_ink(c, '#0b0b0b', '#fcfcfb')}}}" for i, c in enumerate(RAMP_LIGHT))
    dark_ink = "".join(f".l{i}{{fill:{_ink(c, '#0b0b0b', '#f0efec')}}}" for i, c in enumerate(RAMP_DARK))
    return ("<style>text{font-family:system-ui,-apple-system,'Segoe UI',sans-serif;font-size:12px}"
            ".bg{fill:#fcfcfb}.ink{fill:#0b0b0b}.ink2{fill:#52514e}.muted{fill:#898781}.none{fill:#f0efec}"
            ".grid{stroke:#e1e0d9;stroke-width:1}.axis{stroke:#c3c2b7;stroke-width:1}"
            ".dot{fill:#2a78d6;stroke:#fcfcfb;stroke-width:2}.title{font-size:15px;font-weight:600}"
            # A label drawn over a line keeps a gap around its letters, in the background colour.
            ".halo{paint-order:stroke;stroke:#fcfcfb;stroke-width:4px;stroke-linejoin:round}"
            + light + light_ink
            + "@media (prefers-color-scheme: dark){.bg{fill:#1a1a19}.ink{fill:#f0efec}.ink2{fill:#c3c2b7}"
              ".none{fill:#383835}.grid{stroke:#2c2c2a}.axis{stroke:#383835}.dot{fill:#3987e5;stroke:#1a1a19}"
              ".halo{stroke:#1a1a19}"
            + dark + dark_ink + "}</style>")


def _width(text: str, size: float = 12) -> float:
    """A rough width of the text in pixels, enough to lay out labels without measuring them."""
    return len(text) * size * 0.6


def _svg(width: float, height: float, body: list[str], title: str) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width:.0f}" height="{height:.0f}" '
            f'viewBox="0 0 {width:.0f} {height:.0f}" role="img" aria-label="{escape(title)}">{_style()}'
            f'<rect class="bg" width="100%" height="100%" rx="8"/>{"".join(body)}</svg>\n')


def heatmap(title: str, subtitle: str, rows: list[str], columns: list[str],
            cells: dict[tuple[str, str], tuple[float | None, str]]) -> str:
    """A grid of shares (0 to 1): one row per model, one column per exam, the last column set apart as the total.
    cells maps (row, column) to (share or None, the label written in the cell)."""
    cell_w = max(78.0, max(_width(column, 11) for column in columns) + 12)
    cell_h, gap, apart = 30, 2, 10
    left = 16 + max(_width(row) for row in rows) + 12
    top = 76
    x = [left + i * (cell_w + gap) + (apart if i == len(columns) - 1 else 0) for i in range(len(columns))]
    width = x[-1] + cell_w + 16
    height = top + len(rows) * (cell_h + gap) + 56
    body = [f'<text class="ink title" x="16" y="26">{escape(title)}</text>',
            f'<text class="ink2" x="16" y="46">{escape(subtitle)}</text>']
    for i, column in enumerate(columns):
        body.append(f'<text class="ink2" x="{x[i] + cell_w / 2:.0f}" y="{top - 8}" text-anchor="middle" '
                    f'style="font-size:11px">{escape(column)}</text>')
    for r, row in enumerate(rows):
        y = top + r * (cell_h + gap)
        body.append(f'<text class="ink" x="{left - 12:.0f}" y="{y + cell_h / 2 + 4:.0f}" text-anchor="end">'
                    f'{escape(row)}</text>')
        for i, column in enumerate(columns):
            share, label = cells.get((row, column), (None, "–"))
            level = None if share is None else min(LEVELS - 1, int(share * LEVELS))
            fill, ink = ("none", "ink2") if level is None else (f"c{level}", f"l{level}")
            body.append(f'<g><title>{escape(row)}, {escape(column)}: {escape(label)}</title>'
                        f'<rect class="{fill}" x="{x[i]:.0f}" y="{y}" width="{cell_w:.0f}" height="{cell_h}" rx="4"/>'
                        f'<text class="{ink}" x="{x[i] + cell_w / 2:.0f}" y="{y + cell_h / 2 + 4:.0f}" '
                        f'text-anchor="middle">{escape(label)}</text></g>')
    legend_y = top + len(rows) * (cell_h + gap) + 22
    body.append(f'<text class="muted" x="{left:.0f}" y="{legend_y + 12}">0%</text>')
    for i in range(LEVELS):
        body.append(f'<rect class="c{i}" x="{left + 26 + i * 34:.0f}" y="{legend_y}" width="32" height="16" rx="3"/>')
    body.append(f'<text class="muted" x="{left + 30 + LEVELS * 34:.0f}" y="{legend_y + 12}">100%, in steps of '
                f'{100 // LEVELS}%</text>')
    return _svg(width, height, body, title)


def scatter(title: str, subtitle: str, points: list[tuple[str, float, float]], x_title: str, y_title: str) -> str:
    """Points (name, x, y share from 0 to 1), each named beside it, on one x axis that starts at 0."""
    left, right, top, bottom, plot_w, plot_h = 64, 24, 70, 54, 460, 260
    label_room = max(_width(name) for name, _, _ in points) + 16
    width, height = left + plot_w + label_room + right, top + plot_h + bottom
    x_max = max(x for _, x, _ in points) * 1.1 or 1
    step = next(s for s in (0.1, 0.2, 0.25, 0.5, 1, 2, 5, 10, 20, 50, 100, 200, 500, 1000) if x_max / s <= 6)
    x_max = step * -(-x_max // step)

    def px(x: float) -> float:
        return left + x / x_max * plot_w

    def py(y: float) -> float:
        return top + plot_h - y * plot_h

    body = [f'<text class="ink title" x="16" y="26">{escape(title)}</text>',
            f'<text class="ink2" x="16" y="46">{escape(subtitle)}</text>']
    for k in range(0, 5):
        y = py(k / 4)
        body.append(f'<line class="grid" x1="{left}" x2="{left + plot_w}" y1="{y:.0f}" y2="{y:.0f}"/>'
                    f'<text class="muted" x="{left - 8}" y="{y + 4:.0f}" text-anchor="end">{k * 25}%</text>')
    ticks = int(round(x_max / step))
    for k in range(ticks + 1):
        x = px(k * step)
        body.append(f'<text class="muted" x="{x:.0f}" y="{top + plot_h + 18}" text-anchor="middle">{k * step:g}</text>')
    body.append(f'<line class="axis" x1="{left}" x2="{left + plot_w}" y1="{py(0):.0f}" y2="{py(0):.0f}"/>'
                f'<text class="ink2" x="{left + plot_w / 2:.0f}" y="{height - 12}" text-anchor="middle">'
                f'{escape(x_title)}</text>'
                f'<text class="ink2" x="16" y="{top + plot_h / 2:.0f}" text-anchor="middle" '
                f'transform="rotate(-90 16 {top + plot_h / 2:.0f})">{escape(y_title)}</text>')
    # Names beside the points, moved down where two would overlap.
    placed: list[tuple[float, float, float]] = []
    for name, x, y in sorted(points, key=lambda p: -p[2]):
        lx, ly = px(x) + 10, py(y) + 4
        while any(abs(ly - oy) < 14 and lx < ox + ow and ox < lx + _width(name) for ox, oy, ow in placed):
            ly += 14
        placed.append((lx, ly, _width(name)))
        body.append(f'<g><title>{escape(name)}: {x:g}, {y:.0%}</title>'
                    f'<circle class="dot" cx="{px(x):.1f}" cy="{py(y):.1f}" r="5"/>'
                    f'<text class="ink halo" x="{lx:.0f}" y="{ly:.0f}">{escape(name)}</text></g>')
    return _svg(width, height, body, title)


def _short(model: str) -> str:
    """The model's name without its provider, such as Kimi-K2.7-Code for moonshotai_Kimi-K2.7-Code."""
    return model.split("_", 1)[-1]


def write_bench_figures(folder: Path, decomposes: list[dict], outlines: list[dict]) -> list[Path]:
    """Write decompose.svg, decompose_cost.svg and outline.svg into folder from the rows of decomposer-report, and
    return their
    paths. Models are ordered by their share over all exams, best first."""
    written = []
    if decomposes:
        exams = sorted({row["exam"] for row in decomposes})
        totals: dict[str, list[float]] = {}
        cells: dict[tuple[str, str], tuple[float | None, str]] = {}
        for row in decomposes:
            name = f"{_short(row['model'])} ({row['mode']})"
            total = totals.setdefault(name, [0, 0, 0])
            total[0] += row["usable"]
            total[1] += row["exercises"]
            total[2] += row["tokens"]
            cells[name, row["exam"]] = (row["usable"] / row["exercises"] if row["exercises"] else None,
                                        f"{row['usable']}/{row['exercises']}")
        names = sorted(totals, key=lambda n: -(totals[n][0] / totals[n][1] if totals[n][1] else 0))
        for name in names:
            usable, exercises, _ = totals[name]
            cells[name, "all exams"] = (usable / exercises if exercises else None, f"{usable:g}/{exercises:g}")
        path = folder / "decompose.svg"
        path.write_text(heatmap("Decompose: usable exercises", "drafted, not cut off, points as in the outline, "
                                "no format problems", names, exams + ["all exams"], cells), encoding="utf-8")
        written.append(path)
        points = [(name, totals[name][2] / totals[name][1] / 1000, totals[name][0] / totals[name][1])
                  for name in names if totals[name][1]]
        path = folder / "decompose_cost.svg"
        path.write_text(scatter("Decompose: usable exercises against tokens", "all exams; tokens include retries",
                                points, "thousand tokens written per exercise", "usable exercises"),
                        encoding="utf-8")
        written.append(path)
    if outlines:
        exams = sorted({row["exam"] for row in outlines})
        shares: dict[str, list[float]] = {}
        cells = {}
        for row in outlines:
            name = _short(row["model"])
            share = row["usable"] if row["usable"] != "" else 0.0
            shares.setdefault(name, []).append(share)
            cells[name, row["exam"]] = ((share, f"{share:.0%}") if row["written"] == "yes" else (None, "none"))
        names = sorted(shares, key=lambda n: -sum(shares[n]) / len(shares[n]))
        for name in names:
            mean = sum(shares[name]) / len(shares[name])
            cells[name, "mean"] = (mean, f"{mean:.0%}")
        path = folder / "outline.svg"
        path.write_text(heatmap("Outline: usable lines", "share of the reference's exercises found with covering "
                                "pages and the same points", names, exams + ["mean"], cells), encoding="utf-8")
        written.append(path)
    return written
