#!/usr/bin/env python3
"""Tiny Robot Coffee Buddy — a cozy indie-game illustration, drawn from scratch.

Pure Python standard library only (no Pillow, no network, no fonts, no
external assets). A small software rasteriser draws one 1024x1024 picture
of the cutest tiny robot buddy holding a cup of coffee in a warm cafe, and
writes it as a PNG to $MAKEFUN_OUTPUT_DIR/entry.png (default /output).

Deterministic: the same input always produces byte-identical output.
"""

import math
import os
import struct
import zlib

W = 1024
H = 1024

# ---------------------------------------------------------------- palette
CREAM = (255, 247, 233)
CREAM_SHADE = (242, 221, 187)
WALL_TOP = (251, 238, 211)
WALL_BOT = (243, 211, 167)
SKY_TOP = (255, 227, 166)
SKY_BOT = (255, 190, 120)
SUN = (255, 217, 122)
SUN_CORE = (255, 243, 196)
WOOD_DARK = (122, 74, 40)
WOOD_MID = (169, 113, 63)
WOOD_LIGHT = (190, 138, 82)
TABLE_TOP = (176, 123, 74)
TABLE_BOT = (126, 79, 39)
TEAL = (78, 155, 142)
TEAL_DARK = (58, 122, 112)
TEAL_LIGHT = (95, 179, 166)
INK = (58, 42, 30)          # outlines / eyes
INK_SOFT = (74, 46, 28)
COFFEE = (107, 66, 38)
LATTE = (247, 232, 208)
BLUSH = (246, 164, 143)
GLOW = (255, 190, 90)
HILL = (168, 178, 120)
HILL2 = (140, 158, 104)
WHITE = (255, 255, 255)
BEAN = (74, 46, 28)
BEAN_CREASE = (122, 74, 40)
TERRA = (214, 120, 74)

# ---------------------------------------------------------------- canvas
buf = bytearray(W * H * 3)
clip = [0, 0, W, H]  # active clip rect (x0, y0, x1, y1); window interiors use it


def _clip(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


def blend_px(x, y, color, alpha):
    """Blend one pixel. alpha 0..255."""
    if alpha <= 0 or x < clip[0] or x >= clip[2] or y < clip[1] or y >= clip[3]:
        return
    i = (y * W + x) * 3
    if alpha >= 255:
        buf[i] = color[0]
        buf[i + 1] = color[1]
        buf[i + 2] = color[2]
        return
    a = alpha
    ia = 255 - a
    buf[i] = (color[0] * a + buf[i] * ia) // 255
    buf[i + 1] = (color[1] * a + buf[i + 1] * ia) // 255
    buf[i + 2] = (color[2] * a + buf[i + 2] * ia) // 255


def fill_span(y, x0, x1, color, alpha=255):
    """Fill pixels [x0, x1) on row y (floats ok, clipped)."""
    if y < clip[1] or y >= clip[3]:
        return
    a = int(math.floor(x0))
    b = int(math.ceil(x1))
    if a < clip[0]:
        a = clip[0]
    if b > clip[2]:
        b = clip[2]
    if b <= a:
        return
    row = y * W * 3
    if alpha >= 255:
        pat = bytes(color) * (b - a)
        buf[row + a * 3: row + b * 3] = pat
    else:
        ia = 255 - alpha
        r, g, bl = color
        for x in range(a, b):
            i = row + x * 3
            buf[i] = (r * alpha + buf[i] * ia) // 255
            buf[i + 1] = (g * alpha + buf[i + 1] * ia) // 255
            buf[i + 2] = (bl * alpha + buf[i + 2] * ia) // 255


def ellipse(cx, cy, rx, ry, color, alpha=255, outline=None, ow=0):
    """Filled ellipse with soft 1px anti-aliased edges."""
    if outline is not None and ow > 0:
        ellipse(cx, cy, rx + ow, ry + ow, outline, alpha)
    y0 = int(math.floor(cy - ry))
    y1 = int(math.ceil(cy + ry))
    for y in range(max(0, y0), min(H, y1 + 1)):
        dy = (y + 0.5 - cy) / ry
        if abs(dy) >= 1.0:
            continue
        dx = rx * math.sqrt(1.0 - dy * dy)
        x0f = cx - dx
        x1f = cx + dx
        lx = int(math.floor(x0f))
        rxp = int(math.floor(x1f))
        fill_span(y, lx + 1, rxp, color, alpha)
        cov_l = _clip(lx + 1 - x0f, 0.0, 1.0)
        cov_r = _clip(x1f - rxp, 0.0, 1.0)
        if cov_l > 0:
            blend_px(lx, y, color, int(alpha * cov_l))
        if cov_r > 0 and rxp != lx:
            blend_px(rxp, y, color, int(alpha * cov_r))


def disc(cx, cy, r, color, alpha=255, outline=None, ow=0):
    ellipse(cx, cy, r, r, color, alpha, outline, ow)


def round_rect(x, y, w, h, r, color, alpha=255, outline=None, ow=0):
    """Rounded rectangle, x/y/w/h floats."""
    if outline is not None and ow > 0:
        round_rect(x - ow, y - ow, w + 2 * ow, h + 2 * ow, r + ow,
                   outline, alpha)
    x0, y0 = x, y
    x1, y1 = x + w, y + h
    cx0, cx1 = x0 + r, x1 - r
    cy0, cy1 = y0 + r, y1 - r
    for yy in range(max(0, int(math.floor(y0))), min(H, int(math.ceil(y1)) + 1)):
        yc = yy + 0.5
        if yc < cy0:
            dy = (cy0 - yc) / r
            dx = r * math.sqrt(max(0.0, 1.0 - dy * dy))
            fill_span(yy, cx0 - dx, cx1 + dx, color, alpha)
        elif yc > cy1:
            dy = (yc - cy1) / r
            dx = r * math.sqrt(max(0.0, 1.0 - dy * dy))
            fill_span(yy, cx0 - dx, cx1 + dx, color, alpha)
        else:
            fill_span(yy, x0, x1, color, alpha)


def poly(points, color, alpha=255):
    """Scanline-filled polygon (list of (x, y))."""
    if len(points) < 3:
        return
    ys = [p[1] for p in points]
    y0 = max(0, int(math.floor(min(ys))))
    y1 = min(H - 1, int(math.ceil(max(ys))))
    n = len(points)
    for y in range(y0, y1 + 1):
        yc = y + 0.5
        xs = []
        for i in range(n):
            x0, y0p = points[i]
            x1, y1p = points[(i + 1) % n]
            if (y0p <= yc < y1p) or (y1p <= yc < y0p):
                t = (yc - y0p) / (y1p - y0p)
                xs.append(x0 + t * (x1 - x0))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            fill_span(y, xs[i], xs[i + 1], color, alpha)


def capsule(x0, y0, x1, y1, t, color, alpha=255):
    """Thick round-capped line, drawn as overlapping discs."""
    dist = math.hypot(x1 - x0, y1 - y0)
    steps = max(2, int(dist / max(1.0, t * 0.35)) + 1)
    r = t / 2.0
    for i in range(steps + 1):
        s = i / steps
        disc(x0 + (x1 - x0) * s, y0 + (y1 - y0) * s, r, color, alpha)


def arc(cx, cy, r, a0, a1, color, t, alpha=255):
    """Arc stroke (angles in degrees, 0 = east, positive clockwise/down)."""
    span = abs(a1 - a0)
    steps = max(4, int(span / 4) + 1)
    for i in range(steps + 1):
        a = math.radians(a0 + (a1 - a0) * i / steps)
        disc(cx + r * math.cos(a), cy + r * math.sin(a), t / 2.0,
             color, alpha)


def glow(cx, cy, rx, ry, color, alpha_max, steps=7):
    """Soft radial glow: stacked translucent ellipses, largest first."""
    for i in range(steps, 0, -1):
        f = i / steps
        a = int(alpha_max * (1.0 - f) * (1.0 - f))
        if a > 0:
            ellipse(cx, cy, rx * f, ry * f, color, a)


def vgrad(y0, y1, c0, c1):
    """Vertical gradient over the whole width."""
    for y in range(max(0, int(y0)), min(H, int(y1))):
        t = (y - y0) / max(1.0, (y1 - y0))
        c = tuple(int(c0[i] + (c1[i] - c0[i]) * t) for i in range(3))
        fill_span(y, 0, W, c)


def hgrad(x0, x1, y0, y1, c0, c1):
    """Horizontal gradient inside a rectangle band."""
    for y in range(max(0, int(y0)), min(H, int(y1))):
        for x in range(max(0, int(x0)), min(W, int(x1))):
            t = (x - x0) / max(1.0, (x1 - x0))
            c = tuple(int(c0[i] + (c1[i] - c0[i]) * t) for i in range(3))
            blend_px(x, y, c, 255)


# ---------------------------------------------------------------- scene
def draw_wall():
    vgrad(0, 760, WALL_TOP, WALL_BOT)
    # warm sun glow, upper right (many steps so no banding rings show)
    glow(830, 120, 330, 260, (255, 205, 120), 80, steps=20)
    # faint bokeh sparkles in the light
    for (x, y, r, a) in [(880, 90, 16, 46), (950, 170, 11, 40),
                         (790, 200, 9, 36), (700, 70, 12, 30),
                         (120, 60, 10, 30), (60, 300, 8, 26)]:
        disc(x, y, r, (255, 240, 200), a)


def draw_window():
    # frame
    round_rect(58, 92, 340, 344, 18, WOOD_DARK, outline=INK_SOFT, ow=3)
    # sky
    for y in range(110, 418):
        t = (y - 110) / 308.0
        c = tuple(int(SKY_TOP[i] + (SKY_BOT[i] - SKY_TOP[i]) * t)
                  for i in range(3))
        fill_span(y, 76, 382, c)
    # sun + halo (clipped to the window glass)
    clip[0], clip[1], clip[2], clip[3] = 76, 110, 382, 418
    glow(300, 178, 95, 95, SUN, 110, steps=12)
    disc(300, 178, 46, SUN, outline=(255, 236, 170), ow=4)
    disc(292, 170, 14, SUN_CORE)
    # distant hills
    ellipse(150, 440, 190, 90, HILL)
    ellipse(330, 450, 200, 100, HILL2)
    # tiny trees on the hills
    for (tx, ty, s) in [(140, 372, 1.0), (205, 386, 0.8), (330, 380, 0.9)]:
        capsule(tx, ty + 6 * s, tx, ty + 22 * s, 5 * s, (90, 70, 40))
        disc(tx, ty, 15 * s, (110, 138, 88))
        disc(tx - 9 * s, ty + 7 * s, 10 * s, (126, 152, 100))
        disc(tx + 9 * s, ty + 7 * s, 10 * s, (100, 126, 80))
    clip[0], clip[1], clip[2], clip[3] = 0, 0, W, H
    # window cross bars
    round_rect(222, 110, 14, 308, 6, WOOD_DARK)
    round_rect(76, 256, 306, 14, 6, WOOD_DARK)
    # sill
    round_rect(44, 428, 370, 26, 10, WOOD_MID, outline=INK_SOFT, ow=3)
    # soft light rays slanting out of the window
    poly([(400, 150), (470, 130), (700, 430), (610, 450)],
         (255, 244, 210), 20)
    poly([(400, 300), (450, 290), (640, 470), (580, 480)],
         (255, 244, 210), 16)


def draw_picture_frame():
    round_rect(462, 108, 150, 122, 12, WOOD_DARK, outline=INK_SOFT, ow=3)
    round_rect(476, 122, 122, 94, 6, (253, 240, 214))
    # little heart above a tiny coffee cup
    disc(520, 154, 13, TERRA)
    disc(548, 154, 13, TERRA)
    poly([(509, 162), (559, 162), (534, 190)], TERRA)
    round_rect(520, 192, 28, 16, 4, TEAL)
    arc(548, 200, 7, -70, 70, TEAL, 4)


def draw_shelf():
    # brackets
    poly([(690, 330), (716, 330), (690, 356)], WOOD_DARK)
    poly([(920, 330), (946, 330), (946, 356)], WOOD_DARK)
    # plank
    round_rect(648, 302, 330, 28, 10, WOOD_MID, outline=INK_SOFT, ow=3)
    # cup 1 (small, teal)
    round_rect(678, 258, 58, 44, 10, TEAL, outline=INK_SOFT, ow=3)
    arc(736, 280, 12, -75, 75, TEAL, 6)
    ellipse(707, 260, 29, 7, COFFEE)
    # jar (honey / beans)
    round_rect(772, 246, 52, 56, 10, (250, 214, 160), outline=INK_SOFT, ow=3)
    round_rect(778, 238, 40, 12, 5, WOOD_DARK)
    ellipse(798, 276, 16, 20, (190, 130, 60))
    disc(790, 270, 5, (120, 80, 36))
    disc(806, 282, 5, (120, 80, 36))
    # potted plant
    poly([(896, 266), (948, 266), (940, 302), (904, 302)], TERRA,
         )
    round_rect(890, 258, 64, 12, 5, (196, 104, 62))
    ellipse(922, 238, 14, 30, (96, 140, 96))
    ellipse(902, 248, 12, 24, (120, 164, 110))
    ellipse(942, 248, 12, 24, (84, 124, 84))
    disc(922, 214, 8, (130, 172, 118))


def draw_table():
    vgrad(718, 1024, TABLE_TOP, TABLE_BOT)
    # table front edge highlight
    fill_span(718, 0, W, (205, 152, 94), 255)
    fill_span(719, 0, W, (190, 138, 82), 255)
    # plank seams + grain
    for x in (300, 700):
        for y in range(724, 1024):
            blend_px(x, y, (110, 68, 35), 70)
    for (x0, y0, x1, y1) in [(90, 800, 240, 796), (760, 780, 940, 786),
                             (120, 950, 260, 946), (820, 960, 960, 954),
                             (60, 880, 180, 884), (700, 880, 830, 876)]:
        capsule(x0, y0, x1, y1, 3, (110, 68, 35), 55)
    # scattered coffee beans
    beans = [(298, 902, 16, 11, -20), (716, 922, 15, 10, 25),
             (664, 872, 13, 9, -35), (336, 862, 14, 10, 15),
             (806, 852, 15, 10, -10), (248, 952, 13, 9, 30),
             (782, 962, 14, 10, -25), (392, 948, 12, 9, 10)]
    for (bx, by, brx, bry, ang) in beans:
        ellipse(bx, by, brx, bry, BEAN, outline=INK_SOFT, ow=2)
        a = math.radians(ang)
        dx, dy = math.cos(a) * (brx - 4), math.sin(a) * (brx - 4)
        capsule(bx - dx, by - dy, bx + dx, by + dy, 3, BEAN_CREASE, 220)
    # crumbs near the robot
    for (x, y, r) in [(330, 880, 3), (700, 890, 3), (690, 940, 4),
                      (320, 930, 4), (740, 870, 3)]:
        disc(x, y, r, (90, 58, 32), 200)
    # little spoon on the table, right of the robot
    capsule(706, 912, 742, 946, 6, (214, 196, 170))
    ellipse(748, 952, 13, 17, (226, 208, 182), outline=INK_SOFT, ow=2)


def draw_shadow():
    ellipse(512, 852, 200, 30, (60, 35, 18), 70)
    ellipse(512, 850, 160, 22, (60, 35, 18), 60)


def draw_robot():
    # ---- antenna (behind head) + glowing bulb
    capsule(512, 348, 512, 300, 9, INK_SOFT)
    glow(512, 282, 74, 74, GLOW, 120, steps=7)
    disc(512, 282, 21, (255, 196, 92), outline=INK_SOFT, ow=3)
    disc(505, 275, 7, (255, 244, 200))
    disc(518, 288, 4, (255, 226, 150))
    # ---- ears (behind head)
    disc(360, 470, 27, TEAL, outline=INK_SOFT, ow=4)
    disc(664, 470, 27, TEAL, outline=INK_SOFT, ow=4)
    disc(360, 470, 11, TEAL_LIGHT)
    disc(664, 470, 11, TEAL_LIGHT)
    # ---- feet
    ellipse(452, 818, 46, 22, CREAM, outline=INK_SOFT, ow=4)
    ellipse(572, 818, 46, 22, CREAM, outline=INK_SOFT, ow=4)
    ellipse(452, 812, 30, 10, CREAM_SHADE)
    ellipse(572, 812, 30, 10, CREAM_SHADE)
    # ---- body
    round_rect(392, 556, 240, 250, 72, CREAM, outline=INK_SOFT, ow=5)
    # soft shading at the bottom of the body
    ellipse(512, 800, 105, 34, CREAM_SHADE, 120)
    ellipse(512, 792, 80, 22, CREAM_SHADE, 90)
    # chest panel with a tiny coffee-cup emblem, peeking out under the chin
    round_rect(458, 614, 108, 44, 15, TEAL, outline=INK_SOFT, ow=3)
    round_rect(496, 626, 32, 18, 5, LATTE)
    arc(528, 635, 7, -70, 70, LATTE, 4)
    disc(506, 621, 4, TERRA)
    disc(518, 621, 4, TERRA)
    poly([(503, 624), (521, 624), (512, 632)], TERRA)
    # tiny heart on the body below the cup
    disc(504, 788, 6, TERRA)
    disc(520, 788, 6, TERRA)
    poly([(499, 791), (525, 791), (512, 802)], TERRA)
    # little bolts on the body corners
    for (bx, by) in [(420, 580), (604, 580), (420, 780), (604, 780)]:
        disc(bx, by, 8, TEAL_DARK)
        disc(bx - 2, by - 2, 3, TEAL_LIGHT)
    # ---- arms reaching in to hold the cup (a shade darker than the body
    # so they read as separate little limbs)
    capsule(404, 636, 448, 714, 36, CREAM_SHADE)
    capsule(620, 636, 576, 714, 36, CREAM_SHADE)
    # arm outlines (thin dark edge on the outer side)
    capsule(390, 640, 428, 700, 5, INK_SOFT, 160)
    capsule(634, 640, 596, 700, 5, INK_SOFT, 160)
    # ---- the coffee cup, held with both hands
    # handle (behind cup body, right side)
    arc(592, 714, 26, -80, 80, TEAL, 12)
    # cup body: gently tapered, warm white with a teal band
    poly([(436, 660), (588, 660), (572, 776), (452, 776)], CREAM)
    # cup outline: left + right + bottom edges
    capsule(436, 660, 452, 776, 6, INK_SOFT)
    capsule(588, 660, 572, 776, 6, INK_SOFT)
    capsule(452, 776, 572, 776, 6, INK_SOFT)
    capsule(436, 660, 588, 660, 6, INK_SOFT)
    # teal band
    poly([(442, 704), (582, 704), (578, 738), (446, 738)], TEAL)
    # tiny heart on the band
    disc(504, 718, 6, LATTE)
    disc(518, 718, 6, LATTE)
    poly([(499, 721), (523, 721), (511, 732)], LATTE)
    # coffee surface with latte heart
    ellipse(512, 662, 74, 14, COFFEE)
    ellipse(512, 662, 62, 10, (126, 80, 46))
    disc(502, 661, 7, LATTE)
    disc(520, 661, 7, LATTE)
    poly([(496, 663), (526, 663), (511, 672)], LATTE)
    # ---- little hands gripping the cup
    disc(446, 720, 25, CREAM, outline=INK_SOFT, ow=4)
    disc(578, 720, 25, CREAM, outline=INK_SOFT, ow=4)
    disc(440, 714, 8, (255, 252, 244), 140)
    disc(572, 714, 8, (255, 252, 244), 140)
    # ---- steam, curling up gently from the cup, beside the cheeks
    steam_wisp(455, 292, 656)
    steam_wisp(570, 300, 656)

    # ---- head
    ellipse(512, 470, 152, 142, CREAM, outline=INK_SOFT, ow=5)
    # soft shading under the chin + highlight on the forehead
    ellipse(512, 590, 100, 30, CREAM_SHADE, 110)
    ellipse(462, 380, 62, 34, (255, 252, 244), 130)
    # ---- face
    # happy raised eyebrows
    arc(462, 442, 30, 205, 335, INK, 7)
    arc(562, 442, 30, 205, 335, INK, 7)
    # big warm eyes
    ellipse(462, 470, 27, 36, INK)
    ellipse(562, 470, 27, 36, INK)
    disc(453, 458, 10, WHITE)
    disc(553, 458, 10, WHITE)
    disc(470, 482, 5, WHITE, 220)
    disc(570, 482, 5, WHITE, 220)
    # tiny nose
    disc(512, 500, 6, (214, 150, 110))
    # rosy cheeks
    ellipse(424, 522, 27, 16, BLUSH, 175)
    ellipse(600, 522, 27, 16, BLUSH, 175)
    # small content smile
    arc(512, 512, 27, 15, 165, INK, 7)


def steam_wisp(x0, y_top, y_bot):
    """One wavy column of steam: overlapping translucent puffs."""
    steps = 10
    for i in range(steps):
        t = i / (steps - 1)
        y = y_bot - (y_bot - y_top) * t
        x = x0 + 22.0 * math.sin(t * 5.2 + 0.6)
        # faint at the cup, fullest mid-rise, fading at the top
        a = int(125 * math.sin(math.pi * (0.12 + 0.72 * t)))
        r = 11 + 10 * t
        ellipse(x, y, r, r * 1.5, (255, 252, 246), a)


def draw_sparkles():
    for (x, y, s) in [(700, 420, 10), (330, 560, 8), (700, 620, 9),
                      (850, 480, 8), (180, 520, 7)]:
        disc(x, y, 3, (255, 220, 140), 200)
        capsule(x - s, y, x + s, y, 3, (255, 220, 140), 170)
        capsule(x, y - s, x, y + s, 3, (255, 220, 140), 170)


# ---------------------------------------------------------------- PNG out
def write_png(path, width, height):
    raw = bytearray()
    for y in range(height):
        raw.append(0)  # filter: none
        raw += buf[y * width * 3:(y + 1) * width * 3]
    comp = zlib.compress(bytes(raw), 9)

    def chunk(typ, data):
        out = struct.pack(">I", len(data)) + typ + data
        out += struct.pack(">I", zlib.crc32(typ + data) & 0xFFFFFFFF)
        return out

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", comp)
    png += chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    os.makedirs(out_dir, exist_ok=True)
    draw_wall()
    draw_window()
    draw_picture_frame()
    draw_shelf()
    draw_table()
    draw_shadow()
    draw_robot()
    draw_sparkles()
    path = os.path.join(out_dir, "entry.png")
    size = write_png(path, W, H)
    print("wrote %s (%d bytes, %dx%d)" % (path, size, W, H))


if __name__ == "__main__":
    main()
