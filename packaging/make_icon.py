#!/usr/bin/env python3
"""Generate a small app icon (rounded tank + flame) for the desktop build."""
import sys
from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "icon.ico")
PNG_OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else None
SIZE = 256
SCALE = 4
W = SIZE * SCALE

img = Image.new("RGBA", (W, W), (0, 0, 0, 0))
d = ImageDraw.Draw(img)

# rounded background
d.rounded_rectangle([8, 8, W - 8, W - 8], radius=48, fill="#101817", outline="#33413F", width=6)
# mint ring
cx, cy, r = W // 2, int(W * 0.56), int(W * 0.30)
d.ellipse([cx - r, cy - r, cx + r, cy + r], outline="#9BE3CC", width=10)
# tank dome
d.arc([cx - r, cy - r - 20, cx + r, cy + r - 20], 180, 360, fill="#9BE3CC", width=10)
# liquid level
d.rectangle([cx - r + 6, cy + 10, cx + r - 6, cy + r - 6], fill="#E3C47E")
# bubbles
for bx, by, br in ((cx - 40, cy + 52, 10), (cx + 26, cy + 66, 8), (cx - 4, cy + 30, 7)):
    d.ellipse([bx - br, by - br, bx + br, by + br], outline="#101817", width=4)
# flame above the dome
flame = [(cx, cy - r - 74), (cx + 30, cy - r - 24), (cx + 8, cy - r - 8),
         (cx - 10, cy - r - 26), (cx - 30, cy - r - 20)]
d.polygon(flame, fill="#E3C47E")
d.ellipse([cx - 12, cy - r - 48, cx + 12, cy - r - 20], fill="#FFD98E")

img = img.resize((SIZE, SIZE), Image.LANCZOS)
OUT.parent.mkdir(parents=True, exist_ok=True)
img.save(OUT, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
if PNG_OUT:
    PNG_OUT.parent.mkdir(parents=True, exist_ok=True)
    img.save(PNG_OUT)
print(f"icon written: {OUT}")
