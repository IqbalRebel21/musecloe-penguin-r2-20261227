#!/usr/bin/env python3
"""Tucked In by the Night Shift.

One image: a huge, sleepy penguin works the night shift alone at a
tiny lighthouse.  Instead of merely switching the lamp on, he pulls
its warm beam across the water like a blanket and tucks two little
boats in for the night.

Pure standard library.  A small supersampling rasteriser draws the
scene at 2x and box-downsamples to a deterministic 1024x1024 PNG.
No network, no fonts, no third-party packages: the grader sandbox
only needs Python itself.
"""

import math
import os
import random
import struct
import zlib

SIZE = 1024          # final image edge, in pixels
SS = 2               # supersampling factor while drawing
W = SIZE * SS
H = SIZE * SS


def C(hexcode):
    """'#rrggbb' -> (r, g, b)."""
    h = hexcode.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def mix(a, b, t):
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


# ---------------------------------------------------------------- canvas

class Canvas:
    """RGB bytearray canvas; all coordinates are in final-image units."""

    def __init__(self):
        self.px = bytearray(W * H * 3)

    # -- low level -----------------------------------------------------
    def _span(self, y, x0, x1, color, alpha=1.0):
        """Fill one horizontal span on supersampled row y."""
        if y < 0 or y >= H:
            return
        x0 = max(0, int(x0))
        x1 = min(W - 1, int(x1))
        if x1 < x0:
            return
        base = (y * W + x0) * 3
        n = x1 - x0 + 1
        if alpha >= 0.999:
            self.px[base:base + n * 3] = bytes(color) * n
            return
        ia = 1.0 - alpha
        r, g, b = color
        px = self.px
        i = base
        for _ in range(n):
            px[i] = int(px[i] * ia + r * alpha)
            px[i + 1] = int(px[i + 1] * ia + g * alpha)
            px[i + 2] = int(px[i + 2] * ia + b * alpha)
            i += 3

    def _rows(self, y0, y1):
        return range(max(0, int(math.floor(y0 * SS))),
                     min(H, int(math.ceil(y1 * SS)) + 1))

    # -- shapes --------------------------------------------------------
    def vgrad(self, y0, y1, top, bottom, x0=0, x1=SIZE):
        """Vertical gradient rectangle."""
        rows = list(self._rows(y0, y1))
        if not rows:
            return
        for k, y in enumerate(rows):
            t = k / max(1, len(rows) - 1)
            self._span(y, x0 * SS, x1 * SS - 1, mix(top, bottom, t))

    def ellipse(self, cx, cy, rx, ry, color, alpha=1.0):
        for y in self._rows(cy - ry, cy + ry):
            fy = (y / SS - cy) / ry
            if abs(fy) >= 1.0:
                continue
            dx = rx * math.sqrt(1.0 - fy * fy)
            self._span(y, (cx - dx) * SS, (cx + dx) * SS, color, alpha)

    def circle(self, cx, cy, r, color, alpha=1.0):
        self.ellipse(cx, cy, r, r, color, alpha)

    def polygon(self, pts, color, alpha=1.0):
        """Scanline polygon fill; pts in final-image coordinates."""
        ys = [p[1] for p in pts]
        n = len(pts)
        for y in self._rows(min(ys), max(ys)):
            fy = y / SS
            xs = []
            for i in range(n):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % n]
                if (y1 <= fy < y2) or (y2 <= fy < y1):
                    xs.append(x1 + (fy - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self._span(y, xs[i] * SS, xs[i + 1] * SS, color, alpha)

    def rot_ellipse(self, cx, cy, rx, ry, deg, color, alpha=1.0, steps=72):
        a = math.radians(deg)
        ca, sa = math.cos(a), math.sin(a)
        pts = []
        for i in range(steps):
            t = 2 * math.pi * i / steps
            ex, ey = rx * math.cos(t), ry * math.sin(t)
            pts.append((cx + ex * ca - ey * sa, cy + ex * sa + ey * ca))
        self.polygon(pts, color, alpha)

    def rrect(self, x0, y0, x1, y1, r, color, alpha=1.0):
        self.polygon([(x0 + r, y0), (x1 - r, y0), (x1, y0 + r), (x1, y1 - r),
                      (x1 - r, y1), (x0 + r, y1), (x0, y1 - r), (x0, y0 + r)],
                     color, alpha)
        for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r),
                       (x0 + r, y1 - r), (x1 - r, y1 - r)):
            self.circle(cx, cy, r, color, alpha)

    def line(self, x0, y0, x1, y1, width, color, alpha=1.0):
        """Capsule stroke: polygon spine plus round caps."""
        dx, dy = x1 - x0, y1 - y0
        length = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / length * width / 2, dx / length * width / 2
        self.polygon([(x0 + nx, y0 + ny), (x1 + nx, y1 + ny),
                      (x1 - nx, y1 - ny), (x0 - nx, y0 - ny)], color, alpha)
        self.circle(x0, y0, width / 2, color, alpha)
        self.circle(x1, y1, width / 2, color, alpha)

    def polyline(self, pts, width, color, alpha=1.0):
        for i in range(len(pts) - 1):
            self.line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1],
                      width, color, alpha)

    def arc(self, cx, cy, rx, ry, a0, a1, width, color, alpha=1.0, steps=40):
        # dense enough that capsule joints never show as dotted beads
        steps = max(steps, int(max(rx, ry) * abs(a1 - a0) / 90.0))
        pts = []
        for i in range(steps + 1):
            t = math.radians(a0 + (a1 - a0) * i / steps)
            pts.append((cx + rx * math.cos(t), cy + ry * math.sin(t)))
        self.polyline(pts, width, color, alpha)

    def glow(self, cx, cy, r, color, strength=0.55):
        """Soft radial glow, strongest at the centre."""
        for y in self._rows(cy - r, cy + r):
            fy = (y / SS - cy) / r
            if abs(fy) >= 1.0:
                continue
            dx = r * math.sqrt(1.0 - fy * fy)
            x0 = int((cx - dx) * SS)
            x1 = int((cx + dx) * SS)
            for x in range(max(0, x0), min(W, x1 + 1)):
                fx = (x / SS - cx) / r
                d2 = fx * fx + fy * fy
                if d2 >= 1.0:
                    continue
                a = strength * (1.0 - d2) ** 2
                i = (y * W + x) * 3
                ia = 1.0 - a
                self.px[i] = int(self.px[i] * ia + color[0] * a)
                self.px[i + 1] = int(self.px[i + 1] * ia + color[1] * a)
                self.px[i + 2] = int(self.px[i + 2] * ia + color[2] * a)

    # -- output --------------------------------------------------------
    def downsample(self):
        out = bytearray(SIZE * SIZE * 3)
        px = self.px
        for y in range(SIZE):
            row0 = (2 * y) * W * 3
            row1 = (2 * y + 1) * W * 3
            dst = y * SIZE * 3
            for x in range(SIZE):
                i0 = row0 + 6 * x
                i1 = row1 + 6 * x
                j = dst + 3 * x
                out[j] = (px[i0] + px[i0 + 3] + px[i1] + px[i1 + 3]) >> 2
                out[j + 1] = (px[i0 + 1] + px[i0 + 4] + px[i1 + 1] + px[i1 + 4]) >> 2
                out[j + 2] = (px[i0 + 2] + px[i0 + 5] + px[i1 + 2] + px[i1 + 5]) >> 2
        return bytes(out)


def write_png(path, rgb):
    raw = bytearray()
    stride = SIZE * 3
    for y in range(SIZE):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        body = tag + data
        return (struct.pack(">I", len(data)) + body +
                struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)


# ---------------------------------------------------------------- palette

SKY_TOP = C("#0a1230")
SKY_LOW = C("#1d3468")
SEA_TOP = C("#173a63")
SEA_LOW = C("#081a33")
INK = C("#10182e")        # penguin back / outlines
BODY = C("#1c2a4a")
BODY_LIT = C("#33507e")
BELLY = C("#fdf3dd")
BELLY_SHADE = C("#f3dfba")
BEAK = C("#f59a3c")
FEET = C("#e8813a")
CAP_RED = C("#d64550")
CAP_DARK = C("#a92f3d")
SCARF = C("#e8b64c")
LAMP = C("#ffd873")
BEAM = C("#ffcf6e")
ROCK = C("#26314d")
ROCK_LIT = C("#3d4c70")
HULL = C("#8a4b32")
HULL_DARK = C("#65351f")
SAIL = C("#f6ead2")
WHITE = C("#ffffff")


# ---------------------------------------------------------------- scene

def draw_sky(cv):
    cv.vgrad(0, 700, SKY_TOP, SKY_LOW)
    rng = random.Random(20261227)
    for _ in range(150):
        x = rng.uniform(6, SIZE - 6)
        y = rng.uniform(8, 600) ** 1.12 / 2.2
        r = rng.choice((1.0, 1.3, 1.7, 2.1))
        a = rng.uniform(0.3, 0.9)
        cv.circle(x, y, r, WHITE, a)
        if r > 2.0 and rng.random() < 0.4:  # rare four-point sparkle
            cv.line(x - 6, y, x + 6, y, 1.4, WHITE, 0.45)
            cv.line(x, y - 6, x, y + 6, 1.4, WHITE, 0.45)
    # crescent moon, top right, clear of the hero: a true crescent
    # polygon (outer arc + inner arc), so no dark disc shows on the sky
    cv.glow(892, 118, 120, C("#cfe0ff"), 0.20)
    pts = []
    for i in range(41):
        t = math.radians(-115 + 230 * i / 40)
        pts.append((892 + 46 * math.cos(t), 118 + 46 * math.sin(t)))
    for i in range(40, -1, -1):
        t = math.radians(-115 + 230 * i / 40)
        pts.append((878 + 40 * math.cos(t), 112 + 42 * math.sin(t)))
    cv.polygon(pts, C("#f4ecd2"))
    # sleepy eyelid line on the moon
    cv.arc(908, 124, 13, 8, 15, 165, 4.5, C("#b8a97e"))


def draw_sea(cv):
    cv.vgrad(648, SIZE, SEA_TOP, SEA_LOW)
    # horizon sheen
    cv.polygon([(0, 648), (SIZE, 648), (SIZE, 660), (0, 660)],
               C("#7fa8d8"), 0.35)
    rng = random.Random(77)
    for row in range(9):
        y = 690 + row * 38
        amp = 3 + row * 0.8
        for seg in range(7):
            x0 = rng.uniform(-30, SIZE - 160)
            length = rng.uniform(70, 190)
            pts = [(x0 + length * i / 16,
                    y + amp * math.sin(i / 16 * math.pi * 2 + seg))
                   for i in range(17)]
            cv.polyline(pts, 3.2, C("#9fc2e8"), 0.16 + row * 0.02)


def draw_rock(cv):
    """The penguin's little island, lower left."""
    cv.polygon([(8, 1024), (52, 902), (96, 842), (196, 800), (330, 782),
                (452, 788), (532, 836), (560, 918), (548, 1024)], ROCK)
    cv.polygon([(96, 842), (196, 800), (330, 782), (452, 788), (502, 820),
                (350, 810), (196, 828), (122, 862)], ROCK_LIT)
    # facets so the island reads as rock, not a table
    cv.polygon([(52, 902), (150, 862), (210, 940), (140, 1024), (8, 1024)],
               mix(ROCK, C("#000000"), 0.25))
    cv.polygon([(350, 810), (502, 820), (548, 1024), (420, 1024), (386, 900)],
               mix(ROCK, ROCK_LIT, 0.45))
    cv.polyline([(150, 862), (210, 940), (196, 1024)], 5, ROCK_LIT, 0.6)
    cv.polyline([(386, 900), (420, 1024)], 5, ROCK_LIT, 0.5)
    # foam where the sea laps the island: thin broken arcs, not discs
    for fx, fy, fr in ((30, 936, 44), (560, 950, 40), (70, 992, 58)):
        cv.arc(fx, fy, fr, 9, 8, 172, 3, C("#cfe4f8"), 0.25)
    # cracks + facet shading so the rock face is not one empty slab
    cv.polyline([(250, 876), (286, 936), (272, 1000)], 4, C("#141d33"), 0.7)
    cv.polyline([(120, 930), (176, 972), (168, 1024)], 4, C("#141d33"), 0.6)
    cv.ellipse(470, 852, 74, 16, BEAM, 0.22)   # lamp light on the rock
    # warm rim where the lamp light grazes the rock
    cv.polyline([(452, 788), (532, 836), (552, 918)], 7, BEAM, 0.35)
    cv.ellipse(300, 838, 210, 26, C("#000000"), 0.22)   # contact shadow
    # the lighthouse gets its own little rock, joined to the island
    cv.polygon([(500, 872), (528, 838), (592, 836), (622, 868), (612, 902),
                (516, 904)], ROCK)
    cv.polygon([(528, 838), (592, 836), (610, 860), (540, 862)], ROCK_LIT)
    cv.arc(566, 902, 58, 9, 8, 172, 4, C("#cfe4f8"), 0.4)


def draw_lighthouse(cv):
    """Deliberately tiny next to the penguin: he is the real keeper."""
    x, base = 556, 848          # tower centre, foot of the tower
    # striped tapered tower
    stripes = [C("#e8e2d2"), CAP_RED, C("#e8e2d2"), CAP_RED, C("#e8e2d2")]
    top_y, bot_y = 640, base
    for i, col in enumerate(stripes):
        y0 = top_y + (bot_y - top_y) * i / len(stripes)
        y1 = top_y + (bot_y - top_y) * (i + 1) / len(stripes)
        w0 = 17 + 13 * i / len(stripes)
        w1 = 17 + 13 * (i + 1) / len(stripes)
        cv.polygon([(x - w0, y0), (x + w0, y0), (x + w1, y1), (x - w1, y1)], col)
    # door + one lit window
    cv.rrect(x - 9, base - 42, x + 9, base, 8, C("#3a2a22"))
    cv.circle(x, 742, 8, LAMP)
    cv.circle(x, 742, 8, INK, 0.0)
    cv.arc(x, 742, 8, 8, 0, 360, 2.5, INK, 0.55)
    # gallery, lamp room, roof (lamp high enough to clear the flipper)
    cv.rrect(x - 30, 624, x + 30, 640, 5, INK)
    cv.rrect(x - 21, 578, x + 21, 626, 6, C("#2a3550"))
    cv.rrect(x - 15, 584, x + 15, 620, 5, LAMP)
    cv.circle(x, 602, 11, WHITE)
    cv.polygon([(x - 30, 580), (x + 30, 580), (x, 538)], CAP_DARK)
    cv.circle(x, 534, 7, CAP_RED)
    cv.glow(x, 602, 150, BEAM, 0.5)
    return (x, 602)             # lamp centre, where the beam is born


def draw_boat(cv, cx, cy, scale, hull, cap=True):
    """A little boat asleep: folded sail, closed eye, nightcap on mast."""
    s = scale
    # reflection / wake
    cv.ellipse(cx, cy + 52 * s, 96 * s, 13 * s, C("#000000"), 0.25)
    cv.ellipse(cx, cy + 50 * s, 78 * s, 9 * s, BEAM, 0.20)
    # mast + sail gone slack and droopy with sleep, belly sagging
    cv.line(cx, cy - 108 * s, cx, cy + 6 * s, 7 * s, C("#5d3d26"))
    sail = [(cx + 4 * s, cy - 104 * s), (cx + 40 * s, cy - 74 * s),
            (cx + 66 * s, cy - 38 * s), (cx + 76 * s, cy - 6 * s),
            (cx + 34 * s, cy - 14 * s), (cx + 4 * s, cy - 10 * s)]
    cv.polygon(sail, SAIL)
    cv.polygon([(cx + 4 * s, cy - 104 * s), (cx + 40 * s, cy - 74 * s),
                (cx + 66 * s, cy - 38 * s), (cx + 76 * s, cy - 6 * s),
                (cx + 48 * s, cy - 10 * s), (cx + 22 * s, cy - 44 * s)],
               mix(SAIL, BEAM, 0.5))
    cv.polygon([(cx - 4 * s, cy - 92 * s), (cx - 34 * s, cy - 56 * s),
                (cx - 54 * s, cy - 6 * s), (cx - 24 * s, cy - 12 * s),
                (cx - 4 * s, cy - 10 * s)], mix(SAIL, C("#8fa8c8"), 0.35))
    # hull with a sleepy face
    cv.polygon([(cx - 92 * s, cy), (cx + 92 * s, cy),
                (cx + 62 * s, cy + 46 * s), (cx - 58 * s, cy + 46 * s)], hull)
    cv.polygon([(cx - 92 * s, cy), (cx + 92 * s, cy),
                (cx + 86 * s, cy + 14 * s), (cx - 86 * s, cy + 14 * s)],
               mix(hull, WHITE, 0.18))
    cv.arc(cx - 34 * s, cy + 20 * s, 13 * s, 8 * s, 10, 170, 4.5 * s, INK)
    cv.arc(cx + 34 * s, cy + 20 * s, 13 * s, 8 * s, 10, 170, 4.5 * s, INK)
    cv.circle(cx - 58 * s, cy + 28 * s, 8 * s, C("#e88a7a"), 0.75)
    cv.circle(cx + 58 * s, cy + 28 * s, 8 * s, C("#e88a7a"), 0.75)
    cv.arc(cx, cy + 26 * s, 10 * s, 7 * s, 20, 160, 4 * s, INK)  # tiny smile
    if cap:
        # nightcap flopped over the masthead, big enough to read small;
        # flop falls to the left, clear of the sail's bright triangle
        cv.polygon([(cx - 18 * s, cy - 100 * s), (cx + 20 * s, cy - 100 * s),
                    (cx - 6 * s, cy - 128 * s), (cx - 44 * s, cy - 140 * s),
                    (cx - 62 * s, cy - 118 * s), (cx - 30 * s, cy - 116 * s)],
                   CAP_RED)
        cv.circle(cx - 62 * s, cy - 116 * s, 12 * s, WHITE)
        cv.arc(cx + 1 * s, cy - 96 * s, 20 * s, 9 * s, 180, 360, 9 * s, WHITE)


def draw_zzz(cv, x, y, s, color, alpha=0.95):
    """One hand-drawn Z from three strokes (no font needed)."""
    cv.polyline([(x, y), (x + 26 * s, y), (x, y + 30 * s), (x + 26 * s, y + 30 * s)],
                7 * s, color, alpha)


def draw_beam_blanket(cv, lamp):
    """The gag: the beam is a blanket the penguin tucks over the boats.

    Layered translucent wedges from the tiny lamp, widening and
    drooping until the warm pool covers both sleeping boats.  A
    scalloped lower edge and a stitched hem sell 'blanket', not
    'searchlight'.
    """
    lx, ly = lamp
    warm = C("#ff9e2c")       # saturated amber: stays warm over blue sea
    # far soft wedge, far edge rounded so the blanket ends in frame
    cv.polygon([(lx, ly - 14), (880, 676), (986, 716), (1004, 800),
                (986, 912), (880, 944), (lx, ly + 20)], warm, 0.20)
    # main blanket body with a drooping lower edge
    edge = [(lx, ly + 16), (700, 742), (820, 806), (920, 852), (982, 884)]
    body = [(lx, ly - 12), (700, 652), (830, 682), (946, 712),
            (990, 782), (982, 884)] + list(reversed(edge[:-1]))
    cv.polygon(body, warm, 0.55)
    cv.polygon([(lx, ly - 8), (800, 688), (958, 726), (976, 792),
                (958, 856), (880, 828), (770, 772), (lx, ly + 12)],
               C("#ffc95e"), 0.5)
    # scalloped hem: overlapping warm discs along the drooping edge
    for i in range(15):
        t = i / 14
        # quadratic droop from lamp to the far corner
        x = (1 - t) ** 2 * lx + 2 * (1 - t) * t * 800 + t * t * 982
        y = (1 - t) ** 2 * (ly + 18) + 2 * (1 - t) * t * 800 + t * t * 884
        cv.circle(x, y, 26 - 8 * t, warm, 0.30)
    # stitched dashes just inside the hem
    for i in range(11):
        t = 0.14 + 0.078 * i
        x = (1 - t) ** 2 * lx + 2 * (1 - t) * t * 800 + t * t * 982
        y = (1 - t) ** 2 * (ly + 18) + 2 * (1 - t) * t * 800 + t * t * 884
        cv.line(x - 8, y - 15, x + 8, y - 11, 3, C("#fff3d0"), 0.5)
    # warm pool where the blanket lands on the water
    cv.ellipse(836, 918, 196, 34, warm, 0.30)
    cv.ellipse(836, 912, 140, 22, C("#ffd873"), 0.34)


def draw_penguin(cv):
    """The hero: huge, sleepy, on duty anyway.  Centre-left, dominant."""
    cx = 318
    # tail flipper behind the body, left
    cv.rot_ellipse(cx - 168, 560, 52, 168, 18, INK)
    cv.rot_ellipse(cx - 160, 552, 40, 150, 18, BODY)
    # body: big egg, cool rim light on the moon side, warm on lamp side
    cv.ellipse(cx, 548, 196, 292, INK)
    cv.ellipse(cx - 6, 542, 188, 284, BODY)
    cv.ellipse(cx - 52, 470, 120, 210, BODY_LIT, 0.55)
    cv.arc(cx, 548, 190, 286, -48, 38, 9, BEAM, 0.5)        # warm rim
    cv.arc(cx, 548, 190, 286, 150, 218, 7, C("#9fc2e8"), 0.4)  # moon rim
    # belly
    cv.ellipse(cx + 8, 612, 132, 208, BELLY_SHADE)
    cv.ellipse(cx + 2, 600, 126, 202, BELLY)
    cv.ellipse(cx + 46, 640, 74, 150, C("#ffe9bd"), 0.65)   # lamp warmth
    # face patch: one clean cream heart, no owl-glasses eye rings
    cv.ellipse(cx + 6, 342, 112, 100, BELLY)
    cv.ellipse(cx + 44, 356, 62, 78, C("#ffe9bd"), 0.55)     # lamp warmth
    # sleepy eyes: dark crescents under heavy drooping lids, glancing
    # sideways toward the boats he is tucking in
    for ex in (cx - 50, cx + 60):
        cv.ellipse(ex, 346, 25, 29, INK)                      # eye
        cv.circle(ex + 12, 354, 6, WHITE, 0.95)               # glint, boat-side
        cv.ellipse(ex, 322, 29, 24, BELLY)                    # lid coming down
        cv.arc(ex, 340, 27, 27, 185, 355, 7, INK)             # lid line
        cv.arc(ex, 388, 22, 11, 15, 165, 4, C("#cbb98f"), 0.85)  # tired crease
    # brows: one raised in weary determination, one drooping
    cv.arc(cx - 50, 300, 32, 15, 200, 340, 8, INK)
    cv.arc(cx + 60, 306, 32, 15, 195, 335, 8, INK)
    # beak below the eyes, slightly open in a yawn he is fighting
    cv.polygon([(cx - 36, 398), (cx + 48, 398), (cx + 6, 444)], BEAK)
    cv.polygon([(cx - 22, 420), (cx + 34, 420), (cx + 6, 452)],
               mix(BEAK, C("#b85a1e"), 0.55))
    cv.ellipse(cx + 6, 426, 15, 9, C("#7a3418"))              # yawn shadow
    # blush from the cold / lamp warmth
    cv.ellipse(cx - 100, 408, 24, 14, C("#e88a7a"), 0.55)
    cv.ellipse(cx + 112, 408, 24, 14, C("#e88a7a"), 0.55)
    # striped nightcap flopped far sideways, pompom dangling by his cheek;
    # smooth sampled outline so it reads as soft cloth, not a Santa block
    cap = [(cx - 112, 292), (cx - 104, 224), (cx - 62, 176), (cx + 6, 152),
           (cx + 78, 162), (cx + 140, 204), (cx + 182, 272), (cx + 196, 338),
           (cx + 152, 346), (cx + 118, 282), (cx + 62, 244), (cx - 8, 234),
           (cx - 72, 252), (cx - 104, 300)]
    cv.polygon(cap, CAP_RED)
    cv.polygon([(cx - 104, 224), (cx - 62, 176), (cx + 6, 152),
                (cx + 44, 158), (cx - 24, 200), (cx - 78, 240)],
               CAP_DARK, 0.75)
    # soft shading fold down the flop (stripes read as sticks, so none)
    cv.polyline([(cx + 92, 196), (cx + 128, 252), (cx + 148, 312)],
                16, CAP_DARK, 0.45)
    # curved brim band hugging the forehead, clear of the brows
    cv.arc(cx + 2, 332, 120, 60, 198, 342, 32, WHITE)
    cv.arc(cx + 2, 344, 120, 60, 205, 335, 6, C("#e6d9bd"))
    cv.circle(cx + 192, 352, 26, WHITE)                       # pompom
    cv.circle(cx + 184, 344, 9, C("#e6d9bd"))
    cv.circle(cx + 202, 362, 8, C("#e6d9bd"))
    # scarf: a thick knitted wrap under the beak (never a plate over
    # it), ends tucked at the sides, one tail trailing toward the boats
    cv.polygon([(cx - 124, 458), (cx - 70, 494), (cx + 30, 508),
                (cx + 116, 490), (cx + 128, 454), (cx + 84, 468),
                (cx - 6, 476), (cx - 88, 464)], mix(SCARF, C("#9a6a1e"), 0.35))
    cv.polygon([(cx - 124, 452), (cx - 70, 486), (cx + 30, 498),
                (cx + 116, 480), (cx + 124, 450), (cx + 80, 462),
                (cx - 8, 468), (cx - 90, 456)], SCARF)
    cv.circle(cx - 120, 466, 17, SCARF)                       # rounded ends
    cv.circle(cx + 120, 464, 17, SCARF)
    for sx in (-84, -36, 14, 64):                             # knit ribs
        cv.line(cx + sx, 458, cx + sx + 8, 490, 6,
                mix(SCARF, C("#9a6a1e"), 0.45), 0.7)
    cv.polygon([(cx + 92, 478), (cx + 186, 518), (cx + 172, 592),
                (cx + 92, 552)], SCARF)
    cv.polyline([(cx + 100, 516), (cx + 178, 550)], 10, CAP_RED, 0.85)
    for i in range(4):                                        # fringe
        x = cx + 104 + i * 19
        cv.line(x, 578 - i * 7, x - 4, 610 - i * 7, 6, SCARF)
    # feet planted on the rock, toes toward the viewer
    for fx in (cx - 88, cx + 92):
        cv.ellipse(fx, 844, 62, 22, FEET)
        cv.ellipse(fx, 838, 54, 16, mix(FEET, WHITE, 0.18))
        for t in (-1, 0, 1):
            cv.line(fx + t * 30, 840, fx + t * 36, 858, 5,
                    mix(FEET, C("#9a4d16"), 0.6))
    return cx


def draw_reaching_flipper(cv, cx):
    """Right flipper stretched far out, gripping the blanket's hem.

    A slim tapered arm, routed below the lamp room so the tiny
    lighthouse stays fully visible, ending in a flipper tip that
    pinches the scalloped hem above the nearer boat: he is quite
    literally pulling the light over them like a blanket.
    """
    # bent arm: thick upper arm out of the body, forearm reaching
    # down to the hem, so it reads as a flipper, never a sword
    shoulder = (cx + 142, 580)
    elbow = (562, 706)
    tip = (668, 762)
    # segments narrow toward the tip, with a real bend at the elbow
    for (a, b, w) in ((shoulder, (516, 648), 78), ((516, 648), elbow, 62),
                      (elbow, (622, 740), 50), ((622, 740), tip, 40)):
        cv.line(a[0], a[1], b[0], b[1], w + 10, INK)
        cv.line(a[0], a[1], b[0], b[1], w, BODY)
    # warm rim along the arm's upper edge, from the lamp
    cv.polyline([(shoulder[0] + 4, shoulder[1] - 34), (516, 616),
                 (elbow[0] - 2, elbow[1] - 28), (tip[0] - 8, tip[1] - 17)],
                7, BEAM, 0.65)
    # flipper tip pinching the glowing hem, curled over its edge
    cv.rot_ellipse(tip[0] + 18, tip[1] + 4, 42, 22, 34, BODY)
    cv.arc(tip[0] + 22, tip[1] + 2, 34, 18, -40, 120, 6, BEAM, 0.7)
    cv.glow(tip[0] + 24, tip[1] + 6, 66, BEAM, 0.5)


def draw_mug(cv):
    """Cocoa going cold on the rock: he has no free flipper for it."""
    x, y = 98, 826
    cv.ellipse(x, y + 46, 44, 9, C("#000000"), 0.25)
    cv.rrect(x - 30, y - 26, x + 30, y + 42, 10, CAP_RED)
    cv.rrect(x - 30, y - 26, x + 30, y - 8, 9, mix(CAP_RED, WHITE, 0.2))
    cv.ellipse(x, y - 26, 30, 9, C("#5d3a22"))                # cocoa surface
    cv.ellipse(x - 8, y - 28, 12, 4, C("#8a5a34"))
    cv.arc(x + 40, y + 8, 17, 22, -80, 80, 9, CAP_DARK)       # handle
    for dx in (-13, 11):                                      # steam curls
        pts = [(x + dx + 9 * math.sin(i / 5 * math.pi), y - 44 - i * 13)
               for i in range(6)]
        cv.polyline(pts, 5, WHITE, 0.55)


def render():
    cv = Canvas()
    draw_sky(cv)
    draw_sea(cv)
    draw_rock(cv)
    lamp = draw_lighthouse(cv)
    draw_beam_blanket(cv, lamp)
    # lamp core redrawn over the beam's root so its source is unmistakable
    cv.glow(lamp[0], lamp[1], 86, BEAM, 0.55)
    cv.rrect(lamp[0] - 15, lamp[1] - 18, lamp[0] + 15, lamp[1] + 18, 5, LAMP)
    cv.circle(lamp[0], lamp[1], 10, WHITE)
    # boats sleep inside the warm blanket, big one nearer
    draw_boat(cv, 760, 852, 0.82, HULL)
    draw_boat(cv, 922, 890, 1.0, HULL_DARK)
    draw_zzz(cv, 800, 688, 0.9, C("#ffe9b0"))
    draw_zzz(cv, 852, 636, 0.65, C("#ffe9b0"), 0.85)
    draw_zzz(cv, 958, 714, 0.8, C("#ffe9b0"))
    cx = draw_penguin(cv)
    draw_reaching_flipper(cv, cx)
    draw_mug(cv)
    # gentle vignette to keep the eye on the warm centre
    for r, a in ((760, 0.10), (900, 0.12)):
        for y in range(0, H, 2):
            fy = (y / SS - 512) / r
            if abs(fy) >= 1:
                cv._span(y, 0, W - 1, C("#050a1c"), a)
                continue
            dx = r * math.sqrt(1 - fy * fy)
            cv._span(y, 0, (512 - dx) * SS, C("#050a1c"), a)
            cv._span(y, (512 + dx) * SS, W - 1, C("#050a1c"), a)
    return cv.downsample()


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    os.makedirs(out_dir, exist_ok=True)
    write_png(os.path.join(out_dir, "entry.png"), render())


if __name__ == "__main__":
    main()
