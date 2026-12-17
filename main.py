#!/usr/bin/env python3
"""Deny Everything: The Cat on the Keyboard.

Pure-stdlib rasterizer (no PIL in the grader sandbox). Draws one
1024x1024 picture to /output/entry.png (or a path given as argv[1]):
a big orange cat sitting ON a keyboard, caught mid-crime, one paw
still planted on the glowing ENTER key, the other paw raised in
denial, wide innocent eyes locked on the viewer, while the monitor
behind shows the gibberish it just typed -- already SENT to the boss
and 46 others.
"""
import math
import os
import struct
import sys
import zlib

S = 2            # supersample factor for antialiasing
W = H = 1024
CW, CH = W * S, H * S


def C(r, g, b):
    return (r, g, b)


# palette
INK = C(38, 28, 34)
ROOM_TOP = C(24, 26, 48)
ROOM_BOT = C(52, 40, 66)
DESK = C(96, 62, 52)
DESK_D = C(74, 46, 40)
SCREEN = C(196, 240, 255)
SCREEN_D = C(140, 205, 240)
BEZEL = C(30, 32, 44)
KEY = C(238, 240, 248)
KEY_D = C(196, 200, 216)
KEYBASE = C(44, 46, 66)
ENTER = C(255, 84, 84)
ENTER_D = C(214, 52, 62)
FUR = C(248, 156, 62)
FUR_D = C(226, 118, 40)
FUR_L = C(255, 196, 120)
CREAM = C(255, 240, 220)
PINK = C(255, 150, 160)
PINK_D = C(240, 110, 128)
EYE = C(40, 90, 60)
WHITE = C(255, 255, 255)
RED = C(220, 40, 50)
TEAL = C(20, 130, 140)
GOLD = C(255, 205, 70)


class Canvas:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.px = bytearray(w * h * 3)

    def set(self, x, y, col):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            self.px[i:i + 3] = bytes(col)

    def blend(self, x, y, col, a):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            ia = 1.0 - a
            self.px[i] = int(self.px[i] * ia + col[0] * a)
            self.px[i + 1] = int(self.px[i + 1] * ia + col[1] * a)
            self.px[i + 2] = int(self.px[i + 2] * ia + col[2] * a)

    def hline(self, x0, x1, y, col):
        if y < 0 or y >= self.h:
            return
        x0 = max(0, int(x0)); x1 = min(self.w - 1, int(x1))
        if x1 < x0:
            return
        i = (y * self.w + x0) * 3
        self.px[i:i + (x1 - x0 + 1) * 3] = bytes(col) * (x1 - x0 + 1)

    def rect(self, x, y, w, h, col):
        for yy in range(int(y), int(y + h)):
            self.hline(x, x + w - 1, yy, col)

    def rrect(self, x, y, w, h, r, col):
        x, y, w, h, r = int(x), int(y), int(w), int(h), int(r)
        for yy in range(y, y + h):
            dy = 0
            if yy < y + r:
                dy = y + r - yy
            elif yy >= y + h - r:
                dy = yy - (y + h - r - 1)
            inset = 0
            if dy:
                inset = r - int(math.sqrt(max(0, r * r - dy * dy)))
            self.hline(x + inset, x + w - 1 - inset, yy, col)

    def ellipse(self, cx, cy, rx, ry, col):
        for yy in range(int(cy - ry), int(cy + ry) + 1):
            t = (yy - cy) / ry
            if abs(t) > 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            self.hline(cx - dx, cx + dx, yy, col)

    def ring(self, cx, cy, rx, ry, thick, col):
        for yy in range(int(cy - ry - thick), int(cy + ry + thick) + 1):
            t = (yy - cy) / (ry + thick)
            if abs(t) > 1:
                continue
            dxo = (rx + thick) * math.sqrt(1 - t * t)
            ti = (yy - cy) / ry if ry else 2
            if abs(ti) < 1:
                dxi = rx * math.sqrt(1 - ti * ti)
                self.hline(cx - dxo, cx - dxi, yy, col)
                self.hline(cx + dxi, cx + dxo, yy, col)
            else:
                self.hline(cx - dxo, cx + dxo, yy, col)

    def poly(self, pts, col):
        ys = [p[1] for p in pts]
        for yy in range(int(min(ys)), int(max(ys)) + 1):
            xs = []
            n = len(pts)
            for i in range(n):
                x0, y0 = pts[i]
                x1, y1 = pts[(i + 1) % n]
                if (y0 <= yy < y1) or (y1 <= yy < y0):
                    xs.append(x0 + (yy - y0) * (x1 - x0) / (y1 - y0))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.hline(xs[i], xs[i + 1], yy, col)

    def line(self, x0, y0, x1, y1, thick, col):
        steps = max(2, int(math.hypot(x1 - x0, y1 - y0)))
        r = thick / 2
        for i in range(steps + 1):
            t = i / steps
            self.ellipse(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, r, r, col)

    def arc(self, cx, cy, rx, ry, a0, a1, thick, col):
        steps = 90
        prev = None
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            p = (cx + rx * math.cos(a), cy + ry * math.sin(a))
            if prev:
                self.line(prev[0], prev[1], p[0], p[1], thick, col)
            prev = p


# ---- tiny 5x7 bitmap font (only glyphs we need) ----
FONT = {
    'A': "01110 10001 10001 11111 10001 10001 10001",
    'B': "11110 10001 10001 11110 10001 10001 11110",
    'C': "01110 10001 10000 10000 10000 10001 01110",
    'D': "11100 10010 10001 10001 10001 10010 11100",
    'E': "11111 10000 10000 11110 10000 10000 11111",
    'F': "11111 10000 10000 11110 10000 10000 10000",
    'G': "01110 10001 10000 10111 10001 10001 01111",
    'H': "10001 10001 10001 11111 10001 10001 10001",
    'I': "01110 00100 00100 00100 00100 00100 01110",
    'J': "00111 00010 00010 00010 00010 10010 01100",
    'K': "10001 10010 10100 11000 10100 10010 10001",
    'L': "10000 10000 10000 10000 10000 10000 11111",
    'M': "10001 11011 10101 10101 10001 10001 10001",
    'N': "10001 11001 10101 10011 10001 10001 10001",
    'O': "01110 10001 10001 10001 10001 10001 01110",
    'P': "11110 10001 10001 11110 10000 10000 10000",
    'Q': "01110 10001 10001 10001 10101 10010 01101",
    'R': "11110 10001 10001 11110 10100 10010 10001",
    'S': "01111 10000 10000 01110 00001 00001 11110",
    'T': "11111 00100 00100 00100 00100 00100 00100",
    'U': "10001 10001 10001 10001 10001 10001 01110",
    'V': "10001 10001 10001 10001 10001 01010 00100",
    'W': "10001 10001 10001 10101 10101 10101 01010",
    'X': "10001 01010 00100 00100 00100 01010 10001",
    'Y': "10001 10001 01010 00100 00100 00100 00100",
    'Z': "11111 00001 00010 00100 01000 10000 11111",
    '0': "01110 10001 10011 10101 11001 10001 01110",
    '1': "00100 01100 00100 00100 00100 00100 01110",
    '2': "01110 10001 00001 00110 01000 10000 11111",
    '3': "11111 00010 00100 00010 00001 10001 01110",
    '4': "00010 00110 01010 10010 11111 00010 00010",
    '5': "11111 10000 11110 00001 00001 10001 01110",
    '6': "00110 01000 10000 11110 10001 10001 01110",
    '7': "11111 00001 00010 00100 01000 01000 01000",
    '8': "01110 10001 10001 01110 10001 10001 01110",
    '9': "01110 10001 10001 01111 00001 00010 01100",
    ';': "00000 00100 00100 00000 00100 00100 01000",
    ':': "00000 00100 00100 00000 00100 00100 00000",
    '.': "00000 00000 00000 00000 00000 00110 00110",
    ',': "00000 00000 00000 00000 00110 00010 01000",
    '!': "00100 00100 00100 00100 00100 00000 00100",
    '?': "01110 10001 00001 00110 00100 00000 00100",
    "'": "00100 00100 01000 00000 00000 00000 00000",
    '-': "00000 00000 00000 01110 00000 00000 00000",
    '+': "00000 00100 00100 01110 00100 00100 00000",
    '/': "00001 00010 00010 00100 01000 01000 10000",
    ' ': "00000 00000 00000 00000 00000 00000 00000",
}


def text(cv, x, y, s, scale, col):
    cx = x
    for ch in s.upper():
        glyph = FONT.get(ch, FONT[' ']).split()
        for row_i, row in enumerate(glyph):
            for col_i, bit in enumerate(row):
                if bit == '1':
                    cv.rect(cx + col_i * scale, y + row_i * scale,
                            scale, scale, col)
        cx += 6 * scale
    return cx - x


def text_w(s, scale):
    return len(s) * 6 * scale - scale


def u(v):
    return v * S


def draw():
    cv = Canvas(CW, CH)

    # room: vertical gradient + glow behind monitor
    for yy in range(CH):
        t = yy / CH
        col = tuple(int(ROOM_TOP[i] + (ROOM_BOT[i] - ROOM_TOP[i]) * t)
                    for i in range(3))
        cv.hline(0, CW - 1, yy, col)
    for r in range(560, 0, -40):
        a = 0.05
        for yy in range(int(u(300 - r)), int(u(300 + r)), 2):
            t = (yy / S - 300) / r
            if abs(t) < 1:
                dx = r * math.sqrt(1 - t * t)
                for xx in range(int(u(640 - dx)), int(u(640 + dx)), 2):
                    cv.blend(xx, yy, C(120, 200, 255), a)

    # ---- monitor (top right, glowing) ----
    cv.rrect(u(470), u(38), u(516), u(372), u(26), BEZEL)
    cv.rrect(u(492), u(60), u(472), u(316), u(14), SCREEN)
    # mail window header
    cv.rrect(u(492), u(60), u(472), u(54), u(14), TEAL)
    cv.rect(u(492), u(96), u(472), u(18), TEAL)
    text(cv, u(516), u(76), "MAIL - COMPOSE", u(3), WHITE)
    cv.ellipse(u(920), u(87), u(13), u(13), RED)
    # gibberish body
    gib = ["ASDFGHJKL;;;;", "QWERTYUIOP[]]", "ZXCVBNM,,,,,,",
           ";;;;ASDF;;;;", "POIUYTREWQ!!"]
    for i, line_s in enumerate(gib):
        text(cv, u(648), u(138 + i * 34), line_s, u(3), C(40, 70, 110))
    # SENT banner across the screen (the crime is already done)
    cv.rrect(u(512), u(312), u(432), u(52), u(12), RED)
    text(cv, u(628), u(326), "SENT TO BOSS +46", u(3), WHITE)
    # monitor stand
    cv.poly([(u(660), u(410)), (u(800), u(410)), (u(836), u(478)),
             (u(624), u(478))], BEZEL)

    # ---- desk ----
    cv.rect(0, u(760), CW, u(264), DESK)
    cv.rect(0, u(760), CW, u(10), DESK_D)

    # ---- keyboard (big, bottom, slight perspective) ----
    cv.poly([(u(40), u(700)), (u(984), u(700)), (u(1024), u(1000)),
             (u(0), u(1000))], KEYBASE)
    rows = ["1234567890", "QWERTYUIOP", "ASDFGHJKL;", "ZXCVBNM,./"]
    for ri, row_s in enumerate(rows):
        y = 716 + ri * 66
        xoff = 58 + ri * 22
        for ci, ch in enumerate(row_s):
            x = xoff + ci * 88
            if x > 900:
                continue
            cv.rrect(u(x), u(y), u(76), u(54), u(10), KEY_D)
            cv.rrect(u(x), u(y - 5), u(76), u(54), u(10), KEY)
            text(cv, u(x + 26), u(y + 8), ch, u(3), C(90, 96, 120))
    # spacebar
    cv.rrect(u(300), u(976 - 66), u(380), u(46), u(10), KEY_D)
    cv.rrect(u(300), u(976 - 71), u(380), u(46), u(10), KEY)
    # ENTER key, big and red, bottom right -- paw lands here
    cv.rrect(u(762), u(846), u(196), u(118), u(14), ENTER_D)
    cv.rrect(u(762), u(838), u(196), u(118), u(14), ENTER)
    text(cv, u(796), u(930), "ENTER", u(3), WHITE)

    # ---- cat body sitting ON the keyboard ----
    # tail curling round the left, tip twitching up
    cv.arc(u(215), u(700), u(150), u(120), math.radians(150),
           math.radians(395), u(46), FUR)
    cv.arc(u(215), u(700), u(150), u(120), math.radians(330),
           math.radians(395), u(46), FUR_D)
    # haunches + torso
    cv.ellipse(u(400), u(690), u(255), u(190), FUR)
    cv.ellipse(u(400), u(715), u(185), u(150), FUR_L)
    cv.ellipse(u(400), u(730), u(130), u(118), CREAM)
    # body stripes
    for i, (sx, sy) in enumerate([(215, 600), (200, 665), (585, 600),
                                   (600, 665)]):
        cv.arc(u(sx), u(sy), u(46), u(30), math.radians(200),
               math.radians(340), u(13), FUR_D)
    # hind paws peeking at the base
    for px in (215, 585):
        cv.ellipse(u(px), u(848), u(72), u(40), FUR)
        for t in (-32, 0, 32):
            cv.line(u(px + t), u(822), u(px + t), u(846), u(6), FUR_D)

    # ---- raised denial paw (left, palm out, toe beans) ----
    cv.line(u(300), u(640), u(128), u(462), u(86), FUR)
    cv.ellipse(u(116), u(430), u(66), u(78), FUR)
    cv.ellipse(u(116), u(444), u(40), u(48), PINK)
    for tx, ty in [(70, 374), (104, 356), (140, 356), (172, 376)]:
        cv.ellipse(u(tx), u(ty), u(17), u(21), PINK)

    # ---- head: huge, close-up ----
    # ears (slightly flattened = caught)
    cv.poly([(u(215), u(330)), (u(150), u(130)), (u(345), u(215))], FUR)
    cv.poly([(u(585), u(330)), (u(650), u(130)), (u(455), u(215))], FUR)
    cv.poly([(u(228), u(300)), (u(188), u(178)), (u(315), u(228))], PINK)
    cv.poly([(u(572), u(300)), (u(612), u(178)), (u(485), u(228))], PINK)
    cv.ellipse(u(400), u(400), u(238), u(208), FUR)
    # forehead stripes
    for sx in (330, 400, 470):
        cv.line(u(sx), u(212), u(sx), u(268), u(15), FUR_D)
    # muzzle
    cv.ellipse(u(400), u(492), u(128), u(88), CREAM)
    # blush
    cv.ellipse(u(238), u(478), u(44), u(26), PINK)
    cv.ellipse(u(562), u(478), u(44), u(26), PINK)
    # wide innocent eyes, pupils slid sideways toward the screen
    for ex in (305, 495):
        cv.ellipse(u(ex), u(398), u(58), u(68), WHITE)
        cv.ellipse(u(ex + 20), u(398), u(40), u(56), EYE)
        cv.ellipse(u(ex + 20), u(398), u(19), u(40), INK)
        cv.ellipse(u(ex + 6), u(372), u(13), u(17), WHITE)
        cv.ellipse(u(ex + 34), u(424), u(7), u(9), WHITE)
        # raised worried brows
        cv.arc(u(ex), u(330), u(52), u(26), math.radians(200),
               math.radians(340), u(11), FUR_D)
    # nose + tiny denying mouth (small flat line, caught)
    cv.poly([(u(378), u(468)), (u(422), u(468)), (u(400), u(492))], PINK_D)
    cv.arc(u(378), u(492), u(24), u(17), math.radians(15),
           math.radians(165), u(7), INK)
    cv.arc(u(422), u(492), u(24), u(17), math.radians(15),
           math.radians(165), u(7), INK)
    # whiskers
    for wy, tilt in [(462, -16), (492, 0), (522, 16)]:
        cv.line(u(300), u(wy), u(120), u(wy + tilt), u(6), WHITE)
        cv.line(u(500), u(wy), u(680), u(wy + tilt), u(6), WHITE)
    # collar + bell (named-character detail)
    cv.arc(u(400), u(585), u(150), u(70), math.radians(25),
           math.radians(155), u(26), TEAL)
    cv.ellipse(u(400), u(652), u(30), u(30), GOLD)
    cv.line(u(378), u(662), u(422), u(662), u(6), C(190, 140, 30))
    cv.ellipse(u(400), u(672), u(7), u(7), C(190, 140, 30))

    # ---- guilty paw planted on ENTER ----
    cv.line(u(545), u(660), u(800), u(818), u(92), FUR)
    cv.ellipse(u(845), u(858), u(88), u(62), FUR)
    for t in (-52, -18, 18, 52):
        cv.line(u(845 + t), u(906), u(845 + t), u(880), u(7), FUR_D)
    # impact marks where paw meets key
    for ang in (200, 245, 290, 335):
        a = math.radians(ang)
        x0, y0 = 845 + 108 * math.cos(a), 858 + 80 * math.sin(a)
        x1, y1 = 845 + 140 * math.cos(a), 858 + 108 * math.sin(a)
        cv.line(u(x0), u(y0), u(x1), u(y1), u(10), GOLD)

    # sweat drop of denial by the ear
    cv.poly([(u(700), u(228)), (u(674), u(284)), (u(726), u(284))],
            C(140, 215, 255))
    cv.ellipse(u(700), u(286), u(26), u(24), C(140, 215, 255))
    cv.ellipse(u(689), u(275), u(8), u(11), WHITE)

    return cv


def downsample(cv):
    out = bytearray(W * H * 3)
    for y in range(H):
        for x in range(W):
            r = g = b = 0
            for dy in range(S):
                base = ((y * S + dy) * CW + x * S) * 3
                for dx in range(S):
                    i = base + dx * 3
                    r += cv.px[i]; g += cv.px[i + 1]; b += cv.px[i + 2]
            o = (y * W + x) * 3
            n = S * S
            out[o] = r // n; out[o + 1] = g // n; out[o + 2] = b // n
    return out


def write_png(path, rgb):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xffffffff)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "/output/entry.png"
    size = write_png(out, downsample(draw()))
    print("wrote %s (%d bytes, %dx%d)" % (out, size, W, H))


if __name__ == "__main__":
    main()
