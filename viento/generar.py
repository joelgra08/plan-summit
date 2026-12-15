"""Reporte de viento para la grúa de la obra Summit.

Genera viento/hoy.png (pronóstico del día, se corre 05:45) o viento/manana.png
(pronóstico del próximo día hábil, se corre 18:30) con datos de Open-Meteo.

Uso:
  python viento/generar.py hoy
  python viento/generar.py manana
  python viento/generar.py hoy --demo     (datos de ejemplo, sin internet)
"""
import json, math, re, subprocess, sys, urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
import croquis as cq

# ---------- Configuración de obra ----------
LAT, LON = -34.9513, -54.9370      # Summit Punta del Este (pin de Google Maps)
PARADA_VIENTO = 38                 # km/h de viento medio (a 10 m): pasado esto, grúa parada
LIMITE = 45                        # km/h de ráfaga en grúa: cuidado en rojo
PRECAUCION = 38                    # km/h de ráfaga en grúa: cuidado en naranja
AJUSTE_RAFAGA = 0.95              # regla de obra: ráfagas del pronóstico -5 %
SOBRE_LOSA = 6                     # la grúa trabaja ~6 m arriba de la última losa
BLOQUES = [7, 9, 11, 13, 15, 17]   # bloques de 2 h, de 7 a 19 h
TZ = timezone(timedelta(hours=-3))  # Montevideo (sin horario de verano)

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parent
DIAS = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]


# ---------- Datos ----------
def fecha_objetivo(modo, ahora):
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", modo):   # fecha puntual, ej. 2026-12-13
        return datetime.strptime(modo, "%Y-%m-%d").date()
    d = ahora.date()
    if modo == "manana":
        d += timedelta(days=1)
        while d.weekday() >= 5:      # sáb/dom -> lunes
            d += timedelta(days=1)
    return d


def altura_grua(fecha):
    out = subprocess.run(["node", str(AQUI / "altura.js"), str(RAIZ / "index.html"), fecha.isoformat()],
                         capture_output=True, text=True, check=True).stdout
    info = json.loads(out)
    info["altura"] = round(info["cota"] + SOBRE_LOSA)
    return info


GUARDADO = AQUI / "pronostico.json"   # último pronóstico bueno de Open-Meteo (respaldo)


def pedir_open_meteo(fecha, ahora):
    """Devuelve (datos horarios, None) o, si Open-Meteo no responde, (último pronóstico guardado, hora en que se bajó)."""
    vars_ = "wind_speed_10m,wind_speed_80m,wind_speed_120m,wind_gusts_10m,wind_direction_10m,temperature_2m,precipitation"
    url = (f"https://api.open-meteo.com/v1/forecast?latitude={LAT}&longitude={LON}&hourly={vars_}"
           f"&timezone=America%2FMontevideo&forecast_days=10&wind_speed_unit=kmh")
    import time
    for intento in range(4):          # Open-Meteo a veces tarda: hasta 4 intentos
        try:
            with urllib.request.urlopen(url, timeout=45) as r:
                h = json.load(r)["hourly"]
            GUARDADO.write_text(json.dumps({"bajado": ahora.isoformat(timespec="minutes"), "hourly": h}))
            return h, None
        except Exception as e:
            if intento == 3:
                print(f"Open-Meteo no respondió ({e}); pruebo con el último pronóstico guardado")
                break
            print(f"Open-Meteo no respondió ({e}); reintento en 30 s")
            time.sleep(30)
    # respaldo: el último pronóstico bueno, si cubre las horas del día pedido
    if GUARDADO.exists():
        g = json.loads(GUARDADO.read_text())
        horas = set(g["hourly"]["time"])
        if all(f"{fecha.isoformat()}T{b:02d}:00" in horas and f"{fecha.isoformat()}T{b + 1:02d}:00" in horas for b in BLOQUES):
            return g["hourly"], datetime.fromisoformat(g["bajado"])
    raise SystemExit("Open-Meteo no respondió y no hay un pronóstico guardado que cubra ese día")


def datos_demo(fecha):
    # Los datos de Windguru del 2/12/2026 (Parada 31), hora a hora, para probar sin internet
    v = [48, 50, 51, 51, 51, 51, 49, 48, 46, 45, 44, 42]
    g = [65, 65, 66, 66, 65, 64, 63, 61, 59, 57, 55, 53]
    h = {k: [] for k in ["time", "wind_speed_10m", "wind_speed_80m", "wind_speed_120m", "wind_gusts_10m",
                          "wind_direction_10m", "temperature_2m", "precipitation"]}
    for i in range(24):
        j = min(max(i - 7, 0), 11)
        h["time"].append(f"{fecha.isoformat()}T{i:02d}:00")
        h["wind_speed_10m"].append(v[j]); h["wind_speed_80m"].append(v[j] * 1.3); h["wind_speed_120m"].append(v[j] * 1.37)
        h["wind_gusts_10m"].append(g[j]); h["wind_direction_10m"].append(205)
        h["temperature_2m"].append(19 - j * 0.35); h["precipitation"].append(0.1 if j < 2 else 0)
    return h


def factor_altura(v10, v80, v120, z):
    """Cuánto más sopla a z metros que a 10 m, según el perfil que da el propio modelo (ley potencial)."""
    if v10 <= 1:
        return (z / 10) ** 0.14
    if z <= 80:
        a = math.log(max(v80, v10) / v10) / math.log(8)
    else:
        a = math.log(max(v120, v10) / v10) / math.log(12)
    a = min(max(a, 0.08), 0.35)
    return (z / 10) ** a


def armar_bloques(h, fecha, z):
    idx = {t: i for i, t in enumerate(h["time"])}
    filas = []
    for b in BLOQUES:
        ii = [idx[f"{fecha.isoformat()}T{x:02d}:00"] for x in (b, b + 1)]
        g_grua = [h["wind_gusts_10m"][i] * AJUSTE_RAFAGA * factor_altura(h["wind_speed_10m"][i], h["wind_speed_80m"][i],
                                                         h["wind_speed_120m"][i], z) for i in ii]
        dx = sum(math.sin(math.radians(h["wind_direction_10m"][i])) for i in ii)
        dy = sum(math.cos(math.radians(h["wind_direction_10m"][i])) for i in ii)
        filas.append({
            "bloque": f"{b:02d}–{b + 2:02d}",
            "viento": round(max(h["wind_speed_10m"][i] for i in ii)),
            "rafaga": round(max(h["wind_gusts_10m"][i] for i in ii) * AJUSTE_RAFAGA),
            "rafaga_grua": round(max(g_grua)),
            "dir": math.degrees(math.atan2(dx, dy)) % 360,
            "temp": round(sum(h["temperature_2m"][i] for i in ii) / 2),
            "lluvia": round(sum(h["precipitation"][i] for i in ii), 1),
        })
    return filas


def estado(f):
    """Grúa parada solo por viento medio; las ráfagas dan cuidado (naranja o rojo)."""
    if f["viento"] > PARADA_VIENTO: return "PARADA"
    r = f["rafaga_grua"]
    if r >= LIMITE: return "CUIDADO+"
    if r >= PRECAUCION: return "CUIDADO"
    return "OK"


# ---------- Imagen ----------
INK = (25, 27, 31); MUTED = (105, 110, 118); LINE = (225, 225, 225); BG = (255, 255, 255)
COL_EST = {"PARADA": (205, 40, 40), "CUIDADO+": (205, 40, 40), "CUIDADO": (225, 150, 15), "OK": (35, 150, 75)}


def etiqueta(e): return "CUIDADO" if e == "CUIDADO+" else e
ESCALA = [(0, (255, 255, 255)), (10, (180, 230, 255)), (20, (120, 230, 140)), (30, (240, 240, 60)),
          (38, (255, 170, 40)), (45, (250, 70, 60)), (60, (230, 30, 120)), (75, (170, 40, 200))]


def fnt(peso, tam): return ImageFont.truetype(str(AQUI / "fonts" / f"Inter-{peso}.otf"), tam)


def color(v):
    for (a, ca), (b, cb) in zip(ESCALA, ESCALA[1:]):
        if v <= b:
            t = (v - a) / (b - a)
            return tuple(round(ca[k] + (cb[k] - ca[k]) * t) for k in range(3))
    return ESCALA[-1][1]


def color_texto(c): return INK if sum(c) > 450 else (255, 255, 255)


def cardinal(g):
    p = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSO", "SO", "OSO", "O", "ONO", "NO", "NNO"]
    return p[round(g / 22.5) % 16]


def resumen(filas):
    est_c = [estado(f) for f in filas]
    est = ["CUIDADO" if e == "CUIDADO+" else e for e in est_c]
    if all(e == "PARADA" for e in est):
        return "PARADA", "GRÚA PARADA TODO EL DÍA"
    if all(e == "OK" for e in est):
        return "OK", "GRÚA OK TODO EL DÍA"
    # tramos seguidos con el mismo estado: "OK 7 a 11 h · Cuidado 11 a 13 h · Parada 13 a 19 h"
    partes, i = [], 0
    nombres = {"OK": "OK", "CUIDADO": "Cuidado", "PARADA": "Parada"}
    while i < len(est):
        j = i
        while j + 1 < len(est) and est[j + 1] == est[i]:
            j += 1
        partes.append(f"{nombres[est[i]]} {BLOQUES[i]} a {BLOQUES[j] + 2} h")
        i = j + 1
    peor = next(e for e in ("PARADA", "CUIDADO+", "CUIDADO") if e in est_c)
    return peor, " · ".join(partes)


def dibujar(filas, fecha, modo, alt, emitido, salida, fuente):
    W, H = 1080, 1180
    img = Image.new("RGB", (W, H), BG); d = ImageDraw.Draw(img)
    M = 40; LW = 300; CW = (W - 2 * M - LW) / len(filas); RH = 78

    def centro(x0, y0, w, h, s, f, fill):
        tw = d.textlength(s, font=f); bb = f.getbbox(s)
        d.text((x0 + (w - tw) / 2, y0 + (h - (bb[3] + bb[1])) / 2), s, font=f, fill=fill)

    if modo == "hoy": titulo = "Pronóstico del día"
    elif modo == "manana": titulo = "Pronóstico para mañana"
    else: titulo = f"Pronóstico para el {DIAS[fecha.weekday()].lower()} {fecha.day}/{fecha.month}"
    d.text((M, 36), "OBRA SUMMIT · Punta del Este", font=fnt("SemiBold", 28), fill=MUTED)
    d.text((M, 72), f"Viento · {DIAS[fecha.weekday()]} {fecha.day}/{fecha.month}", font=fnt("Bold", 56), fill=INK)
    d.text((M, 142), f"{titulo} · emitido {emitido}", font=fnt("Regular", 28), fill=MUTED)

    y = 210
    d.rectangle((M, y, W - M, y + 64), fill=(242, 243, 245))
    d.text((M + 14, y + 16), "Hora", font=fnt("SemiBold", 28), fill=MUTED)
    for i, f in enumerate(filas):
        centro(M + LW + i * CW, y, CW, 64, f["bloque"], fnt("Bold", 28), INK)
    y += 64

    def fila(lab, sub, clave, colorear=True, negrita=False, fmt=str):
        nonlocal y
        d.text((M + 14, y + 12), lab, font=fnt("SemiBold", 28), fill=INK)
        d.text((M + 14, y + 46), sub, font=fnt("Regular", 20), fill=MUTED)
        for i, f in enumerate(filas):
            x0 = M + LW + i * CW; v = f[clave]
            c = color(v) if colorear else BG
            d.rectangle((x0 + 2, y + 2, x0 + CW - 2, y + RH - 2), fill=c)
            centro(x0, y, CW, RH, fmt(v), fnt("Bold" if negrita else "SemiBold", 32), color_texto(c) if colorear else INK)
        y += RH
        d.line((M, y, W - M, y), fill=LINE, width=2)

    fila("Viento", "medio máx., km/h a 10 m", "viento")
    fila("Ráfagas", "máx., km/h a 10 m", "rafaga")
    fila("Ráfaga en grúa", f"km/h a ~{alt['altura']} m (N{alt['losa']} + {SOBRE_LOSA} m)", "rafaga_grua", negrita=True)

    d.text((M + 14, y + 12), "Dirección", font=fnt("SemiBold", 28), fill=INK)
    d.text((M + 14, y + 46), "letras: de dónde viene", font=fnt("Regular", 20), fill=MUTED)
    for i, f in enumerate(filas):
        cx = M + LW + i * CW + CW / 2; cy = y + 32
        a = math.radians(f["dir"] + 180)               # la flecha apunta hacia donde va, como en Windguru
        dx, dy = math.sin(a), -math.cos(a); L = 22
        d.line(((cx - dx * L, cy - dy * L), (cx + dx * (L - 12), cy + dy * (L - 12))), fill=INK, width=6)
        bx, by = cx + dx * (L - 16), cy + dy * (L - 16); px, py = -dy, dx
        d.polygon([(cx + dx * L, cy + dy * L), (bx + px * 11, by + py * 11), (bx - px * 11, by - py * 11)], fill=INK)
        centro(M + LW + i * CW, y + 54, CW, 26, cardinal(f["dir"]), fnt("Medium", 20), MUTED)
    y += RH + 8
    d.line((M, y, W - M, y), fill=LINE, width=2)

    d.text((M + 14, y + 22), "Grúa", font=fnt("Bold", 30), fill=INK)
    for i, f in enumerate(filas):
        x0 = M + LW + i * CW; e = estado(f)
        d.rounded_rectangle((x0 + 8, y + 14, x0 + CW - 8, y + RH - 14), 25, fill=COL_EST[e])
        centro(x0, y + 14, CW, RH - 28, etiqueta(e), fnt("Bold", 26 if e == "OK" else (18 if e.startswith("CUIDADO") else 20)), (255, 255, 255))
    y += RH
    d.line((M, y, W - M, y), fill=LINE, width=2)

    fila("Temperatura", "°C promedio", "temp", colorear=False)
    fila("Lluvia", "mm en el bloque", "lluvia", colorear=False,
         fmt=lambda v: f"{v:.1f}".replace(".", ",") if v else "–")

    y += 30
    peor, texto = resumen(filas)
    pico = max(filas, key=lambda f: f["rafaga_grua"])
    titulo_b = texto if peor in ("PARADA", "OK") and "·" not in texto else ("GRÚA CON RESTRICCIONES" if peor == "PARADA" else "GRÚA CON CUIDADO")
    d.rounded_rectangle((M, y, W - M, y + 130), 20, fill=COL_EST[peor])
    d.text((M + 30, y + 18), titulo_b, font=fnt("Bold", 44), fill="white")
    vmax = max(f["viento"] for f in filas)
    sub = (f"Viento medio máx. {vmax} km/h · ráfaga en grúa ~{pico['rafaga_grua']} km/h ({pico['bloque']} h)"
           if "·" not in texto else texto)
    d.text((M + 30, y + 78), sub, font=fnt("Medium", 26), fill="white")
    y += 160

    d.text((M, y), "Escala km/h", font=fnt("Medium", 22), fill=MUTED)
    xs = M + 150; sw = (W - M - xs) / 8
    for k, v in enumerate([10, 20, 30, 38, 45, 60, 75, 90]):
        c = color(v - 1)
        d.rectangle((xs + k * sw, y - 2, xs + (k + 1) * sw - 3, y + 30), fill=c)
        centro(xs + k * sw, y - 2, sw, 32, f"<{v}" if v < 90 else "75+", fnt("Medium", 20), color_texto(c))
    y += 56
    d.text((M, y), f"Parada: viento medio de más de {PARADA_VIENTO} km/h · Ráfaga en grúa: cuidado desde {PRECAUCION} (rojo desde {LIMITE}).",
           font=fnt("Regular", 21), fill=MUTED)
    d.text((M, y + 30), f"Losa N{alt['losa']} a {alt['cota']:+.2f} m + {SOBRE_LOSA} m, según el plan de llenado · {fuente}".replace(".", ",", 1),
           font=fnt("Regular", 21), fill=MUTED)
    return img


def dif_ang(a, b): return abs((a - b + 180) % 360 - 180)


def agregar_croquis(tarjeta, filas, nota=None):
    """Croquis debajo de la tarjeta: uno si el viento no cambia; dos (mañana/tarde) si rota 45° o más."""
    turnos = [("Mañana", max(filas[:3], key=lambda x: x["rafaga_grua"])),
              ("Tarde", max(filas[3:], key=lambda x: x["rafaga_grua"]))]
    W = tarjeta.width
    if dif_ang(turnos[0][1]["dir"], turnos[1][1]["dir"]) < 45:
        p = max((t[1] for t in turnos), key=lambda x: x["rafaga_grua"]); e = estado(p)
        im = cq.croquis(p["dir"], COL_EST[e], f"Viento del {cardinal(p['dir'])}",
                        f"Ráfaga en grúa ~{p['rafaga_grua']} km/h ({p['bloque']} h) · grúa {'parada' if e == 'PARADA' else etiqueta(e).lower()}")
        s = W - 80
        cro = Image.new("RGB", (W, s + 40), BG); cro.paste(im.resize((s, s), Image.LANCZOS), (40, 0))
    else:
        s = (W - 80 - 16) // 2
        cro = Image.new("RGB", (W, s + 40), BG)
        for i, (nom, p) in enumerate(turnos):
            e = estado(p)
            im = cq.croquis(p["dir"], COL_EST[e], f"{nom} · del {cardinal(p['dir'])}",
                            f"~{p['rafaga_grua']} km/h ({p['bloque']} h) · {etiqueta(e).lower()}")
            cro.paste(im.resize((s, s), Image.LANCZOS), (40 + i * (s + 16), 0))
    sep = 40
    out = Image.new("RGB", (W, tarjeta.height + sep + cro.height), BG)
    out.paste(tarjeta, (0, 0))
    ImageDraw.Draw(out).line((40, tarjeta.height + sep // 2, W - 40, tarjeta.height + sep // 2), fill=LINE, width=2)
    out.paste(cro, (0, tarjeta.height + sep))
    if nota:
        fn = fnt("Regular", 22); lineas = []
        for parrafo in nota:
            linea = ""
            for pal in parrafo.split():
                prueba = (linea + " " + pal).strip()
                if fn.getlength(prueba) > W - 80 and linea:
                    lineas.append(linea); linea = pal
                else:
                    linea = prueba
            lineas.append(linea)
        alto = 30 + len(lineas) * 31 + 30
        pie = Image.new("RGB", (W, alto), BG); dp = ImageDraw.Draw(pie)
        dp.line((40, 6, W - 40, 6), fill=LINE, width=2)
        for i, l in enumerate(lineas):
            dp.text((40, 26 + i * 31), l, font=fnt("SemiBold", 22) if i == 0 else fn, fill=MUTED)
        final = Image.new("RGB", (W, out.height + alto), BG)
        final.paste(out, (0, 0)); final.paste(pie, (0, out.height))
        out = final
    return out


def main():
    modo = sys.argv[1] if len(sys.argv) > 1 else "hoy"
    demo = "--demo" in sys.argv
    ahora = datetime.now(TZ)
    fecha = fecha_objetivo(modo, ahora)
    alt = altura_grua(fecha)
    h, respaldo = (datos_demo(fecha), None) if demo else pedir_open_meteo(fecha, ahora)
    filas = armar_bloques(h, fecha, alt["altura"])
    nombre = modo if modo in ("hoy", "manana") else "dia"   # fecha puntual -> viento/dia.png
    fuente = "Datos de ejemplo (Windguru 2/12)" if demo else "Open-Meteo"
    if respaldo:
        fuente = f"Open-Meteo (guardado {respaldo.strftime('%d/%m %H:%M')})"
    cq.cargar_sectores(alt["sectores"])
    tarjeta = dibujar(filas, fecha, modo, alt, ahora.strftime("%d/%m %H:%M"), None, fuente)
    nota = None if demo else [
        "De dónde sale la información",
        f"Pronóstico hora a hora de Open-Meteo (open-meteo.com), que combina modelos meteorológicos "
        f"globales y regionales, para el punto exacto de la obra "
        f"({LAT:.4f}; {LON:.4f}).".replace("{:.4f}".format(LAT), "{:.4f}".format(LAT).replace(".", ","))
        .replace("{:.4f}".format(LON), "{:.4f}".format(LON).replace(".", ",")),
        f"La ráfaga en grúa se estima con el perfil de viento en altura que da el mismo pronóstico, a la altura de la "
        f"losa del día según el plan de llenado + {SOBRE_LOSA} m. Las ráfagas llevan un ajuste de obra de "
        f"{round((1 - AJUSTE_RAFAGA) * 100)} % menos sobre el pronóstico. Criterio de obra: grúa parada con viento medio de más de "
        f"{PARADA_VIENTO} km/h; con ráfagas en grúa desde {PRECAUCION} km/h, cuidado (en rojo desde {LIMITE}).",
        f"Es un pronóstico, no una medición: manda siempre el anemómetro de la grúa. "
        f"Generado automáticamente el {ahora.strftime('%d/%m/%Y %H:%M')}."
        + (f" Open-Meteo no respondió a esta hora, así que se usó el pronóstico que se bajó el "
           f"{respaldo.strftime('%d/%m a las %H:%M')}." if respaldo else ""),
    ]
    agregar_croquis(tarjeta, filas, nota).save(AQUI / f"{nombre}.png")
    (AQUI / f"{nombre}.json").write_text(json.dumps(
        {"fecha": fecha.isoformat(), "emitido": ahora.isoformat(timespec="minutes"), "losa": alt["losa"],
         "altura_grua": alt["altura"], "parada_viento_medio": PARADA_VIENTO, "limite": LIMITE, "precaucion": PRECAUCION, "bloques": filas,
         "resumen": resumen(filas)[1]}, ensure_ascii=False, indent=1))
    if modo == "hoy" and "--sin-historial" not in sys.argv:   # historial: una imagen por día de pronóstico (se sobrescribe si se corre dos veces)
        import shutil
        hist = AQUI / "historial"; hist.mkdir(exist_ok=True)
        f_ = json.loads((AQUI / "hoy.json").read_text())["fecha"]
        shutil.copyfile(AQUI / "hoy.png", hist / f"{f_}.png")
        shutil.copyfile(AQUI / "hoy.json", hist / f"{f_}.json")
    print(f"{nombre}.png -> {fecha} · N{alt['losa']} · grúa a ~{alt['altura']} m · {resumen(filas)[1]}"
          + (f" · RESPALDO del {respaldo.strftime('%d/%m %H:%M')}" if respaldo else ""))


if __name__ == "__main__":
    main()
