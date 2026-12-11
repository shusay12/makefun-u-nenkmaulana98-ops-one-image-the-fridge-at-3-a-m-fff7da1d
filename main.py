#!/usr/bin/env python3
"""One Image: The Fridge at 3 A.M. — make.fun bounty entry.

Pure standard-library program (no third-party deps, no network, no
randomness): draws one 1024x1024 PNG of the inside of a fridge at 3 a.m.
and writes it to /output/entry.png (falls back to ./output/entry.png
when /output is not writable, e.g. a local run).

The joke, readable in two seconds at thumbnail size: the leftovers are
holding a secret meeting on the middle shelf. A red tub stands on a
cheese wedge presenting a pie chart on a flip chart while five leftover
containers sit around the plate-table listening. Supporting gags, kept
small so they never compete with the meeting: a milk carton stands guard
with a torch on the bottom shelf, and a cake with a slice missing peeks
out guiltily. A wall clock shows 3:00. No words anywhere in the image —
the judge's brief says the joke must land without words carrying it.

Deterministic: fixed geometry, fixed colours, fixed zlib level, no
timestamps or metadata in the PNG, so two runs are byte-identical.
"""

import math
import os
import struct
import zlib

W = 1024
H = 1024
OUT_PRIMARY = "/output/entry.png"
OUT_FALLBACK = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "output", "entry.png")


# ---------------------------------------------------------------- canvas
class Canvas:
    def __init__(self, w, h):
        self.w = w
        self.h = h
        self.px = bytearray(w * h * 3)

    def _blend(self, x, y, r, g, b, a):
        if x < 0 or y < 0 or x >= self.w or y >= self.h:
            return
        i = (y * self.w + x) * 3
        if a >= 255:
            self.px[i] = r
            self.px[i + 1] = g
            self.px[i + 2] = b
        elif a > 0:
            self.px[i] = (r * a + self.px[i] * (255 - a)) // 255
            self.px[i + 1] = (g * a + self.px[i + 1] * (255 - a)) // 255
            self.px[i + 2] = (b * a + self.px[i + 2] * (255 - a)) // 255

    def rect(self, x0, y0, x1, y1, col, a=255):
        r, g, b = col
        x0 = max(0, x0)
        y0 = max(0, y0)
        x1 = min(self.w, x1)
        y1 = min(self.h, y1)
        for y in range(y0, y1):
            base = (y * self.w + x0) * 3
            if a >= 255:
                for x in range(x0, x1):
                    i = base + (x - x0) * 3
                    self.px[i] = r
                    self.px[i + 1] = g
                    self.px[i + 2] = b
            else:
                for x in range(x0, x1):
                    self._blend(x, y, r, g, b, a)

    def hline(self, x0, x1, y, col, a=255):
        for x in range(x0, x1 + 1):
            self._blend(x, y, col[0], col[1], col[2], a)

    def vline(self, x, y0, y1, col, a=255):
        for y in range(y0, y1 + 1):
            self._blend(x, y, col[0], col[1], col[2], a)

    def line(self, x0, y0, x1, y1, col, thick=1, a=255):
        dx = x1 - x0
        dy = y1 - y0
        steps = max(abs(dx), abs(dy), 1)
        rad = thick // 2
        for s in range(steps + 1):
            x = round(x0 + dx * s / steps)
            y = round(y0 + dy * s / steps)
            for oy in range(-rad, rad + 1):
                for ox in range(-rad, rad + 1):
                    if ox * ox + oy * oy <= rad * rad + 1:
                        self._blend(x + ox, y + oy, col[0], col[1], col[2], a)

    def ellipse(self, cx, cy, rx, ry, col, a=255):
        for y in range(cy - ry, cy + ry + 1):
            dy = (y - cy) / ry
            if abs(dy) > 1:
                continue
            dx = int(rx * math.sqrt(max(0.0, 1.0 - dy * dy)))
            for x in range(cx - dx, cx + dx + 1):
                self._blend(x, y, col[0], col[1], col[2], a)

    def circle(self, cx, cy, r, col, a=255):
        self.ellipse(cx, cy, r, r, col, a)

    def ring(self, cx, cy, r_out, r_in, col, a=255):
        for y in range(cy - r_out, cy + r_out + 1):
            for x in range(cx - r_out, cx + r_out + 1):
                d2 = (x - cx) ** 2 + (y - cy) ** 2
                if r_in * r_in <= d2 <= r_out * r_out:
                    self._blend(x, y, col[0], col[1], col[2], a)

    def polygon(self, pts, col, a=255):
        ys = [p[1] for p in pts]
        for y in range(max(0, min(ys)), min(self.h, max(ys)) + 1):
            xs = []
            n = len(pts)
            for i in range(n):
                x0, y0 = pts[i]
                x1, y1 = pts[(i + 1) % n]
                if (y0 <= y < y1) or (y1 <= y < y0):
                    xs.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
            xs.sort()
            for k in range(0, len(xs) - 1, 2):
                for x in range(int(math.ceil(xs[k])), int(xs[k + 1]) + 1):
                    self._blend(x, y, col[0], col[1], col[2], a)

    def wedge(self, cx, cy, r, a0, a1, col, a=255):
        """Filled pie-slice wedge, angles in radians, 0 = east, + = down."""
        pts = [(cx, cy)]
        steps = max(2, int(abs(a1 - a0) * r / 4))
        for s in range(steps + 1):
            t = a0 + (a1 - a0) * s / steps
            pts.append((int(cx + r * math.cos(t)), int(cy + r * math.sin(t))))
        self.polygon(pts, col, a)

    def rrect(self, x0, y0, x1, y1, rad, col, a=255):
        self.rect(x0 + rad, y0, x1 - rad, y1, col, a)
        self.rect(x0, y0 + rad, x1, y1 - rad, col, a)
        for cx, cy in ((x0 + rad, y0 + rad), (x1 - rad, y0 + rad),
                       (x0 + rad, y1 - rad), (x1 - rad, y1 - rad)):
            self.ellipse(cx, cy, rad, rad, col, a)

    def vgrad(self, x0, y0, x1, y1, top, bottom):
        for y in range(y0, y1):
            t = (y - y0) / max(1, y1 - y0 - 1)
            col = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
            self.rect(x0, y, x1, y + 1, col)


# ---------------------------------------------------------------- helpers
def face(c, ex, ey, look_dx, look_dy, scale=1.0, mouth="small"):
    """Two eyes looking in direction (look_dx, look_dy), plus a mouth."""
    r = int(8 * scale)
    for cx in (ex - int(14 * scale), ex + int(14 * scale)):
        c.circle(cx, ey, r, (255, 255, 255))
        c.circle(cx + int(look_dx * 4 * scale),
                 ey + int(look_dy * 4 * scale),
                 max(2, int(4 * scale)), (20, 20, 26))
    if mouth == "small":
        c.line(ex - int(6 * scale), ey + int(16 * scale),
               ex + int(6 * scale), ey + int(16 * scale), (25, 20, 20), 2)
    elif mouth == "open":  # speaking
        c.ellipse(ex, ey + int(17 * scale), int(7 * scale), int(10 * scale),
                  (40, 16, 16))
    elif mouth == "o":  # surprised
        c.circle(ex, ey + int(16 * scale), int(6 * scale), (40, 16, 16))


def tub(c, x0, y0, x1, y1, body, lid, lid_h=16, rad=10):
    c.rrect(x0, y0, x1, y1, rad, body)
    c.rrect(x0 - 5, y0 - lid_h, x1 + 5, y0 + 2, rad, lid)


def shelf(c, y):
    c.rect(36, y, 988, y + 14, (52, 70, 92))
    c.rect(36, y, 988, y + 3, (122, 145, 170))
    c.rect(36, y + 11, 988, y + 14, (28, 40, 56))


# ---------------------------------------------------------------- scene
def draw():
    c = Canvas(W, H)
    # Fridge shell: near-black frame, deep-navy interior.
    c.rect(0, 0, W, H, (5, 8, 15))
    c.vgrad(36, 36, 988, 988, (16, 35, 58), (10, 22, 38))
    # Back-wall seams.
    c.vline(340, 36, 988, (8, 18, 32), 90)
    c.vline(684, 36, 988, (8, 18, 32), 90)
    # Bulb glow + light cone (drawn early so food sits in the light).
    for r, a in ((150, 16), (110, 24), (70, 40), (40, 70)):
        c.ellipse(512, 74, r, int(r * 0.62), (255, 214, 130), a)
    c.polygon([(488, 86), (536, 86), (720, 640), (304, 640)],
              (255, 220, 140), 14)
    c.polygon([(496, 86), (528, 86), (640, 620), (384, 620)],
              (255, 226, 150), 12)
    # Bulb fixture + bulb.
    c.rect(470, 36, 554, 56, (38, 48, 62))
    c.ellipse(512, 70, 26, 18, (255, 246, 200))
    c.ellipse(512, 70, 16, 11, (255, 252, 225))
    # Wall clock showing 3:00.
    c.circle(892, 118, 44, (32, 38, 48))
    c.circle(892, 118, 38, (245, 234, 210))
    for k in range(12):
        t = k * math.pi / 6
        x0 = int(892 + 32 * math.cos(t))
        y0 = int(118 + 32 * math.sin(t))
        x1 = int(892 + 36 * math.cos(t))
        y1 = int(118 + 36 * math.sin(t))
        c.line(x0, y0, x1, y1, (60, 55, 45), 3 if k % 3 == 0 else 2)
    c.line(892, 118, 892, 92, (40, 36, 30), 4)    # minute hand -> 12
    c.line(892, 118, 916, 118, (40, 36, 30), 4)   # hour hand -> 3
    c.circle(892, 118, 4, (40, 36, 30))

    # ---- top shelf: the quiet, sleeping food (darker, out of the way)
    shelf(c, 330)
    tub(c, 150, 216, 232, 330, (122, 92, 60), (88, 64, 40), rad=8)
    c.line(168, 268, 190, 268, (30, 24, 18), 3)   # closed eyes
    c.line(198, 268, 220, 268, (30, 24, 18), 3)
    c.rrect(272, 186, 322, 330, 8, (46, 93, 67))  # bottle
    c.rect(288, 168, 306, 190, (36, 74, 52))
    c.line(282, 250, 300, 250, (20, 40, 28), 3)
    c.line(304, 250, 318, 250, (20, 40, 28), 3)
    tub(c, 360, 236, 442, 330, (176, 148, 96), (140, 112, 66), rad=8)
    c.rect(360, 276, 442, 292, (178, 62, 52))
    tub(c, 800, 252, 882, 330, (128, 70, 88), (96, 50, 64), rad=8)
    c.line(818, 292, 838, 292, (40, 22, 28), 3)
    c.line(850, 292, 870, 292, (40, 22, 28), 3)

    # ---- middle shelf: THE LEFTOVERS' MEETING (the focal joke)
    shelf(c, 615)
    # Flip chart with a pie chart (the presenter's slide).
    c.line(812, 500, 796, 566, (120, 100, 70), 5)
    c.line(884, 500, 900, 566, (120, 100, 70), 5)
    c.rrect(800, 398, 896, 506, 6, (242, 237, 224))
    c.rrect(800, 398, 896, 506, 6, (120, 110, 95))  # thin border via overlay
    c.rrect(804, 402, 892, 502, 4, (242, 237, 224))
    cx, cy, r = 848, 452, 34
    c.wedge(cx, cy, r, -math.pi / 2, -math.pi / 2 + 2.5, (217, 79, 61))
    c.wedge(cx, cy, r, -math.pi / 2 + 2.5, -math.pi / 2 + 4.6, (232, 185, 60))
    c.wedge(cx, cy, r, -math.pi / 2 + 4.6, -math.pi / 2 + 2 * math.pi,
            (93, 168, 95))
    c.ring(cx, cy, r, r - 2, (70, 60, 48))
    for i, col in enumerate(((217, 79, 61), (232, 185, 60), (93, 168, 95))):
        c.rect(814 + i * 26, 486, 826 + i * 26, 496, col)
    # Cheese-wedge podium.
    c.polygon([(468, 540), (560, 540), (544, 500), (484, 500)],
              (242, 193, 78))
    c.circle(500, 520, 6, (214, 164, 52))
    c.circle(530, 528, 5, (214, 164, 52))
    c.circle(516, 512, 4, (214, 164, 52))
    # Presenter: red tub, speaking, pointer aimed at the chart.
    tub(c, 482, 400, 548, 500, (201, 79, 66), (168, 58, 48), rad=10)
    face(c, 515, 440, 1, 0, 1.0, mouth="open")
    c.line(546, 452, 806, 428, (138, 109, 59), 4)   # pointer stick
    c.circle(546, 452, 6, (201, 79, 66))
    # The plate-table.
    c.ellipse(512, 588, 252, 34, (159, 176, 192))
    c.ellipse(512, 584, 252, 32, (223, 230, 238))
    c.ellipse(512, 584, 200, 24, (206, 215, 224))
    # Papers + mug on the table.
    c.rrect(560, 570, 596, 582, 2, (250, 250, 244))
    c.rrect(420, 574, 452, 584, 2, (250, 250, 244))
    c.rrect(606, 556, 632, 580, 3, (90, 130, 170))
    c.ring(636, 568, 9, 6, (90, 130, 170))
    c.line(614, 552, 610, 540, (230, 230, 225), 2)
    c.line(622, 552, 626, 540, (230, 230, 225), 2)
    # Attendees, all facing the presenter.
    tub(c, 300, 520, 382, 615, (93, 168, 95), (66, 128, 70), rad=10)
    face(c, 341, 556, 1, -1, 1.0)
    tub(c, 392, 544, 472, 615, (232, 185, 60), (196, 152, 40), rad=10)
    face(c, 432, 576, 1, -1, 1.0)
    tub(c, 478, 560, 560, 615, (84, 130, 200), (60, 98, 164), rad=10)
    face(c, 519, 588, 0, -1, 1.0, mouth="o")
    c.rrect(598, 530, 680, 615, 16, (226, 130, 60))  # orange jar
    c.rrect(592, 514, 686, 532, 10, (188, 100, 42))
    face(c, 639, 566, -1, -1, 1.0)
    tub(c, 690, 544, 768, 615, (146, 110, 190), (112, 82, 152), rad=10)
    face(c, 729, 576, -1, -1, 1.0)

    # ---- bottom shelf: milk on guard + the guilty cake
    shelf(c, 880)
    # Milk carton standing guard, torch in hand.
    c.polygon([(122, 700), (208, 700), (196, 676), (134, 676)],
              (210, 224, 238))
    c.rrect(122, 700, 208, 880, 6, (238, 242, 245))
    c.rect(122, 776, 208, 800, (64, 110, 180))
    c.circle(148, 788, 5, (255, 255, 255))
    c.circle(182, 788, 5, (255, 255, 255))
    face(c, 165, 748, 0, 0, 1.0, mouth="small")
    c.rrect(204, 806, 226, 830, 4, (52, 58, 66))   # torch
    c.polygon([(226, 808), (226, 828), (310, 842), (310, 794)],
              (255, 220, 130), 70)
    c.polygon([(226, 812), (226, 824), (290, 834), (290, 802)],
              (255, 236, 160), 90)
    # Pickle jar, quiet in the middle.
    c.rrect(430, 724, 600, 880, 14, (168, 191, 143))
    for px in (462, 505, 548):
        c.rrect(px, 740, px + 30, 876, 12, (93, 138, 60))
        c.circle(px + 15, 770, 4, (120, 165, 80))
        c.circle(px + 15, 820, 4, (120, 165, 80))
    c.rrect(424, 706, 606, 726, 8, (122, 106, 85))
    # Cake with a slice missing, peeking guiltily.
    c.ellipse(800, 862, 92, 16, (159, 176, 192))
    c.ellipse(800, 858, 92, 15, (223, 230, 238))
    c.rrect(742, 792, 858, 858, 12, (242, 167, 184))
    c.rrect(742, 792, 858, 816, 12, (247, 201, 212))
    c.polygon([(858, 800), (858, 858), (812, 858)], (10, 22, 38))  # bite
    c.polygon([(812, 858), (858, 858), (858, 800)], (10, 22, 38))
    c.polygon([(876, 852), (916, 852), (916, 838), (888, 830)],
              (242, 167, 184))  # the stolen slice, set aside
    c.polygon([(876, 852), (916, 852), (916, 838), (888, 830)],
              (247, 201, 212))
    face(c, 782, 830, 1, 0, 0.9, mouth="small")
    # Cold mist along the floor.
    for cx, cy, rx in ((300, 930, 130), (620, 945, 170), (880, 925, 110)):
        c.ellipse(cx, cy, rx, 22, (200, 220, 235), 10)
    return c


def write_png(path, canvas):
    w, h = canvas.w, canvas.h
    raw = bytearray()
    for y in range(h):
        raw.append(0)
        raw += canvas.px[y * w * 3:(y + 1) * w * 3]

    def chunk(tag, data):
        out = struct.pack(">I", len(data)) + tag + data
        return out + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", ihdr)
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    canvas = draw()
    try:
        size = write_png(OUT_PRIMARY, canvas)
        print(f"wrote {OUT_PRIMARY} ({size} bytes)")
    except OSError:
        size = write_png(OUT_FALLBACK, canvas)
        print(f"/output not writable; wrote {OUT_FALLBACK} ({size} bytes)")


if __name__ == "__main__":
    main()
