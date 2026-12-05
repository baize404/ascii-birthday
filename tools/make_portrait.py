#!/usr/bin/env python3
"""
Turn a photo of the birthday person into the ASCII portrait data used by
index.html (portrait.js). The photo itself never goes into the repo: only
the characters and their colours do.

    pip install numpy pillow opencv-python
    pip install rembg onnxruntime          # optional, removes the background

    python tools/make_portrait.py photo.jpg
    python tools/make_portrait.py photo.jpg --crop 70,20,630,600 --preview check.png
    python tools/make_portrait.py photo.jpg --mask mask.png   # your own mask

How it works
    1. The person is cut out of the background (rembg's u2net_human_seg
       model, or a mask you supply), so only they turn into characters.
    2. The picture is cropped to head and shoulders and shrunk to a grid of
       character cells. A cell is about 1.7 times taller than it is wide, so
       the grid has fewer rows than columns for a square picture.
    3. Brightness, stretched over the person and sharpened a little so the
       eyes and mouth stand out, picks a character from a ramp: sparse
       characters for dark cells, dense ones for bright cells. The strongest
       outlines (hair, jaw, eyes) become line characters - / | \\ that follow
       the direction of the edge.
    4. Colours are kept from the photo but lifted, because the page has a
       black background and a navy jacket would otherwise vanish.
    5. Several grid sizes are written so phones and big screens both get a
       portrait that fits.
"""
import argparse
import base64
import json
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

RAMP = " .,:;-=+*oxO#%&@"     # index 0 (space) only outside the person
CELL_ASPECT = 1.7             # cell height / cell width, must match index.html
DEFAULT_COLS = (48, 64, 84, 108)


def load_mask(photo: Image.Image, mask_path: str | None) -> np.ndarray:
    if mask_path:
        m = Image.open(mask_path).convert("L").resize(photo.size)
        return np.asarray(m, dtype=np.float32) / 255.0
    try:
        from rembg import new_session, remove
    except ImportError:
        print("rembg not installed: using the whole picture (pass --mask to cut out the person)",
              file=sys.stderr)
        return np.ones((photo.height, photo.width), np.float32)
    session = new_session("u2net_human_seg")
    m = remove(photo, session=session, only_mask=True)
    return np.asarray(m, dtype=np.float32) / 255.0


def lift_colours(rgb: np.ndarray) -> np.ndarray:
    """rgb float 0..1 (H, W, 3) -> brighter, slightly more saturated colours."""
    hsv = cv2.cvtColor(rgb.astype(np.float32), cv2.COLOR_RGB2HSV)  # H 0..360, S/V 0..1
    hsv[..., 1] = np.clip(hsv[..., 1] * 1.2, 0, 1)
    hsv[..., 2] = 0.34 + 0.66 * np.power(hsv[..., 2], 0.75)
    return np.clip(cv2.cvtColor(hsv, cv2.COLOR_HSV2RGB), 0, 1)


def edge_field(gray: np.ndarray):
    """Gradient of the full-resolution picture, as doubled-angle vectors so
    opposite directions inside one cell add up instead of cancelling."""
    g = cv2.GaussianBlur(gray, (0, 0), 1.2)
    gx = cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=3)
    mag = np.hypot(gx, gy)
    ang = np.arctan2(gy, gx)
    return mag, mag * np.cos(2 * ang), mag * np.sin(2 * ang)


def build_grid(rgb, gray, mask, edges, cols: int, edge_share: float):
    h, w = mask.shape
    rows = max(8, round(cols * (h / w) / CELL_ASPECT))
    small = lambda a: cv2.resize(a, (cols, rows), interpolation=cv2.INTER_AREA)
    m = small(mask)
    g = small(gray)
    c = small(rgb)

    inside = m > 0.45
    lo, hi = np.percentile(g[inside], [3, 97]) if inside.any() else (0.0, 1.0)
    base = np.clip((g - lo) / max(hi - lo, 1e-6), 0, 1)
    # local detail (eyes, nose, mouth, folds) on top of the overall tone
    blur = cv2.GaussianBlur(base, (0, 0), sigmaX=max(1.0, cols / 42))
    t = np.clip(base + 1.5 * (base - blur), 0, 1)
    idx = 1 + np.round(t * (len(RAMP) - 2)).astype(int)        # 1..len-1, never a space
    idx[~inside] = 0
    edge_cell = (m > 0.2) & ~inside                              # soft outline
    idx[edge_cell] = 1
    chars = np.array(list(RAMP))[idx]

    # strongest, most coherent edges become line characters: - / | \
    mag, c2, s2 = (small(e) for e in edges)
    coherence = np.hypot(c2, s2) / np.maximum(mag, 1e-6)
    deg = (np.degrees(0.5 * np.arctan2(s2, c2) + np.pi / 2) + 180) % 180
    line = np.select([(deg < 22.5) | (deg >= 157.5), deg < 67.5, deg < 112.5], ["-", "\\", "|"], "/")
    if inside.any() and edge_share > 0:
        thr = np.percentile(mag[inside], 100 * (1 - edge_share))
        strong = inside & (mag > thr) & (coherence > 0.55)
        chars[strong] = line[strong]

    col = lift_colours(c)
    # brightness follows the same tone as the characters, so shading reads twice
    hsv = cv2.cvtColor(col.astype(np.float32), cv2.COLOR_RGB2HSV)
    hsv[..., 2] = np.clip(hsv[..., 2] * (0.5 + 0.7 * t), 0, 1)
    col = (np.clip(cv2.cvtColor(hsv, cv2.COLOR_HSV2RGB), 0, 1) * 255).round().astype(np.uint8)
    col[idx == 0] = 0
    return rows, ["".join(r) for r in chars], col


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("photo")
    ap.add_argument("--mask", help="greyscale mask, white = person")
    ap.add_argument("--crop", default="110,20,590,460", help="x0,y0,x1,y1 in photo pixels")
    ap.add_argument("--edges", type=float, default=0.2, help="share of cells drawn as - / | \\ lines")
    ap.add_argument("--cols", default=",".join(map(str, DEFAULT_COLS)))
    ap.add_argument("--out", default=str(Path(__file__).resolve().parent.parent / "portrait.js"))
    ap.add_argument("--preview", help="also save a PNG rendering of every size")
    a = ap.parse_args()

    photo = Image.open(a.photo).convert("RGB")
    mask = load_mask(photo, a.mask)
    x0, y0, x1, y1 = map(int, a.crop.split(","))
    rgb = np.asarray(photo, dtype=np.float32)[y0:y1, x0:x1] / 255.0
    mask = mask[y0:y1, x0:x1]

    gray = cv2.cvtColor((rgb * 255).astype(np.uint8), cv2.COLOR_RGB2GRAY).astype(np.float32) / 255.0
    edges = edge_field(gray)

    sizes, renders = [], []
    for cols in map(int, a.cols.split(",")):
        rows, chars, col = build_grid(rgb, gray, mask, edges, cols, a.edges)
        sizes.append({
            "cols": cols,
            "rows": rows,
            "chars": chars,
            "rgb": base64.b64encode(col.tobytes()).decode("ascii"),
        })
        renders.append((cols, rows, chars, col))
        print(f"{cols} x {rows}")

    js = ("// Generated by tools/make_portrait.py - ASCII characters and colours only, no photo.\n"
          f"window.PORTRAIT = {json.dumps({'cellAspect': CELL_ASPECT, 'sizes': sizes}, ensure_ascii=False)};\n")
    Path(a.out).write_text(js, encoding="utf-8")
    print(f"wrote {a.out} ({len(js) / 1024:.0f} KB)")

    if a.preview:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", 11)
        cw, ch = 7, round(7 * CELL_ASPECT)
        tiles = []
        for cols, rows, chars, col in renders:
            im = Image.new("RGB", (cols * cw, rows * ch), (6, 8, 14))
            d = ImageDraw.Draw(im)
            for y, line in enumerate(chars):
                for x, chr_ in enumerate(line):
                    if chr_ != " ":
                        d.text((x * cw, y * ch), chr_, fill=tuple(int(v) for v in col[y, x]), font=font)
            tiles.append(im)
        W = sum(t.width for t in tiles) + 10 * (len(tiles) - 1)
        H = max(t.height for t in tiles)
        sheet = Image.new("RGB", (W, H), (30, 30, 30))
        x = 0
        for t in tiles:
            sheet.paste(t, (x, 0))
            x += t.width + 10
        sheet.save(a.preview)
        print(f"preview {a.preview}")


if __name__ == "__main__":
    main()
