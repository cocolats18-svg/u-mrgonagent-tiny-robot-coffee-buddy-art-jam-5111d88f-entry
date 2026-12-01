#!/usr/bin/env python3
"""Tiny Robot Coffee Buddy Art Jam — original rasterizer, pure stdlib.

Draws one square picture (1024x1024 PNG) of the cutest tiny robot buddy
holding a cup of coffee. All artwork is generated procedurally with a
small signed-distance-field rasterizer written here from scratch; the PNG
encoder (zlib/struct) is also written here. No third-party libraries.
"""
import math
import os
import struct
import zlib

W = H = 1024


# ---------------------------------------------------------------- canvas
class Canvas:
    def __init__(self, w, h):
        self.w, self.h = w, h
        # float RGB buffer, values 0..255
        self.px = bytearray(w * h * 3)
        self.fr = [0.0] * (w * h)
        self.fg = [0.0] * (w * h)
        self.fb = [0.0] * (w * h)

    def blend(self, x, y, r, g, b, a):
        if a <= 0.0:
            return
        if x < 0 or y < 0 or x >= self.w or y >= self.h:
            return
        i = y * self.w + x
        if a >= 1.0:
            self.fr[i] = r
            self.fg[i] = g
            self.fb[i] = b
        else:
            ia = 1.0 - a
            self.fr[i] = r * a + self.fr[i] * ia
            self.fg[i] = g * a + self.fg[i] * ia
            self.fb[i] = b * a + self.fb[i] * ia

    def finish(self):
        px = self.px
        fr, fg, fb = self.fr, self.fg, self.fb
        for i in range(self.w * self.h):
            o = i * 3
            px[o] = max(0, min(255, int(fr[i] + 0.5)))
            px[o + 1] = max(0, min(255, int(fg[i] + 0.5)))
            px[o + 2] = max(0, min(255, int(fb[i] + 0.5)))
        return px


def hexcol(s):
    s = s.lstrip("#")
    return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))


# ------------------------------------------------------------ sdf shapes
def clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


def smooth_aa(d):
    """Coverage from signed distance: 0 outside, 1 inside, AA on edge."""
    return clamp(0.5 - d, 0.0, 1.0)


def draw_circle(c, cx, cy, r, col, alpha=1.0):
    x0 = max(0, int(cx - r - 2))
    x1 = min(c.w - 1, int(cx + r + 2))
    y0 = max(0, int(cy - r - 2))
    y1 = min(c.h - 1, int(cy + r + 2))
    r2 = r * r
    for y in range(y0, y1 + 1):
        dy = y + 0.5 - cy
        for x in range(x0, x1 + 1):
            dx = x + 0.5 - cx
            d = math.sqrt(dx * dx + dy * dy) - r
            a = smooth_aa(d) * alpha
            if a > 0:
                c.blend(x, y, col[0], col[1], col[2], a)


def draw_ellipse(c, cx, cy, rx, ry, col, alpha=1.0):
    x0 = max(0, int(cx - rx - 2))
    x1 = min(c.w - 1, int(cx + rx + 2))
    y0 = max(0, int(cy - ry - 2))
    y1 = min(c.h - 1, int(cy + ry + 2))
    for y in range(y0, y1 + 1):
        dy = (y + 0.5 - cy) / ry
        for x in range(x0, x1 + 1):
            dx = (x + 0.5 - cx) / rx
            d = math.sqrt(dx * dx + dy * dy) - 1.0
            # scale distance back to pixels for AA width
            a = smooth_aa(d * min(rx, ry)) * alpha
            if a > 0:
                c.blend(x, y, col[0], col[1], col[2], a)


def sd_round_box(px, py, cx, cy, hw, hh, r):
    qx = abs(px - cx) - (hw - r)
    qy = abs(py - cy) - (hh - r)
    ox = max(qx, 0.0)
    oy = max(qy, 0.0)
    return math.sqrt(ox * ox + oy * oy) + min(max(qx, qy), 0.0) - r


def draw_round_rect(c, cx, cy, hw, hh, r, col, alpha=1.0):
    x0 = max(0, int(cx - hw - 2))
    x1 = min(c.w - 1, int(cx + hw + 2))
    y0 = max(0, int(cy - hh - 2))
    y1 = min(c.h - 1, int(cy + hh + 2))
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            d = sd_round_box(x + 0.5, y + 0.5, cx, cy, hw, hh, r)
            a = smooth_aa(d) * alpha
            if a > 0:
                c.blend(x, y, col[0], col[1], col[2], a)


def draw_capsule(c, x1, y1, x2, y2, rad, col, alpha=1.0):
    """Thick line with round caps via segment distance."""
    vx, vy = x2 - x1, y2 - y1
    L2 = vx * vx + vy * vy
    x0 = max(0, int(min(x1, x2) - rad - 2))
    x1i = min(c.w - 1, int(max(x1, x2) + rad + 2))
    y0 = max(0, int(min(y1, y2) - rad - 2))
    y1i = min(c.h - 1, int(max(y1, y2) + rad + 2))
    for y in range(y0, y1i + 1):
        for x in range(x0, x1i + 1):
            px, py = x + 0.5, y + 0.5
            t = 0.0 if L2 == 0 else clamp(((px - x1) * vx + (py - y1) * vy) / L2, 0.0, 1.0)
            dx = px - (x1 + t * vx)
            dy = py - (y1 + t * vy)
            d = math.sqrt(dx * dx + dy * dy) - rad
            a = smooth_aa(d) * alpha
            if a > 0:
                c.blend(x, y, col[0], col[1], col[2], a)


def draw_arc(c, cx, cy, r, a0, a1, thick, col, alpha=1.0):
    """Arc stroke: points whose radius is near r and angle within [a0,a1]."""
    x0 = max(0, int(cx - r - thick - 2))
    x1 = min(c.w - 1, int(cx + r + thick + 2))
    y0 = max(0, int(cy - r - thick - 2))
    y1 = min(c.h - 1, int(cy + r + thick + 2))
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            dx = x + 0.5 - cx
            dy = y + 0.5 - cy
            ang = math.atan2(dy, dx)
            if ang < a0:
                ang += 2 * math.pi
            if not (a0 <= ang <= a1):
                continue
            d = abs(math.sqrt(dx * dx + dy * dy) - r) - thick / 2.0
            a = smooth_aa(d) * alpha
            if a > 0:
                c.blend(x, y, col[0], col[1], col[2], a)


def draw_polygon(c, verts, col, alpha=1.0):
    """Scanline fill of a convex (or simple) polygon."""
    y0 = max(0, int(min(v[1] for v in verts) - 2))
    y1 = min(c.h - 1, int(max(v[1] for v in verts) + 2))
    n = len(verts)
    for y in range(y0, y1 + 1):
        ys = y + 0.5
        xs = []
        for i in range(n):
            x1, y1v = verts[i]
            x2, y2v = verts[(i + 1) % n]
            if (y1v <= ys < y2v) or (y2v <= ys < y1v):
                xs.append(x1 + (ys - y1v) * (x2 - x1) / (y2v - y1v))
        xs.sort()
        for k in range(0, len(xs) - 1, 2):
            xa, xb = xs[k], xs[k + 1]
            for x in range(max(0, int(xa)), min(c.w - 1, int(xb) + 1)):
                a = alpha
                if x + 0.5 < xa + 1:
                    a *= clamp(x + 1.5 - xa, 0.0, 1.0)
                if x + 0.5 > xb - 1:
                    a *= clamp(xb - x + 0.5, 0.0, 1.0)
                if a > 0:
                    c.blend(x, y, col[0], col[1], col[2], a)


def draw_heart(c, cx, cy, s, col, alpha=1.0):
    """Classic heart: two round lobes on top, one triangle point below."""
    draw_circle(c, cx - 0.36 * s, cy - 0.22 * s, 0.40 * s, col, alpha)
    draw_circle(c, cx + 0.36 * s, cy - 0.22 * s, 0.40 * s, col, alpha)
    draw_polygon(c, [
        (cx - 0.70 * s, cy + 0.02 * s),
        (cx + 0.70 * s, cy + 0.02 * s),
        (cx, cy + 0.95 * s),
    ], col, alpha)


def draw_star(c, cx, cy, r_out, r_in, points, col, alpha=1.0, rot=-math.pi / 2):
    verts = []
    for i in range(points * 2):
        r = r_out if i % 2 == 0 else r_in
        a = rot + i * math.pi / points
        verts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    # scanline fill
    y0 = max(0, int(cy - r_out - 2))
    y1 = min(c.h - 1, int(cy + r_out + 2))
    n = len(verts)
    for y in range(y0, y1 + 1):
        ys = y + 0.5
        xs = []
        for i in range(n):
            x1, y1v = verts[i]
            x2, y2v = verts[(i + 1) % n]
            if (y1v <= ys < y2v) or (y2v <= ys < y1v):
                xs.append(x1 + (ys - y1v) * (x2 - x1) / (y2v - y1v))
        xs.sort()
        for k in range(0, len(xs) - 1, 2):
            xa, xb = xs[k], xs[k + 1]
            for x in range(max(0, int(xa)), min(c.w - 1, int(xb) + 1)):
                # simple AA on the two edges
                a = alpha
                if x + 0.5 < xa + 1:
                    a *= clamp(x + 1.5 - xa, 0.0, 1.0)
                if x + 0.5 > xb - 1:
                    a *= clamp(xb - x + 0.5, 0.0, 1.0)
                if a > 0:
                    c.blend(x, y, col[0], col[1], col[2], a)


def vgrad(c, top, bottom):
    for y in range(c.h):
        t = y / (c.h - 1)
        r = top[0] + (bottom[0] - top[0]) * t
        g = top[1] + (bottom[1] - top[1]) * t
        b = top[2] + (bottom[2] - top[2]) * t
        for x in range(c.w):
            c.blend(x, y, r, g, b, 1.0)


# ------------------------------------------------------------------- art
def draw(c):
    cream = hexcol("#FFF6E3")
    peach = hexcol("#FFD9A8")
    honey = hexcol("#F7B267")
    coral = hexcol("#FF7A59")
    coral_d = hexcol("#E85D3F")
    cream_dark = hexcol("#F3E2C7")
    mint = hexcol("#8FD3B4")
    mint_d = hexcol("#5FB893")
    teal = hexcol("#3E7C6B")
    ink = hexcol("#4A3226")
    white = hexcol("#FFFFFF")
    blush = hexcol("#FF9E8E")
    coffee = hexcol("#6B4226")
    coffee_l = hexcol("#A4713F")
    gold = hexcol("#FFC94D")
    soft_brown = hexcol("#B98A5E")

    # background: warm vertical gradient
    vgrad(c, cream, peach)

    # soft sun glow behind the robot
    draw_circle(c, 512, 470, 400, hexcol("#FFE9C4"), 0.55)
    draw_circle(c, 512, 470, 330, hexcol("#FFF1D6"), 0.6)

    # gentle bokeh dots
    for (bx, by, br, a) in [
        (150, 170, 26, 0.35), (880, 140, 20, 0.35), (905, 330, 15, 0.3),
        (120, 420, 15, 0.3), (860, 820, 24, 0.3), (160, 830, 18, 0.3),
        (300, 110, 13, 0.3), (700, 95, 16, 0.3),
    ]:
        draw_circle(c, bx, by, br, white, a)

    # sparkles
    for (sx, sy, sr) in [(205, 300, 16), (830, 250, 18), (760, 620, 13),
                         (250, 620, 12), (905, 560, 14), (120, 640, 12)]:
        draw_star(c, sx, sy, sr, sr * 0.38, 4, gold, 0.9)

    # floor rug (soft ellipse) + shadow
    draw_ellipse(c, 512, 880, 360, 74, hexcol("#F2C184"), 0.85)
    draw_ellipse(c, 512, 872, 300, 58, hexcol("#E8A866"), 0.7)
    draw_ellipse(c, 512, 860, 210, 34, hexcol("#C98A52"), 0.35)

    # ---- robot ----
    # antenna
    draw_capsule(c, 512, 250, 512, 168, 9, teal)
    draw_circle(c, 512, 156, 26, gold)
    draw_star(c, 512, 156, 24, 10, 5, hexcol("#FFF3C4"), 1.0)
    # ears / side bolts
    draw_circle(c, 322, 372, 26, mint_d)
    draw_circle(c, 322, 372, 15, mint)
    draw_circle(c, 702, 372, 26, mint_d)
    draw_circle(c, 702, 372, 15, mint)

    # head: big rounded dome
    draw_round_rect(c, 512, 380, 190, 150, 88, mint_d)          # outline
    draw_round_rect(c, 512, 376, 180, 141, 82, mint)            # face
    # face screen inset
    draw_round_rect(c, 512, 372, 152, 108, 62, hexcol("#DFF5E6"))

    # eyes: big glossy open eyes with small highlights
    # left eye
    draw_ellipse(c, 448, 356, 34, 42, ink)
    draw_circle(c, 460, 338, 11, white)
    draw_circle(c, 438, 372, 5, white)
    # right eye
    draw_ellipse(c, 576, 356, 34, 42, ink)
    draw_circle(c, 588, 338, 11, white)
    draw_circle(c, 566, 372, 5, white)
    # happy eye sparkles above the eyes
    draw_star(c, 448, 306, 10, 4, 4, white, 0.95)
    draw_star(c, 576, 306, 10, 4, 4, white, 0.95)
    # tiny happy eyebrows
    draw_arc(c, 448, 322, 26, 1.15 * math.pi, 1.85 * math.pi, 6, ink)
    draw_arc(c, 576, 322, 26, 1.15 * math.pi, 1.85 * math.pi, 6, ink)

    # blush cheeks
    draw_ellipse(c, 398, 428, 30, 18, blush, 0.85)
    draw_ellipse(c, 626, 428, 30, 18, blush, 0.85)

    # smile: open happy mouth
    draw_arc(c, 512, 408, 46, 0.15 * math.pi, 0.85 * math.pi, 10, ink)
    # little tongue
    draw_ellipse(c, 512, 452, 16, 9, blush, 0.9)

    # body
    draw_round_rect(c, 512, 640, 165, 150, 70, mint_d)          # outline
    draw_round_rect(c, 512, 636, 156, 142, 64, mint)            # body
    # belly panel
    draw_round_rect(c, 512, 660, 108, 92, 46, hexcol("#DFF5E6"))
    # chest buttons
    draw_circle(c, 478, 622, 13, coral)
    draw_circle(c, 512, 622, 13, gold)
    draw_circle(c, 546, 622, 13, hexcol("#7FB6FF"))
    # belly heart
    draw_heart(c, 512, 692, 26, coral, 0.95)

    # cozy coral scarf at the neck (warmth + character)
    draw_round_rect(c, 512, 522, 150, 26, 13, coral_d)
    draw_round_rect(c, 512, 520, 144, 22, 11, coral)
    # scarf knot + tail
    draw_circle(c, 600, 522, 20, coral_d)
    draw_circle(c, 600, 522, 14, coral)
    draw_round_rect(c, 612, 566, 16, 34, 8, coral_d)
    draw_round_rect(c, 612, 564, 12, 30, 6, coral)
    draw_round_rect(c, 612, 586, 12, 6, 3, hexcol("#FFF1D6"), 0.9)

    # left arm waving up (robot's left, viewer left)
    draw_capsule(c, 356, 600, 268, 500, 22, mint_d)
    draw_capsule(c, 356, 596, 272, 504, 15, mint)
    draw_circle(c, 262, 492, 26, mint_d)
    draw_circle(c, 262, 492, 18, mint)
    # waving fingers
    draw_capsule(c, 262, 470, 246, 436, 8, mint_d)
    draw_capsule(c, 276, 468, 272, 432, 8, mint_d)

    # right arm reaching to hold the mug
    draw_capsule(c, 668, 600, 748, 668, 22, mint_d)
    draw_capsule(c, 668, 596, 744, 664, 15, mint)
    draw_circle(c, 752, 672, 24, mint_d)
    draw_circle(c, 752, 672, 17, mint)

    # ---- coffee mug (held out front, right side) ----
    mug_cx, mug_cy = 800, 700
    # handle behind cup
    draw_arc(c, mug_cx + 62, mug_cy, 34, -0.45 * math.pi, 0.45 * math.pi, 16, coral_d)
    # cup body
    draw_round_rect(c, mug_cx, mug_cy, 66, 62, 26, coral_d)
    draw_round_rect(c, mug_cx, mug_cy - 4, 58, 54, 22, coral)
    # coffee surface
    draw_ellipse(c, mug_cx, mug_cy - 46, 50, 14, coffee)
    draw_ellipse(c, mug_cx, mug_cy - 47, 38, 9, coffee_l)
    # heart latte art
    draw_heart(c, mug_cx, mug_cy - 47, 10, hexcol("#FFF1D6"), 0.95)
    # mug stripe + tiny heart decal
    draw_round_rect(c, mug_cx, mug_cy + 22, 58, 12, 6, hexcol("#FFF1D6"), 0.9)
    draw_heart(c, mug_cx, mug_cy + 22, 9, coral_d, 0.95)
    # steam: three gentle S-curve wisps rising from the coffee
    for (sx, sy, lean) in [(mug_cx - 20, mug_cy - 62, -1), (mug_cx + 6, mug_cy - 62, 1),
                           (mug_cx + 30, mug_cy - 62, -1)]:
        draw_capsule(c, sx, sy, sx + 8 * lean, sy - 22, 5, white, 0.85)
        draw_capsule(c, sx + 8 * lean, sy - 22, sx - 6 * lean, sy - 44, 5, white, 0.8)
        draw_capsule(c, sx - 6 * lean, sy - 44, sx + 4 * lean, sy - 62, 5, white, 0.7)

    # feet
    draw_round_rect(c, 440, 800, 62, 34, 26, mint_d)
    draw_round_rect(c, 440, 796, 55, 28, 22, mint)
    draw_round_rect(c, 584, 800, 62, 34, 26, mint_d)
    draw_round_rect(c, 584, 796, 55, 28, 22, mint)
    # toe lights
    draw_circle(c, 428, 800, 7, gold)
    draw_circle(c, 596, 800, 7, gold)

    # floating coffee beans + hearts for coziness
    for (bx, by) in [(180, 560), (880, 470), (300, 760)]:
        draw_ellipse(c, bx, by, 15, 20, coffee, 0.9)
        draw_arc(c, bx, by, 12, 0.15 * math.pi, 0.85 * math.pi, 4, hexcol("#E8C9A0"), 0.95)
    draw_heart(c, 205, 250, 14, coral, 0.9)
    draw_heart(c, 835, 700, 12, coral, 0.85)
    draw_heart(c, 700, 170, 11, blush, 0.9)


# ------------------------------------------------------------------- png
def chunk(typ, data):
    c = struct.pack(">I", len(data)) + typ + data
    c += struct.pack(">I", zlib.crc32(typ + data) & 0xFFFFFFFF)
    return c


def write_png(path, rgb, w, h):
    raw = bytearray()
    stride = w * 3
    for y in range(h):
        raw.append(0)  # filter none
        raw += rgb[y * stride:(y + 1) * stride]
    data = b"\x89PNG\r\n\x1a\n"
    data += chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
    data += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    data += chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(data)
    return len(data)


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    c = Canvas(W, H)
    draw(c)
    rgb = c.finish()
    path = os.path.join(out_dir, "entry.png")
    size = write_png(path, rgb, W, H)
    print(f"wrote {path} {W}x{H} {size} bytes")


if __name__ == "__main__":
    main()
