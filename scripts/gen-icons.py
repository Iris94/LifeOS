#!/usr/bin/env python3
"""Regenerate the PWA icons in frontend/public/icons/ from their SVG sources.

ImageMagick's built-in SVG renderer mangles <text>, so the wordmark is
annotated into icon-512.png letter by letter instead of living in the SVG.
Requires the `magick` binary and a DejaVu Sans Bold font file.
Run from the repo root: python3 scripts/gen-icons.py
"""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ICONS = ROOT / "frontend" / "public" / "icons"
FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]
WORDMARK = "LIFE OS"
TRACKING = 12  # px between glyphs at 512 canvas size
BASELINE = 428
POINTSIZE = 46
FILL = "#d8d5cc"


def run(*args: str) -> str:
    return subprocess.run(args, check=True, capture_output=True, text=True).stdout


def find_font() -> str:
    for candidate in FONT_CANDIDATES:
        if Path(candidate).exists():
            return candidate
    out = run("fc-match", "-f", "%{file}", "DejaVu Sans:bold").strip()
    if out and Path(out).exists():
        return out
    sys.exit("No DejaVu Sans Bold font found; install fonts-dejavu or edit FONT_CANDIDATES.")


def render(svg: Path, out: Path) -> None:
    run("magick", "-background", "none", str(svg), "-depth", "8", f"PNG32:{out}")


def text_width(font: str, text: str) -> int:
    out = run("magick", "-font", font, "-pointsize", str(POINTSIZE),
              f"label:{text}", "-format", "%w", "info:")
    return int(out.strip())


def annotate_wordmark(png: Path, font: str) -> None:
    widths = {ch: text_width(font, ch) for ch in set(WORDMARK) if ch != " "}
    widths[" "] = text_width(font, "LL") - 2 * widths["L"]
    total = sum(widths[ch] for ch in WORDMARK) + TRACKING * (len(WORDMARK) - 1)
    x = (512 - total) / 2
    for ch in WORDMARK:
        if ch != " ":
            run("magick", str(png), "-font", font, "-pointsize", str(POINTSIZE),
                "-fill", FILL, "-annotate", f"+{x:.0f}+{BASELINE}", ch,
                "-depth", "8", f"PNG32:{png}")
        x += widths[ch] + TRACKING


def corner_pixel(png: Path) -> str:
    return run("magick", str(png), "-format", "%[pixel:p{0,0}]", "info:").strip()


def main() -> None:
    font = find_font()
    any_png = ICONS / "icon-512.png"
    render(ICONS / "icon-any.svg", any_png)
    annotate_wordmark(any_png, font)
    run("magick", str(any_png), "-resize", "192x192", "-depth", "8",
        f"PNG32:{ICONS / 'icon-192.png'}")
    render(ICONS / "icon-maskable.svg", ICONS / "icon-maskable-512.png")

    assert corner_pixel(any_png).endswith(",0)"), f"icon-512 corner not transparent: {corner_pixel(any_png)}"
    maskable = corner_pixel(ICONS / "icon-maskable-512.png")
    assert "12,13,15" in maskable, f"icon-maskable-512 corner not #0c0d0f: {maskable}"
    print("icons regenerated:", ", ".join(p.name for p in sorted(ICONS.glob("*.png"))))


if __name__ == "__main__":
    main()
