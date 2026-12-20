#!/usr/bin/env python3
"""Five More Minutes, Santa.

A deterministic, wordless picture drawn with only the Python standard
library: Santa's reindeer fast asleep in the snow on Christmas Eve,
harness half on, while the loaded sleigh waits behind it.

The scene is rasterised at 2x supersampling with a tiny scanline
rasteriser (ellipses, polygons, thick strokes) and box-downsampled to
1024x1024 for clean anti-aliased edges, then written as a PNG with
zlib + struct. No randomness beyond a fixed seed, no external assets.
"""

import math
import os
import random
import struct
import zlib

W = H = 1024
SS = 2                      # supersampling factor
SW, SH = W * SS, H * SS

# ---------------------------------------------------------------- canvas
buf = bytearray(SW * SH * 3)


def C(hexstr):
    h = hexstr.lstrip('#')
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def _span(y, x0, x1, col, alpha=1.0):
    if y < 0 or y >= SH:
        return
    x0 = max(0, x0)
    x1 = min(SW - 1, x1)
    if x1 < x0:
        return
    i = (y * SW + x0) * 3
    n = x1 - x0 + 1
    if alpha >= 1.0:
        buf[i:i + n * 3] = bytes(col) * n
    else:
        r, g, b = col
        ia = 1.0 - alpha
        for k in range(i, i + n * 3, 3):
            buf[k] = int(r * alpha + buf[k] * ia)
            buf[k + 1] = int(g * alpha + buf[k + 1] * ia)
            buf[k + 2] = int(b * alpha + buf[k + 2] * ia)


def rect(x, y, w, h, col, alpha=1.0):
    x0, x1 = int(x * SS), int((x + w) * SS) - 1
    for yy in range(int(y * SS), int((y + h) * SS)):
        _span(yy, x0, x1, col, alpha)


def ellipse(cx, cy, rx, ry, col, alpha=1.0):
    cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
    y0, y1 = int(cy - ry), int(cy + ry)
    for y in range(y0, y1 + 1):
        t = (y + 0.5 - cy) / ry
        if abs(t) >= 1.0:
            continue
        dx = rx * math.sqrt(1.0 - t * t)
        _span(y, int(cx - dx), int(cx + dx), col, alpha)


def circle(cx, cy, r, col, alpha=1.0):
    ellipse(cx, cy, r, r, col, alpha)


def polygon(pts, col, alpha=1.0):
    p = [(x * SS, y * SS) for x, y in pts]
    ys = [q[1] for q in p]
    y0, y1 = int(min(ys)), int(max(ys))
    n = len(p)
    for y in range(y0, y1 + 1):
        yc = y + 0.5
        xs = []
        for i in range(n):
            x1, y1e = p[i]
            x2, y2e = p[(i + 1) % n]
            if (y1e <= yc < y2e) or (y2e <= yc < y1e):
                xs.append(x1 + (yc - y1e) * (x2 - x1) / (y2e - y1e))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            _span(y, int(xs[i]), int(xs[i + 1]), col, alpha)


def rot_ellipse_pts(cx, cy, rx, ry, deg, n=48):
    a = math.radians(deg)
    ca, sa = math.cos(a), math.sin(a)
    return [(cx + rx * math.cos(t) * ca - ry * math.sin(t) * sa,
             cy + rx * math.cos(t) * sa + ry * math.sin(t) * ca)
            for t in (2 * math.pi * i / n for i in range(n))]


def rot_ellipse(cx, cy, rx, ry, deg, col, alpha=1.0):
    polygon(rot_ellipse_pts(cx, cy, rx, ry, deg), col, alpha)


def stamp(cx, cy, r, col, alpha=1.0):
    ellipse(cx, cy, r, r, col, alpha)


def line(p1, p2, w, col, alpha=1.0):
    x1, y1 = p1
    x2, y2 = p2
    dist = math.hypot(x2 - x1, y2 - y1)
    steps = max(1, int(dist / max(1.0, w * 0.28)))
    for i in range(steps + 1):
        t = i / steps
        stamp(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, w / 2, col, alpha)


def polyline(pts, w, col, alpha=1.0, closed=False):
    seq = list(pts) + ([pts[0]] if closed else [])
    for a, b in zip(seq, seq[1:]):
        line(a, b, w, col, alpha)


def bez(p0, p1, p2, p3, n=36):
    out = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        out.append((u**3 * p0[0] + 3 * u * u * t * p1[0] +
                    3 * u * t * t * p2[0] + t**3 * p3[0],
                    u**3 * p0[1] + 3 * u * u * t * p1[1] +
                    3 * u * t * t * p2[1] + t**3 * p3[1]))
    return out


def curve(p0, p1, p2, p3, w, col, alpha=1.0):
    polyline(bez(p0, p1, p2, p3), w, col, alpha)


def rot_rect_pts(cx, cy, w, h, deg):
    a = math.radians(deg)
    ca, sa = math.cos(a), math.sin(a)
    return [(cx + dx * ca - dy * sa, cy + dx * sa + dy * ca)
            for dx, dy in ((-w/2, -h/2), (w/2, -h/2), (w/2, h/2), (-w/2, h/2))]


# ---------------------------------------------------------------- palette
INK = C('#2b1d3a')        # deep plum-navy outline
SKY_TOP = C('#0a1c44')
SKY_MID = C('#1d3a72')
SKY_LOW = C('#3a5f96')
MOON = C('#ffe9b0')
SNOW = C('#eef4ff')
SNOW_SH = C('#c9d9f2')
SNOW_DP = C('#a9c2e4')
PINE = C('#14504a')
PINE_DK = C('#0c383f')
PINE_LT = C('#1e6b5c')
FUR = C('#a96a3f')
FUR_DK = C('#8a512c')
FUR_LT = C('#c4834f')
CREAM = C('#f3ddba')
MUZZLE = C('#e8c491')
ANTLER = C('#7a4a26')
HOOF = C('#4a2e22')
RED = C('#c1272d')
RED_DK = C('#961b24')
RED_LT = C('#e0443a')
GOLD = C('#f2b33d')
GOLD_LT = C('#ffd97a')
TEAL = C('#1f7a72')
GREEN = C('#2e7d4f')
PINK = C('#f49ac1')
WHITE = C('#ffffff')


def bell(cx, cy, r=13):
    circle(cx, cy, r, INK)
    circle(cx, cy, r - 2.5, GOLD)
    line((cx - r * 0.55, cy + r * 0.45), (cx + r * 0.55, cy + r * 0.45),
         3.5, C('#8a5a12'))
    circle(cx - r * 0.35, cy - r * 0.4, r * 0.28, GOLD_LT)


def gift(cx, cy, w, h, deg, body, ribbon):
    polygon(rot_rect_pts(cx, cy, w + 7, h + 7, deg), INK)
    polygon(rot_rect_pts(cx, cy, w, h, deg), body)
    a = math.radians(deg)
    ca, sa = math.cos(a), math.sin(a)
    def pt(dx, dy):
        return (cx + dx * ca - dy * sa, cy + dx * sa + dy * ca)
    line(pt(0, -h / 2), pt(0, h / 2), w * 0.2, ribbon)
    line(pt(-w / 2, 0), pt(w / 2, 0), h * 0.2, ribbon)
    # bow
    for s in (-1, 1):
        rot_ellipse(*pt(s * w * 0.16, -h / 2 - 6), w * 0.17, h * 0.13,
                    deg + s * 32, ribbon)


def pine(cx, base_y, height, col=PINE, dark=PINE_DK, lights=False, seed=1):
    w = height * 0.46
    rect(cx - height * 0.035, base_y - height * 0.1,
         height * 0.07, height * 0.12, C('#5a3a22'))
    layers = 4
    for i in range(layers):
        t = i / layers
        ly = base_y - height * 0.06 - t * height * 0.72
        lw = w * (1 - t * 0.62)
        lh = height * 0.34
        polygon([(cx - lw / 2, ly), (cx + lw / 2, ly), (cx, ly - lh)],
                 dark if i % 2 else col)
        # snow dusting on the layer shoulders
        polygon([(cx - lw * 0.30, ly - lh * 0.30), (cx, ly - lh),
                 (cx + lw * 0.30, ly - lh * 0.30),
                 (cx + lw * 0.13, ly - lh * 0.38), (cx, ly - lh * 0.66),
                 (cx - lw * 0.13, ly - lh * 0.38)], SNOW)
    circle(cx, base_y - height * 0.945, height * 0.026, GOLD_LT)
    if lights:
        rng = random.Random(seed)
        cols = [RED_LT, GOLD, C('#7fd4ff'), PINK, C('#9be15d')]
        for _ in range(26):
            t = rng.random()
            ly = base_y - height * 0.12 - t * height * 0.78
            lw = w * (1 - (t * 0.9) * 0.62) * 0.42
            lx = cx + rng.uniform(-lw, lw)
            circle(lx, ly, 5.5, cols[rng.randrange(len(cols))])


def zzz(cx, cy, s, col):
    """A bold graphic Z (sleep symbol), s = overall size."""
    w = s * 0.82
    t = s * 0.24
    x0, x1 = cx - w / 2, cx + w / 2
    y0, y1 = cy - s / 2, cy + s / 2
    polygon([(x0, y0), (x1, y0), (x1, y0 + t), (x0 + t * 1.15, y1 - t),
             (x1, y1 - t), (x1, y1), (x0, y1), (x0, y1 - t),
             (x1 - t * 1.15, y0 + t), (x0, y0 + t)], col)


# ---------------------------------------------------------------- scene
def draw():
    # sky gradient
    for y in range(0, 700):
        t = y / 700
        if t < 0.55:
            a, b, u = SKY_TOP, SKY_MID, t / 0.55
        else:
            a, b, u = SKY_MID, SKY_LOW, (t - 0.55) / 0.45
        col = tuple(int(a[i] + (b[i] - a[i]) * u) for i in range(3))
        rect(0, y, W, 1.05, col)
    rect(0, 698, W, H - 698, SKY_LOW)

    # stars
    rng = random.Random(20261220)
    for _ in range(170):
        x, y = rng.uniform(0, W), rng.uniform(0, 560)
        r = rng.choice([1.6, 2.0, 2.6, 3.4])
        circle(x, y, r, WHITE, alpha=rng.uniform(0.35, 0.95))
    for _ in range(14):  # sparkle crosses
        x, y = rng.uniform(30, W - 30), rng.uniform(30, 430)
        s = rng.uniform(7, 13)
        line((x - s, y), (x + s, y), 2.6, WHITE, alpha=0.85)
        line((x, y - s), (x, y + s), 2.6, WHITE, alpha=0.85)
        circle(x, y, 3, WHITE)

    # moon with warm halo (top centre-left, clear of the sleigh)
    for r, a in ((168, 0.028), (146, 0.032), (126, 0.036), (108, 0.04), (92, 0.05)):
        circle(268, 158, r, C('#ffe9b0'), alpha=a)
    circle(268, 158, 74, INK)
    circle(268, 158, 70, MOON)
    for dx, dy, r in ((-24, -18, 13), (18, 8, 10), (-6, 30, 8), (30, -30, 7)):
        circle(268 + dx, 158 + dy, r, C('#f2d384'))
    circle(300, 132, 58, SKY_MID, alpha=0.0)  # (kept full moon)

    # distant hills + tree line
    polygon([(0, 640)] + bez((0, 640), (260, 545), (520, 600), (760, 560)) +
            bez((760, 560), (900, 540), (980, 575), (1024, 565)) +
            [(1024, 720), (0, 720)], C('#7d9cc9'))
    for i, (tx, th) in enumerate([(70, 150), (150, 110), (880, 130),
                                   (960, 170), (820, 95), (230, 85)]):
        pine(tx, 648, th, col=C('#1c4a63'), dark=C('#14354e'), seed=i)

    # snow ground
    ground = ([(0, 1024), (0, 700)] +
              bez((0, 700), (300, 625), (620, 640), (1024, 615)) +
              [(1024, 1024)])
    polygon(ground, SNOW)
    # soft blue drifts
    ellipse(180, 965, 330, 70, SNOW_SH, alpha=0.55)
    ellipse(880, 925, 300, 62, SNOW_SH, alpha=0.5)
    ellipse(560, 1010, 420, 60, SNOW_SH, alpha=0.45)
    curve((0, 712), (300, 642), (620, 656), (1024, 630), 5, WHITE, alpha=0.8)

    # big decorated pines framing the scene
    pine(66, 720, 430, lights=True, seed=7)
    pine(978, 700, 360, lights=True, seed=11)

    # sleigh runner tracks + hoofprints wandering in
    curve((640, 712), (820, 700), (950, 706), (1024, 700), 6, SNOW_DP, alpha=0.8)
    curve((640, 736), (820, 726), (950, 730), (1024, 726), 6, SNOW_DP, alpha=0.65)
    for i in range(7):
        px = 60 + i * 52
        py = 972 - i * 16 + (10 if i % 2 else -6)
        rot_ellipse(px, py, 15, 9, -18, SNOW_DP, alpha=0.85)
        rot_ellipse(px + 9, py + 4, 9, 6, -18, SNOW, alpha=0.9)

    # ---------------------------------------------------------- sleigh
    ellipse(805, 712, 205, 30, SNOW_DP, alpha=0.75)          # shadow
    # gift sack behind the seat
    rot_ellipse(866, 486, 80, 94, 10, INK)
    rot_ellipse(866, 486, 74, 88, 10, GREEN)
    rot_ellipse(842, 450, 40, 56, 18, C('#37945f'))
    curve((824, 452), (838, 510), (836, 548), (826, 574), 6, C('#1e5c38'))
    curve((898, 448), (908, 506), (906, 544), (898, 572), 6, C('#1e5c38'))
    gift(806, 386, 74, 62, -14, C('#7a4fa3'), GOLD)
    gift(892, 372, 66, 78, 12, TEAL, PINK)
    gift(852, 348, 58, 52, -4, RED_LT, GOLD_LT)
    curve((806, 424), (848, 400), (888, 404), (918, 430), 14, C('#8a5a2b'))
    bell(862, 416, 12)
    # seat back (curved, right) + empty cushion: nobody is driving
    seat = (bez((886, 640), (884, 520), (886, 462), (906, 438)) +
            bez((906, 438), (922, 420), (944, 420), (958, 440)) +
            bez((958, 440), (970, 470), (968, 560), (966, 640)))
    polygon([(x, y + 5) for x, y in seat], INK)
    polygon(seat, RED)
    inner = (bez((902, 580), (900, 510), (902, 474), (914, 456)) +
             bez((914, 456), (926, 444), (940, 444), (950, 458)) +
             bez((950, 458), (956, 500), (954, 545), (952, 580)))
    polygon(inner, RED_DK)
    polyline(inner, 5, GOLD)
    for bx, by in ((927, 486), (927, 522), (927, 556)):
        circle(bx, by, 5, GOLD_LT)
    # empty seat cushion, clearly unoccupied, above the side panel
    polygon([(694, 584), (700, 540), (716, 528), (884, 528), (892, 540),
             (892, 584)], INK)
    polygon([(702, 580), (708, 546), (720, 538), (880, 538), (886, 548),
             (886, 580)], TEAL)
    line((714, 558), (878, 558), 7, C('#2a9a8e'))
    for bx in (760, 820):
        circle(bx, 558, 5, C('#14554e'))
    # sleigh body side panel with front curl
    body = (bez((648, 520), (700, 540), (730, 560), (760, 568)) +
            [(958, 568), (958, 652), (700, 652)] +
            bez((700, 652), (648, 648), (622, 612), (626, 568)) +
            bez((626, 568), (629, 532), (640, 518), (648, 520)))
    polygon([(x, y + 5) for x, y in body], INK)
    polygon(body, RED)
    # gold trim sweeping along the panel
    curve((648, 596), (760, 626), (880, 626), (950, 600), 9, GOLD)
    curve((660, 560), (770, 588), (880, 588), (946, 566), 6, GOLD_LT)
    for bx in (720, 800, 880):
        bell(bx, 618, 11)
    # front scroll
    circle(648, 540, 34, INK)
    circle(648, 540, 29, RED_LT)
    circle(648, 540, 17, RED_DK)
    circle(648, 540, 8, GOLD)
    # runner + supports
    curve((612, 618), (640, 690), (760, 706), (900, 700), 13, INK)
    curve((612, 618), (640, 690), (760, 706), (900, 700), 8, GOLD)
    curve((900, 700), (955, 698), (982, 682), (986, 656), 13, INK)
    curve((900, 700), (955, 698), (982, 682), (986, 656), 8, GOLD)
    for sx in (716, 820, 922):
        line((sx, 648), (sx - 8, 700), 11, INK)
        line((sx, 648), (sx - 8, 700), 6, GOLD)
    # lantern hanging on the front scroll, still lit for nobody
    for r, a in ((66, 0.14), (46, 0.18)):
        circle(606, 556, r, GOLD_LT, alpha=a)
    line((632, 522), (606, 528), 6, INK)
    polygon(rot_rect_pts(606, 562, 40, 52, 0), INK)
    polygon(rot_rect_pts(606, 562, 31, 43, 0), C('#ffd97a'))
    circle(606, 566, 11, C('#fff3c4'))
    rect(592, 528, 28, 9, INK)
    rect(594, 588, 24, 8, INK)

    # ---------------------------------------------------------- reindeer
    ellipse(408, 878, 300, 44, SNOW_DP, alpha=0.8)           # shadow
    ellipse(408, 868, 270, 34, C('#bcd2ef'), alpha=0.8)

    # one trace still clipped on, sagging slack to the sleigh;
    # the other lies dropped in the snow, clip unhooked
    curve((470, 838), (580, 884), (668, 856), (716, 792), 11, INK)
    curve((470, 838), (580, 884), (668, 856), (716, 792), 6.5, RED_DK)
    circle(722, 784, 13, INK)
    circle(722, 784, 8.5, GOLD)
    bell(596, 872, 12)
    bell(646, 856, 11)

    # gift-box pillow under the head, big enough to read as a pillow
    gift(202, 822, 232, 118, -3, TEAL, GOLD)
    rot_ellipse(202, 768, 118, 20, -3, WHITE, alpha=0.85)   # snow on top

    # hind leg stretched out behind, hoof upturned
    line((540, 800), (676, 848), 52, INK)
    line((540, 800), (676, 848), 42, FUR)
    rot_ellipse(700, 852, 34, 22, 14, INK)
    rot_ellipse(700, 852, 28, 17, 14, HOOF)
    line((688, 838), (700, 866), 5, C('#2e1c14'))
    # tail puff, up where it can be seen against the sky
    circle(632, 622, 34, INK)
    circle(632, 622, 28, CREAM)
    circle(620, 610, 16, WHITE)

    # body: one big curled loaf
    rot_ellipse(408, 726, 248, 140, -6, INK)
    rot_ellipse(408, 726, 240, 132, -6, FUR)
    rot_ellipse(452, 668, 196, 92, -10, FUR_LT, alpha=0.55)
    rot_ellipse(420, 792, 190, 78, -4, CREAM)                # belly
    rot_ellipse(420, 800, 168, 62, -4, C('#f8ead0'))
    # rump spot patches
    rot_ellipse(540, 668, 34, 20, -18, CREAM, alpha=0.75)
    rot_ellipse(488, 640, 24, 14, -14, CREAM, alpha=0.7)
    rot_ellipse(580, 716, 26, 15, -20, CREAM, alpha=0.65)
    # back highlight + snow piled against the belly where it settled
    curve((330, 624), (440, 596), (540, 606), (606, 652), 7, FUR_LT,
          alpha=0.8)
    for mx, mw in ((300, 90), (430, 120), (560, 84)):
        rot_ellipse(mx, 866, mw, 20, 0, WHITE, alpha=0.9)

    # the still-clipped trace, sagging slack from harness to sleigh
    # (drawn before the kick leg so the leg passes in front of it)
    curve((292, 668), (460, 730), (596, 702), (664, 634), 11, INK)
    curve((292, 668), (460, 730), (596, 702), (664, 634), 6.5, RED_DK)

    # near hind leg kicked up in its sleep, mid-dream gallop
    line((522, 770), (598, 720), 56, INK)
    line((522, 770), (598, 720), 45, FUR)
    line((598, 720), (592, 630), 44, INK)
    line((598, 720), (592, 630), 34, FUR_LT)
    rot_ellipse(590, 610, 30, 21, -28, INK)
    rot_ellipse(590, 610, 24, 16, -28, HOOF)
    line((582, 596), (596, 622), 5, C('#2e1c14'))
    # motion arcs + snow kicked up by the dream-gallop
    curve((536, 576), (558, 550), (590, 540), (614, 552), 6, SNOW_DP)
    curve((546, 546), (566, 524), (594, 516), (614, 528), 5, SNOW_DP)
    for sx, sy, sr in ((626, 646, 7), (642, 670, 5), (618, 674, 4)):
        circle(sx, sy, sr, WHITE)

    # front legs stretched straight out in front, crossed at the hooves
    line((318, 806), (168, 876), 50, INK)
    line((318, 806), (168, 876), 40, FUR)
    line((344, 830), (216, 900), 48, INK)
    line((344, 830), (216, 900), 38, FUR_DK)
    rot_ellipse(146, 882, 36, 22, 18, INK)
    rot_ellipse(146, 882, 30, 17, 18, HOOF)
    rot_ellipse(196, 908, 36, 22, 12, INK)
    rot_ellipse(196, 908, 30, 17, 12, HOOF)
    line((140, 866), (150, 896), 5, C('#2e1c14'))
    line((190, 892), (200, 920), 5, C('#2e1c14'))

    # neck ruff
    rot_ellipse(268, 700, 84, 96, 18, INK)
    rot_ellipse(268, 700, 76, 88, 18, CREAM)
    rot_ellipse(252, 716, 56, 70, 18, C('#f8ead0'))

    # antlers (behind head; hat will cover their bases): explicit
    # branching beams so the silhouette reads at a glance
    antlers = [
        # left beam + tines
        [((202, 600), (168, 500), (140, 420)),
         ((176, 528), (128, 486), (104, 430)),
         ((156, 462), (116, 436), (98, 388)),
         ((142, 424), (168, 384), (172, 344))],
        # right beam + tines
        [((284, 586), (316, 492), (344, 404)),
         ((306, 518), (356, 484), (386, 438)),
         ((328, 452), (380, 428), (404, 388)),
         ((342, 410), (330, 364), (338, 326))],
    ]
    for beam in antlers:
        for p0, p1, p2 in beam:
            pts = bez(p0, p1, p1, p2, n=20)
            polyline(pts, 20, INK)
            polyline(pts, 13, C('#9a6535'))

    # floppy ear, clear of the chest strap
    rot_ellipse(348, 638, 30, 56, 42, INK)
    rot_ellipse(348, 638, 24, 49, 42, FUR_DK)
    rot_ellipse(352, 646, 13, 34, 42, PINK)

    # head resting sideways on the gift pillow
    rot_ellipse(222, 672, 112, 92, -14, INK)
    rot_ellipse(222, 672, 105, 85, -14, FUR)
    rot_ellipse(248, 632, 72, 48, -18, FUR_LT, alpha=0.6)
    # muzzle
    rot_ellipse(140, 722, 66, 50, -10, INK)
    rot_ellipse(140, 722, 60, 44, -10, MUZZLE)
    rot_ellipse(126, 742, 40, 26, -8, CREAM)
    # tongue lolling out
    rot_ellipse(168, 772, 17, 30, 18, INK)
    rot_ellipse(168, 772, 12.5, 25, 18, PINK)
    line((164, 752), (172, 788), 3.5, C('#d96b9b'))
    # mouth curve
    curve((104, 748), (128, 762), (154, 760), (172, 748), 6, INK)
    # big red nose + sleep bubble
    circle(88, 700, 30, INK)
    circle(88, 700, 25, RED_LT)
    circle(79, 690, 8, C('#ffb3ab'))
    circle(60, 664, 19, C('#bfe3ff'), alpha=0.45)
    polyline([(60 + 19 * math.cos(t), 664 + 19 * math.sin(t))
              for t in (2 * math.pi * i / 28 for i in range(28))],
             4, C('#dff2ff'), alpha=0.9, closed=True)
    circle(53, 657, 5, WHITE, alpha=0.9)
    # closed eye, deeply asleep; blush; brow
    curve((196, 668), (216, 682), (240, 682), (256, 666), 8, INK)
    curve((202, 640), (222, 632), (244, 634), (256, 642), 6, FUR_DK)
    rot_ellipse(262, 716, 26, 15, -10, PINK, alpha=0.55)

    # Santa hat flopped over one side of the head, brim over one eye
    hat = (bez((168, 606), (210, 520), (300, 492), (368, 528)) +
           bez((368, 528), (404, 548), (404, 596), (378, 622)) +
           [(316, 600), (240, 622), (186, 628)])
    polygon([(x, y + 4) for x, y in hat], INK)
    polygon(hat, RED)
    curve((210, 566), (272, 528), (336, 528), (378, 566), 16, RED_LT,
          alpha=0.7)
    line((372, 592), (394, 624), 30, INK)                    # flopped tip
    line((372, 592), (394, 624), 22, RED)
    circle(398, 634, 27, INK)                                # pompom
    circle(398, 634, 22, WHITE)
    circle(388, 624, 9, SNOW_SH)
    line((152, 632), (322, 588), 40, INK)                    # brim
    line((152, 632), (322, 588), 31, WHITE)
    circle(158, 630, 17, WHITE)
    circle(316, 590, 17, WHITE)

    # ------------------------------------------------ harness, half on
    # chest strap still on, bells and all
    strap = bez((302, 630), (264, 700), (270, 792), (322, 852))
    polyline(strap, 40, INK)
    polyline(strap, 31, RED)
    polyline(bez((294, 636), (258, 702), (264, 788), (312, 844)), 6, GOLD)
    for bx, by in ((282, 664), (272, 728), (288, 792)):
        bell(bx, by, 15)
    # belly strap slipped right off: it hangs away from the body in a
    # loose loop, swinging clear of the belly, buckle end in the snow
    # its unbuckled end flaps up off the back where it slipped free
    line((458, 628), (498, 586), 32, INK)
    line((458, 628), (498, 586), 23, RED_DK)
    polygon(rot_rect_pts(508, 576, 36, 27, -42), INK)
    polygon(rot_rect_pts(508, 576, 28, 20, -42), GOLD)
    polygon(rot_rect_pts(508, 576, 16, 10, -42), FUR_LT)
    loose = (bez((452, 624), (562, 652), (602, 736), (556, 820)) +
             bez((556, 820), (528, 862), (492, 878), (458, 880)))
    polyline(loose, 36, INK)
    polyline(loose, 27, RED_DK)
    polyline(bez((452, 636), (548, 666), (586, 740), (544, 812)), 5, GOLD)
    bell(580, 716, 14)
    bell(548, 796, 14)
    circle(292, 668, 12, INK)
    circle(292, 668, 8, GOLD)
    # unbuckled buckle + bells lying in the snow where they fell
    polygon(rot_rect_pts(452, 884, 46, 34, -12), INK)
    polygon(rot_rect_pts(452, 884, 38, 27, -12), GOLD)
    polygon(rot_rect_pts(452, 884, 24, 15, -12), SNOW)
    bell(404, 900, 14)
    bell(508, 902, 13)
    rot_ellipse(452, 908, 70, 13, 0, SNOW_DP, alpha=0.7)

    # tipped-over cocoa mug in the foreground, spill melting the snow
    rot_ellipse(72, 950, 66, 18, -6, C('#8a5a2b'), alpha=0.85)
    rot_ellipse(54, 944, 38, 12, -6, C('#a9743f'), alpha=0.9)
    polygon(rot_rect_pts(120, 926, 56, 64, 78), INK)
    polygon(rot_rect_pts(120, 926, 48, 56, 78), RED)
    rot_ellipse(95, 934, 12, 25, 78, C('#6b4226'))
    curve((146, 900), (174, 896), (178, 926), (152, 938), 9, INK)
    curve((146, 900), (174, 896), (178, 926), (152, 938), 5, RED_DK)
    circle(124, 920, 7, WHITE)                               # mug snowflake dot
    for sx in (60, 80):                                      # steam curls
        curve((sx, 890), (sx - 9, 872), (sx + 9, 858), (sx, 842),
              6, WHITE, alpha=0.6)

    # Zzz drifting up from the head
    zzz(388, 500, 52, C('#bcd9ff'))
    zzz(466, 412, 74, C('#d6eaff'))
    zzz(560, 304, 102, WHITE)

    # a gift that tumbled off the sleigh, forgotten in the snow
    gift(872, 884, 92, 74, 9, C('#7a4fa3'), GOLD_LT)
    rot_ellipse(872, 842, 52, 13, 6, WHITE, alpha=0.8)
    gift(770, 928, 64, 52, -8, RED_LT, GOLD)
    for i in range(4):                                       # hoofprints to sleigh
        rot_ellipse(700 + i * 46, 806 + (12 if i % 2 else -4), 14, 8, 14,
                    SNOW_DP, alpha=0.8)

    # falling snow, a few big soft flakes in front
    rng = random.Random(99)
    for _ in range(130):
        x, y = rng.uniform(0, W), rng.uniform(0, 900)
        circle(x, y, rng.choice([2.2, 3.0, 4.0, 5.2]), WHITE,
               alpha=rng.uniform(0.35, 0.9))


# ---------------------------------------------------------------- output
def downsample():
    rows = []
    for y in range(H):
        row = bytearray(W * 3)
        base0 = (2 * y) * SW * 3
        base1 = (2 * y + 1) * SW * 3
        for x in range(W):
            i0 = base0 + 6 * x
            i1 = base1 + 6 * x
            j = 3 * x
            row[j] = (buf[i0] + buf[i0 + 3] + buf[i1] + buf[i1 + 3] + 2) >> 2
            row[j + 1] = (buf[i0 + 1] + buf[i0 + 4] + buf[i1 + 1] +
                          buf[i1 + 4] + 2) >> 2
            row[j + 2] = (buf[i0 + 2] + buf[i0 + 5] + buf[i1 + 2] +
                          buf[i1 + 5] + 2) >> 2
        rows.append(bytes(row))
    return rows


def png_bytes(rows):
    def chunk(tag, data):
        return (struct.pack('>I', len(data)) + tag + data +
                struct.pack('>I', zlib.crc32(tag + data) & 0xffffffff))
    raw = b''.join(b'\x00' + r for r in rows)
    return (b'\x89PNG\r\n\x1a\n' +
            chunk(b'IHDR', struct.pack('>IIBBBBB', W, H, 8, 2, 0, 0, 0)) +
            chunk(b'IDAT', zlib.compress(raw, 9)) +
            chunk(b'IEND', b''))


def main():
    draw()
    data = png_bytes(downsample())
    out = '/output/entry.png'
    try:
        os.makedirs('/output', exist_ok=True)
        with open(out, 'wb') as f:
            f.write(data)
    except OSError:
        with open('entry.png', 'wb') as f:
            f.write(data)


if __name__ == '__main__':
    main()
