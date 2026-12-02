"""Croquis en planta de la torre Summit: calles, terreno, grúas y líneas de viento según la dirección del día."""
import math
from PIL import Image, ImageDraw, ImageFont

from pathlib import Path
F = str(Path(__file__).resolve().parent / "fonts" / "Inter-{}.otf")
def f(w, s): return ImageFont.truetype(F.format(w), s)

BG = (242, 242, 238); INK = (30, 32, 36); MUTED = (105, 110, 118)
SS = 2

# ---- Geometría (coordenadas de la planta del modelo, norte arriba) ----
TERRENO = [(225, 52), (631, 144), (657, 209), (672, 470), (205, 484), (176, 430)]
def _m(p):  # coords del plan de llenado -> planta del modelo (norte arriba)
    return (252 + (p[1] - 91) / 741 * 320, 135 + (838 - p[0]) / 737 * 318)
# viga volada: la cara interna de la "L" va recta de A a B y de B a C
_A, _B, _C = (398.8, 159.2), (413.1, 283.4), (570.7, 308.9)
VIGA = [_A, _B, _C, (_C[0], _C[1] + 15), (_B[0] - 15, _B[1] + 15), (_A[0] - 15, _A[1])]
SECTORES = []


def cargar_sectores(contornos):
    """contornos: los polígonos S1-S3 del plan de llenado (DATA.sl)."""
    SECTORES[:] = [[_m(p) for p in poly] for poly in contornos] + [VIGA]


GRUAS = {"Grúa 1": (587, 345), "Grúa 2": (235, 260)}
CALLES = [  # nombre, eje (p0, p1), ancho
    ("Av. Chiverta (Ruta 10)", ((-200, 528), (1100, 503)), 46),
    ("Av. Francisco Salazar", ((690, -300), (726, 503)), 40),
    ("Bvar. Artigas", ((250, -300), (138, 528)), 46),
]
ROTONDA = ((726, 520), 38)

ESC = 1.3
W, H = 1000, 1000
OX, OY = W / 2 - 424 * ESC, 125 + (H - 125) / 2 - 290 * ESC
def T(p): return ((OX + p[0] * ESC) * SS, (OY + p[1] * ESC) * SS)


def centroide(poly):
    A = cx = cy = 0
    for (x0, y0), (x1, y1) in zip(poly, poly[1:] + poly[:1]):
        c = x0 * y1 - x1 * y0; A += c; cx += (x0 + x1) * c; cy += (y0 + y1) * c
    return cx / (3 * A), cy / (3 * A), A / 2


def texto_rotado(img, s, centro, ang, fnt, fill, halo=True):
    tw = int(fnt.getlength(s)) + 20; th = fnt.size + 24
    t = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
    ImageDraw.Draw(t).text((10, 6), s, font=fnt, fill=fill, stroke_width=5 if halo else 0, stroke_fill=BG + (255,))
    if ang > 90: ang -= 180
    if ang < -90: ang += 180
    t = t.rotate(-ang, expand=True, resample=Image.BICUBIC)
    img.alpha_composite(t, (int(centro[0] - t.width / 2), int(centro[1] - t.height / 2)))


def croquis(dir_from, col, titulo, sub):
    img = Image.new("RGBA", (W * SS, H * SS), BG + (255,))
    d = ImageDraw.Draw(img)

    # calles
    for nom, (p0, p1), ancho in CALLES:
        d.line([T(p0), T(p1)], fill=(214, 214, 210), width=int(ancho * ESC * SS))
    for nom, (p0, p1), ancho in CALLES:
        a, b = T(p0), T(p1); L = math.dist(a, b); n = int(L / (28 * SS))
        for i in range(0, n, 2):
            t0, t1 = i / n, (i + 1) / n
            d.line([(a[0] + (b[0] - a[0]) * t0, a[1] + (b[1] - a[1]) * t0),
                    (a[0] + (b[0] - a[0]) * t1, a[1] + (b[1] - a[1]) * t1)], fill=(255, 255, 255), width=3 * SS)
    (rx, ry), rr = ROTONDA
    c = T((rx, ry)); r = rr * ESC * SS
    d.ellipse([c[0] - r, c[1] - r, c[0] + r, c[1] + r], fill=(205, 222, 196), outline=(214, 214, 210), width=int(18 * SS))

    # terreno / basamento
    d.polygon([T(p) for p in TERRENO], fill=(226, 226, 222), outline=(160, 160, 156))
    d.line([T(p) for p in TERRENO + TERRENO[:1]], fill=(150, 150, 146), width=3 * SS)

    # líneas de viento (flujo alrededor de la torre)
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0)); dl = ImageDraw.Draw(lay)
    gx, gy = (252 + 572) / 2, (135 + 453) / 2
    cxs, cys = T((gx, gy))
    a = 150 * ESC * SS
    t = math.radians(dir_from + 180)
    ex, ey = math.sin(t), -math.cos(t); nx_, ny_ = -ey, ex
    def scr(xp, yp): return (cxs + ex * xp + nx_ * yp, cys + ey * xp + ny_ * yp)
    def vel(x, y):
        r2 = x * x + y * y; r4 = r2 * r2
        return 1 - a * a * (x * x - y * y) / r4, -2 * a * a * x * y / r4
    R = 760 * SS
    for k in range(-10, 11):
        x, y = -R, k * 44 * SS + (0.5 if k == 0 else 0)
        pts, spd = [], []
        for _ in range(6000):
            if x * x + y * y < (a * 1.02) ** 2: break
            u, v = vel(x, y); s = math.hypot(u, v)
            pts.append((x, y)); spd.append(s)
            x += u / s * 3 * SS; y += v / s * 3 * SS
            if x > R: break
        out = []
        for (x, y) in pts:
            if x > 0 and abs(y) < a * 1.6:
                y += 12 * SS * min(1, x / a) * (1 - abs(y) / (a * 1.6)) * math.sin(x / (22 * SS) + k)
            out.append(scr(x, y))
        for i in range(len(out) - 1):
            s = spd[i]
            al = int(80 + 150 * min(1, max(0, (s - 0.6) / 1.2)))
            w = int((2.5 + 3 * min(1, max(0, (s - 0.8) / 1.0))) * SS)
            dl.line([out[i], out[i + 1]], fill=col + (al,), width=w)
        for j in range(60, len(out) - 5, 95):
            (x1, y1), (x2, y2) = out[j - 3], out[j + 3]
            dx, dy = x2 - x1, y2 - y1; L = math.hypot(dx, dy) or 1; dx, dy = dx / L, dy / L
            s_ = 9 * SS
            dl.polygon([(x2 + dx * s_, y2 + dy * s_), (x2 - dx * s_ - dy * s_ * .7, y2 - dy * s_ + dx * s_ * .7),
                        (x2 - dx * s_ + dy * s_ * .7, y2 - dy * s_ - dx * s_ * .7)], fill=col + (210,))
    for (xw, yw, r) in [(a * 1.5, a * .45, 24), (a * 1.5, -a * .45, 24), (a * 2.4, a * .1, 18)]:
        sx, sy = scr(xw, yw); r *= SS
        dl.arc([sx - r, sy - r, sx + r, sy + r], 20, 300, fill=col + (160,), width=4 * SS)
    img.alpha_composite(lay)
    d = ImageDraw.Draw(img)

    # silueta de la torre (los 3 sectores del plan de llenado)
    for sec in SECTORES:
        d.polygon([T(p) for p in sec], fill=(92, 98, 104))
    for sec in SECTORES:
        d.line([T(p) for p in sec + sec[:1]], fill=(92, 98, 104), width=8 * SS, joint="curve")
    def dentro(pt, poly):
        x, y = pt; c = False
        for (x0, y0), (x1, y1) in zip(poly, poly[1:] + poly[:1]):
            if (y0 > y) != (y1 > y) and x < x0 + (y - y0) * (x1 - x0) / (y1 - y0): c = not c
        return c
    wx, wy = math.sin(math.radians(dir_from)), -math.cos(math.radians(dir_from))
    for sec in SECTORES:
        for p0, p1 in zip(sec, sec[1:] + sec[:1]):
            dx, dy = p1[0] - p0[0], p1[1] - p0[1]; L = math.hypot(dx, dy)
            if L < 1: continue
            mx, my = (p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2
            nxo, nyo = dy / L, -dx / L
            if dentro((mx + nxo * 2, my + nyo * 2), sec): nxo, nyo = -nxo, -nyo
            if any(dentro((mx + nxo * 3, my + nyo * 3), o) for o in SECTORES): continue   # borde interno
            if nxo * wx + nyo * wy > 0.35:
                d.line([T(p0), T(p1)], fill=col, width=9 * SS)
    texto_rotado(img, "TORRE", T((gx, gy)), 0, f("Bold", 30 * SS), (255, 255, 255, 235), halo=False)

    # nombres de calles
    for nom, (p0, p1), ancho in CALLES:
        a0, a1 = T(p0), T(p1)
        ang = math.degrees(math.atan2(a1[1] - a0[1], a1[0] - a0[0]))
        # punto visible del eje para la etiqueta
        if "Chiverta" in nom: q = T((420, 528 - 0.0193 * (420 + 200)))
        elif "Salazar" in nom: q = T((706, 60))
        else: q = T((250 - 112 * (420 / 828), 120))
        texto_rotado(img, nom, q, ang, f("SemiBold", 22 * SS), (70, 74, 80, 255))

    d = ImageDraw.Draw(img)
    # grúas
    for nom, (gx_, gy_) in GRUAS.items():
        sx, sy = T((gx_, gy_)); r = 17 * SS
        d.ellipse([sx - r, sy - r, sx + r, sy + r], fill=(250, 190, 0), outline=INK, width=3 * SS)
        k_ = 9 * SS
        d.line([sx - k_, sy - k_, sx + k_, sy + k_], fill=INK, width=3 * SS)
        d.line([sx - k_, sy + k_, sx + k_, sy - k_], fill=INK, width=3 * SS)
        fl = f("Bold", 22 * SS); tw = d.textlength(nom, font=fl)
        bx, by = sx - tw / 2, sy + r + 6 * SS
        d.rounded_rectangle([bx - 9 * SS, by - 2 * SS, bx + tw + 9 * SS, by + 30 * SS], 8 * SS, fill=INK)
        d.text((bx, by), nom, font=fl, fill="white")

    # encabezado y norte
    d.rectangle([0, 0, W * SS, 125 * SS], fill=BG)
    d.line([0, 125 * SS, W * SS, 125 * SS], fill=(215, 215, 210), width=2 * SS)
    d.text((40 * SS, 28 * SS), titulo, font=f("Bold", 40 * SS), fill=INK)
    d.text((40 * SS, 82 * SS), sub, font=f("Regular", 26 * SS), fill=MUTED)
    nx, ny = (W - 72) * SS, 62 * SS; r = 44 * SS
    d.ellipse([nx - r, ny - r, nx + r, ny + r], fill=(255, 255, 255), outline=(90, 95, 100), width=3 * SS)
    d.polygon([(nx, ny - 36 * SS), (nx - 12 * SS, ny + 4 * SS), (nx, ny - 4 * SS), (nx + 12 * SS, ny + 4 * SS)], fill=INK)
    d.text((nx - 9 * SS, ny + 6 * SS), "N", font=f("Bold", 24 * SS), fill=INK)
    return img.convert("RGB").resize((W, H), Image.LANCZOS)


