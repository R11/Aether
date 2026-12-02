#!/usr/bin/env python3
"""Makes aether_mark.c: the Aether mark (assets/logo/aether_big_master.png) as single-colour 1bpp layers, drawn
brightest last by screen.c as VDP1 glyph sprites. mkmark.py [--preview out.png]"""

import argparse
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
SRC = HERE.parent.parent / "assets" / "logo" / "aether_big_master.png"
W = 72                                      # a multiple of 8 (VDP1 sprite width)
LEVELS = (56, 120, 190)                     # luminance thresholds, dim glow to bright core
COLOURS = (0x3C5A7A, 0x8EA7BF, 0xF2FAFF)    # the mark's gradient ends (aether_mark.svg) and a glow


def layers():
    src = Image.open(SRC).convert("RGBA")
    src = src.crop(src.getbbox())
    h = round(W * src.height / src.width)
    im = src.resize((W, h), Image.LANCZOS)
    bg = Image.new("RGBA", im.size, (0, 0, 0, 255))
    bg.alpha_composite(im)
    lum = bg.convert("L")
    px = lum.load()
    return h, [[[1 if px[x, y] >= t else 0 for x in range(W)] for y in range(h)] for t in LEVELS]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--preview")
    a = ap.parse_args()
    h, ls = layers()
    head = ["/* aether_mark.h - made by mkmark.py; do not edit. The mark as 1bpp layers (MSB first), dim to bright. */",
            "#ifndef AETHER_MARK_INCLUDED", "#define AETHER_MARK_INCLUDED", "", "#include <stdint.h>", "",
            "#define AETHER_MARK_W %d" % W, "#define AETHER_MARK_H %d" % h, "#define AETHER_MARK_LAYERS %d" % len(ls),
            "", "extern const uint32_t aether_mark_rgb[AETHER_MARK_LAYERS];   /* 0xRRGGBB */",
            "extern const uint8_t aether_mark_bits[AETHER_MARK_LAYERS][AETHER_MARK_H * AETHER_MARK_W / 8];", "",
            "#endif"]
    (HERE / "aether_mark.h").write_text("\n".join(head) + "\n", newline="\n")
    out = ["/* aether_mark.c - made by mkmark.py from assets/logo/aether_big_master.png; do not edit. */",
           "", '#include "aether_mark.h"', "",
           "const uint32_t aether_mark_rgb[AETHER_MARK_LAYERS] = { " + ", ".join("0x%06X" % c for c in COLOURS) + " };",
           "", "const uint8_t aether_mark_bits[AETHER_MARK_LAYERS][AETHER_MARK_H * AETHER_MARK_W / 8] = {"]
    for m in ls:
        rows = []
        for r in m:
            bits = [sum(r[x + b] << (7 - b) for b in range(8)) for x in range(0, W, 8)]
            rows.append(", ".join("0x%02X" % v for v in bits))
        out.append("    {\n" + "\n".join("        " + r + "," for r in rows) + "\n    },")
    out.append("};")
    (HERE / "aether_mark.c").write_text("\n".join(out) + "\n", newline="\n")
    print("aether_mark.c: %dx%d, %d layers, %d B" % (W, h, len(ls), len(ls) * h * W // 8))
    if a.preview:
        p = Image.new("RGB", (W, h), (0x04, 0x08, 0x1A))
        for m, c in zip(ls, COLOURS):
            for y in range(h):
                for x in range(W):
                    if m[y][x]:
                        p.putpixel((x, y), (c >> 16, (c >> 8) & 255, c & 255))
        p.resize((W * 4, h * 4), Image.NEAREST).save(a.preview)


if __name__ == "__main__":
    main()
