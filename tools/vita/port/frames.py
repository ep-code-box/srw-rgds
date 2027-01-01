#!/usr/bin/env python3
"""What lies above and below the picture instead of black: a real PS Vita's own front there, in each game's colour (its logo's).
  tools/vita/port/frames.py <photo> <folder>      writes <game ID>.rgb: 640 x 59 above, then 640 x 59 below, 3 bytes a dot
The photo: PlayStation-Vita-1101-FL.png by Evan-Amos, public domain, commons.wikimedia.org. Needs Pillow.
The first Vita's front is one glossy sheet; the red and the blue ones have fine metal flakes under it. The machine photographed is
black: its shape, silver edge, seam, letters and light are the photo's, the colour, the flakes and the light mirrored in the sheet are added."""
import math, os, random, sys
from PIL import Image, ImageFilter
W, H, B, P, K = 640, 480, 59, 362, 4   # 960x544 in 640x480 leaves 59 lines on each side; worked out four times as large
CORNERS = (271.3, 64.5), (822.7, 187.2), (722.8, 502.8), (167.3, 372.4)   # of the screen in the photo, in thousandths of its width
COLOURS = {"PCSG00264": (52, 42, 178), "PCSG00495": (0, 122, 78), "PCSG00494": (186, 22, 34), "other": (30, 31, 34)}

NAME = 0.6   # the size of the letters

def solve(a, b):
    n = len(b); m = [r[:] + [v] for r, v in zip(a, b)]
    for i in range(n):
        k = max(range(i, n), key=lambda r: abs(m[r][i])); m[i], m[k] = m[k], m[i]
        m[i] = [v / m[i][i] for v in m[i]]
        for r in range(n):
            if r != i: m[r] = [v - m[r][i] * u for v, u in zip(m[r], m[i])]
    return [r[n] for r in m]

def front(photo):
    """The photo laid flat, its screen where the game's picture goes, on black."""
    im = Image.open(photo).convert("RGBA"); z = im.width / 1000; a, b = [], []
    for (x, y), (u, v) in zip(((0, B * K), (W * K, B * K), (W * K, (B + P) * K), (0, (B + P) * K)), CORNERS):
        u *= z; v *= z; a += [[x, y, 1, 0, 0, 0, -u * x, -u * y], [0, 0, 0, x, y, 1, -v * x, -v * y]]; b += [u, v]
    flat = im.transform((W * K, H * K), Image.PERSPECTIVE, solve(a, b), Image.BICUBIC)
    black = Image.new("RGBA", flat.size, (0, 0, 0, 255)); black.alpha_composite(flat)
    return black.convert("L")

def mirrored(x, y):
    """A bright window, seen slantwise in the sheet: the same one above and below the screen. 0 to 1."""
    u = x + 0.62 * y; r = 0
    for at, wide, soft, much in ((250, 120, 5, 1), (392, 26, 4, 0.7)):
        r += much / (1 + math.exp(-(u - at) / soft)) / (1 + math.exp((u - at - wide) / soft))
    return r * (0.55 + 0.45 * math.cos(y / H * 2.2))

def smooth(row, r):
    """Each value becomes the mean of those up to r away, three times over."""
    for _ in range(3):
        sums = [0]
        for v in row: sums.append(sums[-1] + v)
        row = [(sums[min(len(row), x + r + 1)] - sums[max(0, x - r)]) / (min(len(row), x + r + 1) - max(0, x - r)) for x in range(len(row))]
    return row

def survey(light):
    """The photo's parts: where the seam runs, the slow light on the sheet without the camera's grain, the letters."""
    calm = light.filter(ImageFilter.GaussianBlur(K / 2)); px = calm.load()
    seam = smooth([min(range(25 * K, 33 * K), key=lambda y: px[x, y]) for x in range(W * K)], 20 * K)
    rows = {}                                                    # the sheet's light changes slowly: from top to bottom, and from side to side
    for y in [*range(33, B - 3), *range(B + P + 4, H)]:
        line = [px[x * K, y * K] for x in range(0, W, 8)]; rows[y] = smooth([min(v, sorted(line)[len(line) // 2] + 4) for v in line], 12)
    # The letters at their true size (18% of the screen's width) make the game's own look small: smaller here, and not so white.
    box = [v * K for v in (250, 438, 390, 474)]; name = light.crop(box); small = name.resize((round(name.width * NAME), round(name.height * NAME)), Image.LANCZOS)
    light = light.copy(); light.paste(44, box); light.paste(small, ((box[0] + box[2] - small.width) // 2, (box[1] + box[3] - small.height) // 2))
    return light.filter(ImageFilter.GaussianBlur(K / 5)).load(), seam, rows

def paint(parts, colour):
    px, seam, rows = parts; flakes = random.Random(7); halves = []
    for first, last in ((0, B), (B + P, H)):
        out = bytearray()
        for y in range(first * K, last * K):
            r = min(max(y // K, 33), B - 4) if first == 0 else max(y // K, B + P + 4)
            near = rows[r]; after = rows.get(r + 1, near); f = y / K - y // K if r == y // K else 0
            for x in range(W * K):
                v, d = px[x, y], y - seam[x]
                if d <= 0: q = [min(255, v * 1.3)] * 3                                            # the silver edge and the seam
                else:
                    g = min(x / K / 8, len(near) - 1.001); i = int(g); g -= i
                    slow = (near[i] * (1 - g) + near[i + 1] * g) * (1 - f) + (after[i] * (1 - g) + after[i + 1] * g) * f
                    lit = min(1.3, max(0, (slow - 40) / (9 if first else 17))); white = 0.72 * min(1, max(0, (v - 80) / 100)) if first else 0
                    metal = (0.62 + 0.38 * lit) * (1 + 0.055 * flakes.gauss(0, 1))               # the flakes are finer than the panel's dots: a shimmer
                    gloss = 0.16 * mirrored(x / K, y / K) + 0.05 * lit + 0.30 * math.exp(-(d / K - 1) ** 2 / 0.7)   # the last: the sheet's rounded edge
                    q = [c * metal for c in colour]; q = [c + (255 - c) * gloss for c in q]; q = [c + (236 - c) * white for c in q]
                out += bytes([max(0, min(255, round(c))) for c in q])
        halves.append(Image.frombytes("RGB", (W * K, B * K), bytes(out)).resize((W, B), Image.LANCZOS).tobytes())
    return b"".join(halves)

if __name__ == "__main__":
    if len(sys.argv) != 3: sys.exit(__doc__)
    os.makedirs(sys.argv[2], exist_ok=True); parts = survey(front(sys.argv[1]))
    for n, c in COLOURS.items():
        with open(f"{sys.argv[2]}/{n}.rgb", "wb") as f: f.write(paint(parts, c))
