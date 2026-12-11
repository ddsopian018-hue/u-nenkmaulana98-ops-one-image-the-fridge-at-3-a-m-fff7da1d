#!/usr/bin/env python3
"""Silent Disco in the Fridge -- one 1024x1024 PNG, Python stdlib only.

A cheese-wedge DJ with headphones spins two jar-lid turntables on the
middle shelf of a dark fridge at 3 a.m. Below, an egg, a tomato, a milk
carton (singing into a spoon) and a carrot dance, every one of them
wearing headphones too: it is a silent disco, so nobody upstairs wakes.

Rendering: flat papercraft-style shapes drawn with hand-rolled
primitives (scanline polygons, ellipses, thick lines, alpha blends)
onto an RGB buffer at 2x supersampling, box-downscaled for clean
edges, then encoded as PNG with zlib + struct. No third-party code.
"""
import math
import os
import struct
import zlib

S = 2                      # supersampling factor
W = H = 1024 * S
buf = bytearray(W * H * 3)


def C(hexstr):
    return (int(hexstr[1:3], 16), int(hexstr[3:5], 16), int(hexstr[5:7], 16))


# --- palette -------------------------------------------------------------
NAVY    = C("#0a0e24")
WALL    = C("#16264d")
WALL2   = C("#1c3163")
FRAME   = C("#cfe8dd")
FRAME_D = C("#8fb8a8")
SHELF   = C("#dcefe6")
SHELF_D = C("#9fc4b4")
INK     = C("#1b1633")
CHEESE  = C("#ffc93c")
CHEESE_D= C("#f0a51e")
RIND    = C("#ff8a3d")
CREAM   = C("#fff6e0")
PINK    = C("#ff5d8f")
CYAN    = C("#37d5e8")
PURPLE  = C("#7b5cff")
TEAL    = C("#1fc8a9")
RED     = C("#ef3e4a")
GREEN   = C("#3ecf5a")
GREEN_D = C("#1e9e46")
ORANGE  = C("#ff7b2f")
YOLK    = C("#ffab1a")
SILVER  = C("#cfd8e6")
WARM    = C("#ffd97a")


# --- primitives (coordinates are in final 1024-space) --------------------
def _span(y, x0, x1, col, alpha=255):
    if y < 0 or y >= H:
        return
    x0 = max(0, x0); x1 = min(W - 1, x1)
    if x1 < x0:
        return
    i = (y * W + x0) * 3
    if alpha == 255:
        buf[i:i + (x1 - x0 + 1) * 3] = bytes(col) * (x1 - x0 + 1)
    else:
        r, g, b = col
        inv = 255 - alpha
        for _ in range(x0, x1 + 1):
            buf[i]     = (r * alpha + buf[i]     * inv) // 255
            buf[i + 1] = (g * alpha + buf[i + 1] * inv) // 255
            buf[i + 2] = (b * alpha + buf[i + 2] * inv) // 255
            i += 3


def rect(x, y, w, h, col, alpha=255):
    for yy in range(int(y * S), int((y + h) * S)):
        _span(yy, int(x * S), int((x + w) * S) - 1, col, alpha)


def ellipse(cx, cy, rx, ry, col, alpha=255):
    cx, cy, rx, ry = cx * S, cy * S, rx * S, ry * S
    for yy in range(int(cy - ry), int(cy + ry) + 1):
        t = (yy - cy) / ry
        if abs(t) >= 1:
            continue
        dx = rx * math.sqrt(1 - t * t)
        _span(yy, int(cx - dx), int(cx + dx), col, alpha)


def circle(cx, cy, r, col, alpha=255):
    ellipse(cx, cy, r, r, col, alpha)


def poly(pts, col, alpha=255):
    pts = [(x * S, y * S) for x, y in pts]
    ys = [p[1] for p in pts]
    for yy in range(int(min(ys)), int(max(ys)) + 1):
        xs = []
        n = len(pts)
        for i in range(n):
            x0, y0 = pts[i]; x1, y1 = pts[(i + 1) % n]
            if (y0 <= yy < y1) or (y1 <= yy < y0):
                xs.append(x0 + (yy - y0) * (x1 - x0) / (y1 - y0))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            _span(yy, int(xs[i]), int(xs[i + 1]), col, alpha)


def line(x0, y0, x1, y1, w, col, alpha=255):
    dist = math.hypot(x1 - x0, y1 - y0)
    steps = max(2, int(dist / max(2.0, w * 0.35)))
    for i in range(steps + 1):
        t = i / steps
        circle(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, w / 2, col, alpha)


def arc(cx, cy, rx, ry, a0, a1, w, col):
    """Thick elliptical arc; angles in degrees, 0 = +x, going clockwise
    (screen y down), so the top half is 180..360."""
    steps = 48
    prev = None
    for i in range(steps + 1):
        a = math.radians(a0 + (a1 - a0) * i / steps)
        p = (cx + rx * math.cos(a), cy + ry * math.sin(a))
        if prev:
            line(prev[0], prev[1], p[0], p[1], w, col)
        prev = p


def rrect(x, y, w, h, r, col, alpha=255):
    rect(x + r, y, w - 2 * r, h, col, alpha)
    rect(x, y + r, w, h - 2 * r, col, alpha)
    for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                   (x + r, y + h - r), (x + w - r, y + h - r)):
        circle(cx, cy, r, col, alpha)


def star(cx, cy, r, col, rot=-90):
    pts = []
    for i in range(10):
        a = math.radians(rot + i * 36)
        rr = r if i % 2 == 0 else r * 0.45
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    poly(pts, col)


def note(x, y, col, s=1.0):
    """A floating music note."""
    ellipse(x, y, 17 * s, 13 * s, col)
    line(x + 15 * s, y - 2 * s, x + 15 * s, y - 62 * s, 7 * s, col)
    poly([(x + 15 * s, y - 62 * s), (x + 44 * s, y - 50 * s),
          (x + 44 * s, y - 28 * s), (x + 15 * s, y - 40 * s)], col)


def headphones(cx, cy, rx, ry, col, cup=20):
    arc(cx, cy, rx, ry, 185, 355, 13, INK)
    for sx in (-1, 1):
        ex = cx + sx * rx * math.cos(math.radians(8))
        ey = cy - ry * math.sin(math.radians(8)) + 6
        rrect(ex - cup * 0.62, ey - cup, cup * 1.24, cup * 2, cup * 0.55, col)
        rrect(ex - cup * 0.3, ey - cup * 0.55, cup * 0.6, cup * 1.1,
              cup * 0.3, INK)


def face(cx, cy, eye_dx=26, eye_r=7, mouth_w=30, happy=True, cheek=True):
    for sx in (-1, 1):
        if happy:   # closed, blissed-out arc eyes
            arc(cx + sx * eye_dx, cy + 4, eye_r + 5, eye_r + 3, 195, 345, 7, INK)
        else:
            circle(cx + sx * eye_dx, cy, eye_r, INK)
            circle(cx + sx * eye_dx + 2, cy - 2, eye_r * 0.35, CREAM)
        if cheek:
            ellipse(cx + sx * (eye_dx + 22), cy + 20, 14, 9, PINK, 120)
    ellipse(cx, cy + 26, mouth_w / 2, mouth_w * 0.42, INK)          # open mouth
    ellipse(cx, cy + 26 + mouth_w * 0.18, mouth_w * 0.3, mouth_w * 0.2, PINK)


def arm(x0, y0, x1, y1, col, w=15):
    line(x0, y0, x1, y1, w, col)
    circle(x1, y1, w * 0.72, col)


def shoe(x, y, col, flip=1):
    ellipse(x + flip * 10, y, 26, 12, col)
    rect(x + flip * 10 - 26, y - 4, 52, 8, col)


# --- the scene -------------------------------------------------------------
def draw():
    rect(0, 0, 1024, 1024, NAVY)

    # fridge shell: pale frame, dark interior, door handle on the right
    rrect(58, 34, 908, 956, 42, FRAME)
    rrect(104, 78, 816, 868, 26, WALL)
    for i, x in enumerate(range(150, 900, 92)):          # back-wall panels
        rect(x, 92, 44, 840, WALL2 if i % 2 else WALL)
    poly([(104, 78), (168, 128), (168, 896), (104, 946)], C("#0f1c3d"))   # left wall
    poly([(920, 78), (856, 128), (856, 896), (920, 946)], C("#0f1c3d"))   # right wall
    rrect(936, 300, 20, 300, 10, FRAME_D)                # handle
    circle(88, 180, 9, FRAME_D); circle(88, 840, 9, FRAME_D)   # hinges

    # fridge bulb + warm cone of light over the DJ
    poly([(512, 118), (250, 640), (774, 640)], WARM, 52)
    poly([(512, 118), (350, 640), (674, 640)], WARM, 46)
    rect(496, 84, 32, 22, SILVER)
    circle(512, 128, 30, WARM)
    circle(512, 128, 52, WARM, 70)
    circle(512, 128, 86, WARM, 34)

    # disco ball, top left, throwing coloured spots
    line(212, 92, 212, 150, 5, SILVER)
    circle(212, 196, 47, C("#9fb6d9"))
    for dx, dy, col in ((-26, -22, CYAN), (4, -30, PINK), (28, -12, WARM),
                        (-30, 8, PINK), (0, 2, CREAM), (26, 16, CYAN),
                        (-12, 28, WARM), (16, 32, PINK)):
        circle(212 + dx, 196 + dy, 11, col)
    arc(212, 196, 47, 47, 20, 160, 4, C("#6f87ad"))
    arc(212, 196, 47, 20, 0, 180, 4, C("#6f87ad"))
    poly([(248, 232), (452, 612), (338, 640)], CYAN, 30)
    poly([(182, 238), (128, 612), (238, 640)], PINK, 30)

    # clock, top right: 3:00 on the dot (clear of the string lights)
    circle(806, 228, 58, INK)
    circle(806, 228, 50, CREAM)
    for k in range(12):
        a = math.radians(k * 30)
        circle(806 + 40 * math.cos(a), 228 + 40 * math.sin(a),
               5 if k % 3 == 0 else 3, INK)
    line(806, 228, 806, 192, 9, INK)          # minute hand up
    line(806, 228, 838, 228, 11, RED)         # hour hand on 3
    circle(806, 228, 8, INK)

    # string lights swagged across the top
    bulb_cols = [PINK, WARM, CYAN, GREEN, PURPLE]
    for x0, x1, sag in ((150, 500, 58), (524, 874, 58)):
        prev = None
        for i in range(41):
            t = i / 40
            x = x0 + (x1 - x0) * t
            y = 108 + sag * 4 * t * (1 - t)
            if prev:
                line(prev[0], prev[1], x, y, 4, INK)
            prev = (x, y)
            if i % 5 == 2:
                col = bulb_cols[(i // 5 + (0 if x0 < 300 else 2)) % 5]
                circle(x, y + 15, 17, col, 70)
                circle(x, y + 15, 10, col)

    # quiet jars on the back shelf, either side of the DJ
    for x, col in ((150, TEAL), (214, PINK), (748, PURPLE), (812, CYAN)):
        rrect(x, 452, 52, 92, 12, col, 150)
        rect(x + 4, 436, 44, 18, SILVER)
        circle(x + 26, 492, 15, CREAM, 110)

    # ---- the cheese-wedge DJ -------------------------------------------
    # raised arm first (behind the wedge), then the scratching arm
    arm(648, 452, 758, 318, CHEESE_D, 26)
    wedge = [(318, 516), (668, 282), (668, 544)]
    poly([(x + 16, y + 18) for x, y in wedge], INK, 90)      # paper shadow
    poly(wedge, CHEESE)
    poly([(628, 308), (668, 282), (668, 544), (628, 544)], RIND)   # rind
    for hx, hy, hr in ((420, 486, 26), (540, 352, 20), (586, 478, 30),
                       (468, 420, 15), (616, 398, 14)):
        circle(hx, hy, hr, CHEESE_D)
        circle(hx - hr * 0.25, hy - hr * 0.25, hr * 0.55, C("#ffda6b"))
    # DJ shades + grin
    rrect(452, 396, 66, 40, 16, INK)
    rrect(532, 396, 66, 40, 16, INK)
    rect(514, 408, 22, 10, INK)
    line(452, 404, 408, 388, 9, INK)
    line(466, 412, 492, 412, 7, CYAN); line(546, 412, 572, 412, 7, CYAN)
    arc(526, 452, 42, 30, 15, 165, 11, INK)                   # big grin
    ellipse(526, 472, 30, 13, INK)
    ellipse(526, 478, 18, 8, PINK)
    ellipse(436, 462, 17, 11, PINK, 130)
    headphones(526, 402, 108, 96, PINK, cup=27)

    # turntable deck: two jar lids on a mixer box
    rrect(292, 540, 440, 74, 14, C("#2a1e52"))
    rect(292, 540, 440, 16, C("#3d2c74"))
    for cx, label in ((412, PINK), (618, CYAN)):
        ellipse(cx, 552, 102, 30, INK)
        ellipse(cx, 548, 102, 30, C("#241a45"))
        ellipse(cx, 548, 78, 22, C("#33255e"))
        ellipse(cx, 548, 44, 13, label)
        circle(cx, 548, 6, CREAM)
    for i, col in enumerate((PINK, WARM, CYAN, GREEN, PURPLE)):
        circle(486 + i * 14, 588, 6, col)
    rect(478, 596, 76, 8, SILVER)
    circle(516, 600, 10, RED)
    arm(398, 498, 372, 540, CHEESE_D, 24)     # scratching hand ON the left lid
    circle(372, 542, 17, CHEESE)

    # middle shelf the DJ stands on
    rect(128, 614, 768, 20, SHELF)
    rect(128, 634, 768, 10, SHELF_D)
    poly([(180, 644), (224, 644), (180, 692)], SHELF_D)
    poly([(844, 644), (800, 644), (844, 692)], SHELF_D)

    # ---- dance floor -----------------------------------------------------
    for cx, col in ((220, PINK), (400, CYAN), (580, WARM), (770, PURPLE)):
        ellipse(cx, 916, 104, 26, col, 64)
    rect(128, 928, 768, 18, SHELF)

    # egg dancer (left), arms up
    ellipse(222, 918, 74, 16, INK, 90)
    arm(168, 812, 116, 724, CREAM, 17)
    arm(276, 812, 330, 730, CREAM, 17)
    egg = []
    for i in range(49):
        a = 2 * math.pi * i / 48
        taper = 1 - 0.22 * max(0.0, -math.sin(a))
        egg.append((222 + 66 * taper * math.cos(a), 822 + 92 * math.sin(a)))
    poly([(x + 10, y + 12) for x, y in egg], INK, 80)
    poly(egg, CREAM)
    circle(222, 856, 34, YOLK)
    circle(210, 844, 12, C("#ffc65c"))
    face(222, 782, eye_dx=24, mouth_w=30)
    headphones(222, 786, 62, 72, TEAL, cup=19)
    shoe(192, 922, TEAL, -1); shoe(252, 922, TEAL, 1)

    # tomato dancer, bouncing
    ellipse(402, 918, 80, 16, INK, 90)
    arm(336, 806, 282, 736, RED, 17)
    arm(468, 806, 524, 720, RED, 17)
    circle(412, 830, 82, INK, 80)
    circle(402, 820, 82, RED)
    ellipse(372, 772, 30, 18, C("#ff8a8a"), 150)
    for dx, rot in ((-34, -150), (0, -90), (34, -30)):
        star(402 + dx, 742, 26, GREEN, rot)
    rect(394, 706, 16, 34, GREEN_D)
    face(402, 812, eye_dx=28, mouth_w=36)
    headphones(402, 816, 80, 76, PURPLE, cup=20)
    shoe(368, 922, PURPLE, -1); shoe(436, 922, PURPLE, 1)

    # milk carton, singing into a spoon microphone
    ellipse(588, 918, 76, 16, INK, 90)
    arm(640, 806, 700, 716, CREAM, 17)
    poly([(550, 930), (646, 930), (646, 768), (598, 712), (550, 768)], INK, 80)
    poly([(540, 918), (636, 918), (636, 756), (588, 700), (540, 756)], CREAM)
    poly([(540, 756), (588, 700), (636, 756)], CYAN)          # folded gable top
    line(588, 700, 588, 756, 7, C("#1aa7c4"))                 # gable crease
    line(540, 756, 636, 756, 7, C("#1aa7c4"))
    rect(540, 820, 96, 40, CYAN)
    circle(588, 840, 15, CREAM)
    face(588, 786, eye_dx=24, mouth_w=34)
    headphones(588, 790, 54, 62, PINK, cup=18)
    arm(548, 836, 518, 848, CREAM, 16)                        # mic arm, low
    line(518, 848, 552, 812, 9, SILVER)                       # spoon handle
    ellipse(558, 804, 22, 15, SILVER)                         # spoon bowl at mouth
    ellipse(558, 804, 13, 9, C("#eef3fb"))
    shoe(562, 926, PINK, -1); shoe(616, 926, PINK, 1)

    # carrot dancer (right), leaning into it
    ellipse(782, 918, 70, 16, INK, 90)
    for dx, dy in ((-26, -58), (0, -74), (26, -58)):
        line(782, 716, 782 + dx, 716 + dy, 15, GREEN)
        circle(782 + dx, 716 + dy, 13, GREEN)
    arm(742, 800, 684, 724, ORANGE, 16)
    arm(822, 800, 878, 730, ORANGE, 16)
    carrot = [(728, 716), (836, 716), (796, 918), (782, 930), (768, 918)]
    poly([(x + 10, y + 12) for x, y in carrot], INK, 80)
    poly(carrot, ORANGE)
    for y, x0, x1 in ((762, 742, 786), (812, 758, 800), (862, 772, 798)):
        line(x0, y, x1, y + 8, 8, C("#d95d14"))
    face(782, 756, eye_dx=25, mouth_w=32)
    headphones(782, 758, 58, 54, WARM, cup=18)
    shoe(756, 928, GREEN_D, -1); shoe(808, 928, GREEN_D, 1)

    # music notes + confetti stars in the glow
    note(300, 300, CYAN, 1.0)
    note(724, 470, PINK, 0.85)
    note(176, 600, WARM, 0.8)
    note(852, 620, CYAN, 0.8)
    for x, y, col in ((356, 196, WARM), (668, 180, PINK), (150, 330, CYAN),
                      (872, 340, WARM), (486, 668, PINK), (640, 676, CYAN)):
        star(x, y, 15, col)

    # crescent moon low on the door frame: the house upstairs is asleep
    circle(84, 700, 17, WARM)
    circle(94, 694, 14, FRAME)


# --- output ------------------------------------------------------------------
def downscale():
    """2x2 box average from the supersampled buffer to 1024x1024."""
    out = bytearray(1024 * 1024 * 3)
    src = bytes(buf)
    row = W * 3
    o = 0
    for y in range(1024):
        i0 = (2 * y) * row
        i1 = i0 + row
        for _ in range(1024):
            out[o]     = (src[i0]     + src[i0 + 3] + src[i1]     + src[i1 + 3]) >> 2
            out[o + 1] = (src[i0 + 1] + src[i0 + 4] + src[i1 + 1] + src[i1 + 4]) >> 2
            out[o + 2] = (src[i0 + 2] + src[i0 + 5] + src[i1 + 2] + src[i1 + 5]) >> 2
            i0 += 6; i1 += 6; o += 3
    return out


def write_png(path, pixels):
    raw = bytearray()
    stride = 1024 * 3
    for y in range(1024):
        raw.append(0)
        raw += pixels[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", 1024, 1024, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)


def main():
    draw()
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    os.makedirs(out_dir, exist_ok=True)
    write_png(os.path.join(out_dir, "entry.png"), downscale())


if __name__ == "__main__":
    main()
