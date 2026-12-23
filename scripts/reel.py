"""Genera un Reel vertical (1080x1920, MP4) a partir de una cita ya verificada.

Tres momentos: el gancho sobre el retrato, la cita línea a línea y la pregunta. El fotograma 0 ya se entiende solo,
porque es lo que decide si alguien se queda. La música es original: la compone este mismo archivo (sin derechos
de terceros), y cambia de tonalidad según la cita.

Uso: python scripts/reel.py ID_DE_LA_CITA [carpeta_salida]
"""
import hashlib
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import cargar_citas, cargar_config  # noqa: E402
from tarjeta import (PALETAS, ajustar, con_espaciado, degradado, fuente, partir, recortar_con_cara,  # noqa: E402
                     retrato_de, rgb)

ANCHO, ALTO, FPS = 1080, 1920, 30
IZQ, DER = 90, 150  # a la derecha, Instagram pone sus botones
SUELO = 1530  # por debajo, Instagram pone el nombre de la cuenta y el texto
ALTO_FOTO = 1300
ZOOM = 0.10
T_GANCHO, T_PREGUNTA, T_FUNDIDO = 2.8, 3.6, 0.45
LETRAS_POR_SEGUNDO = 17


def suave(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


# --------------------------------------------------------------- música

def musica(segundos, semilla, fr=44100):
    """Piano sintetizado, lento, con arpegios sobre cuatro acordes y reverberación."""
    n = int(segundos * fr)
    rng = np.random.default_rng(semilla)
    mezcla = np.zeros(n + fr * 4)
    tono = [0, -2, 3, -4, 5][semilla % 5]
    acordes = [[45, 52, 57, 60, 64, 71], [41, 48, 57, 60, 64, 67], [36, 48, 55, 60, 64, 71], [43, 50, 55, 59, 62, 69]]
    pulso = 0.46

    def nota(midi, t0, fuerza, dura=3.6):
        f0 = 440 * 2 ** ((midi + tono - 69) / 12)
        t = np.arange(int(dura * fr)) / fr
        onda = sum((1 / k ** 1.9) * np.sin(2 * np.pi * f0 * k * np.sqrt(1 + 0.0004 * k * k) * t)
                   * np.exp(-t * (0.9 + 0.55 * k)) for k in range(1, 7))
        onda *= np.minimum(1, t / 0.008) * np.minimum(1, (dura - t) / 0.2)
        i = int(t0 * fr)
        m = min(len(onda), len(mezcla) - i)
        if m > 0:
            mezcla[i:i + m] += fuerza * onda[:m]

    t, c = 0.0, 0
    while t < segundos:
        a = acordes[c % 4]
        nota(a[0], t, 0.5, 4.5)
        for i, k in enumerate((1, 2, 3, 4, 5, 3, 4, 2)):
            nota(a[k], t + i * pulso + rng.uniform(0, 0.012), (0.34 if k == 5 else 0.24) * rng.uniform(0.85, 1.05))
        t += 8 * pulso
        c += 1
    cola = np.arange(int(2.2 * fr)) / fr
    impulso = rng.normal(size=len(cola)) * np.exp(-cola * 3.2)
    impulso = np.convolve(impulso, np.ones(12) / 12, "same")
    largo = 1 << (len(mezcla) + len(impulso)).bit_length()
    eco = np.fft.irfft(np.fft.rfft(mezcla, largo) * np.fft.rfft(impulso, largo), largo)[:len(mezcla)]
    x = mezcla / np.abs(mezcla).max() + 0.35 * eco / np.abs(eco).max()
    x = x[:n]
    x *= np.minimum(1, np.arange(n) / (0.05 * fr)) * np.minimum(1, (n - np.arange(n)) / (1.6 * fr))
    return (0.8 * x / np.abs(x).max() * 32767).astype("<i2")


# --------------------------------------------------------------- imagen

def capa():
    img = Image.new("RGBA", (ANCHO, ALTO), (0, 0, 0, 0))
    return img, ImageDraw.Draw(img)


def con_opacidad(img, a):
    if a >= 0.999:
        return img
    copia = img.copy()
    copia.putalpha(img.getchannel("A").point(lambda v: int(v * a)))
    return copia


def preparar(cita, config):
    p = PALETAS["noche"]
    util = ANCHO - IZQ - DER
    # Gancho, grande
    f, lineas, tam = ajustar(cita["gancho"], "FiraSans-SemiBold.ttf", util, 420, 84, 60, 1.16, 5)
    c_gancho, d = capa()
    y = SUELO - 150 - len(lineas) * round(tam * 1.16)
    for l in lineas:
        d.text((IZQ, y), l, font=f, fill=p["texto"])
        y += round(tam * 1.16)
    d.rectangle([IZQ, y + 34, IZQ + 90, y + 40], fill=p["acento"])
    # Cita, una capa por línea
    f, lineas, tam = ajustar(cita["texto_tarjeta"], "CrimsonText-SemiBold.ttf", util, 560, 84, 48, 1.15, 11)
    paso = round(tam * 1.15)
    y = SUELO - 120 - len(lineas) * paso
    c_cita, y_cita = [], y
    for l in lineas:
        c, d = capa()
        d.text((IZQ, y), l, font=f, fill=p["texto"])
        c_cita.append((c, len(l)))
        y += paso
    c_autor, d = capa()
    d.text((IZQ, SUELO - 40), cita["autor"], font=fuente("CrimsonText-SemiBold.ttf", 52), fill=p["acento"], anchor="ls")
    d.text((IZQ, SUELO), f"{cita['fechas']} · {cita['disciplina']}", font=fuente("FiraSans-Regular.ttf", 28),
           fill=p["suave"], anchor="ls")
    # Pregunta
    f, lineas, tam = ajustar(cita["pregunta"], "CrimsonText-SemiBold.ttf", util, 620, 92, 58, 1.14, 7)
    paso = round(tam * 1.14)
    c_preg, d = capa()
    y = 960 - len(lineas) * paso // 2
    for l in lineas:
        d.text((IZQ, y), l, font=f, fill=p["texto"])
        y += paso
    d.text((IZQ, y + 34), "Cuéntalo en los comentarios", font=fuente("FiraSans-SemiBold.ttf", 38), fill=p["acento"])
    # Fijo: marca y crédito
    r = retrato_de(cita)
    c_fija, d = capa()
    con_espaciado(d, (IZQ, 250), config["nombre_cuenta"].upper(), fuente("FiraSans-Medium.ttf", 28), p["acento"], 5)
    fc = fuente("FiraSans-Regular.ttf", 20)
    for i, l in enumerate(partir(r["credito"], fc, util)[:2]):
        d.text((IZQ, SUELO + 52 + 26 * i), l, font=fc, fill=p["suave"], anchor="ls")
    # Retrato, algo mayor que el hueco para poder acercarlo
    escala = 1 + ZOOM
    foto = recortar_con_cara(r, round(ANCHO * escala), round(ALTO_FOTO * escala), round((y_cita - 40) * escala),
                             round(200 * escala))
    foto = ImageEnhance.Brightness(foto).enhance(1.04)
    fondo = rgb(p["fondo"])
    velo = Image.new("RGBA", (ANCHO, ALTO), fondo + (0,))
    velo.alpha_composite(degradado(ANCHO, ALTO, fondo, [(0, 0.55), (0.17, 0.35), (0.24, 0.0), (1, 0.0)]))

    def sombra(y_texto):
        c = Image.new("RGBA", (ANCHO, ALTO), fondo + (0,))
        a, b = max(0.2, (y_texto - 260) / ALTO), max(0.26, (y_texto - 10) / ALTO)
        limite = ALTO_FOTO / ALTO
        b = min(b, limite - 0.03)
        a = min(a, b - 0.1)
        c.alpha_composite(degradado(ANCHO, ALTO, fondo, [(0, 0.0), (a, 0.0), (b, 0.86), (limite - 0.002, 1), (1, 1)]))
        return c

    y_g = SUELO - 150 - 3 * 90
    return {"p": p, "foto": foto, "velo": velo, "s_gancho": sombra(max(y_g, y_cita)), "s_cita": sombra(y_cita),
            "gancho": c_gancho, "cita": c_cita, "autor": c_autor, "pregunta": c_preg, "fija": c_fija}


def fotograma(q, t, dur_cita, total):
    fondo = rgb(q["p"]["fondo"])
    k = t / total  # acercamiento lento y continuo
    w, h = q["foto"].size
    e = 1 + ZOOM * (1 - k)
    vw, vh = ANCHO * e, ALTO_FOTO * e
    x0, y0 = (w - vw) / 2, (h - vh) * 0.3
    foto = q["foto"].transform((ANCHO, ALTO_FOTO), Image.AFFINE, (e, 0, x0, 0, e, y0), Image.BICUBIC)
    img = Image.new("RGBA", (ANCHO, ALTO), fondo + (255,))
    img.paste(foto, (0, 0))
    img.alpha_composite(q["velo"])
    t_cita, t_preg = T_GANCHO, T_GANCHO + dur_cita
    a_cita = suave((t - t_cita) / T_FUNDIDO)
    if a_cita < 1:
        img.alpha_composite(q["s_gancho"])
        img.alpha_composite(con_opacidad(q["gancho"], 1 - suave((t - t_cita) / (T_FUNDIDO * 0.6))))
    if a_cita > 0:
        img.alpha_composite(con_opacidad(q["s_cita"], a_cita))
        inicio = t_cita + 0.25
        a_salida = 1 - suave((t - t_preg) / (T_FUNDIDO * 0.6))
        if a_salida > 0:
            for c, letras in q["cita"]:
                a = suave((t - inicio) / 0.5)
                if a > 0:
                    img.alpha_composite(con_opacidad(c, a * a_salida))
                inicio += letras / LETRAS_POR_SEGUNDO
            a = suave((t - inicio + 0.6) / 0.5)
            if a > 0:
                img.alpha_composite(con_opacidad(q["autor"], a * a_salida))
    a_preg = suave((t - t_preg) / T_FUNDIDO)
    if a_preg > 0:
        img.alpha_composite(Image.new("RGBA", (ANCHO, ALTO), fondo + (int(225 * a_preg),)))
        img.alpha_composite(con_opacidad(q["pregunta"], suave((t - t_preg - 0.2) / T_FUNDIDO)))
    img.alpha_composite(q["fija"])
    return img.convert("RGB")


# La cuadrícula del perfil recorta la portada a 3:4 por el centro: solo se ve de y=240 a y=1680.
CORTE_CUADRICULA, BAJADA = 240, 200


def portada_reel(cita, config):
    """Portada propia para el perfil: retrato, marca y gancho quedan dentro de lo que enseña la cuadrícula."""
    p = PALETAS["noche"]
    fondo, util = rgb(p["fondo"]), ANCHO - IZQ - 90
    f, lineas, tam = ajustar(cita["gancho"], "FiraSans-SemiBold.ttf", util, 440, 92, 64, 1.14, 5)
    paso = round(tam * 1.14)
    y_texto = 1510 - len(lineas) * paso
    r = retrato_de(cita)
    foto = recortar_con_cara(r, ANCHO, ALTO_FOTO, y_texto - 40 - BAJADA, CORTE_CUADRICULA - BAJADA + 60)
    capa_foto = ImageEnhance.Brightness(foto).enhance(1.04).convert("RGBA")
    b = min(0.97, (y_texto - BAJADA) / ALTO_FOTO)
    capa_foto.alpha_composite(degradado(ANCHO, ALTO_FOTO, fondo, [(0, 1.0), (0.07, 0.62), (0.17, 0.0), (1, 0.0)]))
    capa_foto.alpha_composite(degradado(ANCHO, ALTO_FOTO, fondo, [(0, 0.0), (b - 0.2, 0.0), (b, 0.85), (1, 1)]))
    img = Image.new("RGB", (ANCHO, ALTO), fondo)
    img.paste(capa_foto.convert("RGB"), (0, BAJADA))
    d = ImageDraw.Draw(img)
    con_espaciado(d, (IZQ, CORTE_CUADRICULA + 56), config["nombre_cuenta"].upper(), fuente("FiraSans-Medium.ttf", 28),
                  p["acento"], 5)
    for i, linea in enumerate(lineas):
        d.text((IZQ, y_texto + i * paso), linea, font=f, fill=p["texto"])
    d.rectangle([IZQ, 1536, IZQ + 90, 1542], fill=p["acento"])
    fc = fuente("FiraSans-Regular.ttf", 20)
    for i, linea in enumerate(partir(r["credito"], fc, util)[:2]):
        d.text((IZQ, 1730 + 26 * i), linea, font=fc, fill=p["suave"], anchor="ls")
    return img


def generar_reel(cita, carpeta, config=None):
    """Devuelve (vídeo, portada, segundos)."""
    config = config or cargar_config()
    carpeta = Path(carpeta)
    carpeta.mkdir(parents=True, exist_ok=True)
    q = preparar(cita, config)
    dur_cita = 0.25 + sum(n for _, n in q["cita"]) / LETRAS_POR_SEGUNDO + 1.9
    total = T_GANCHO + dur_cita + T_PREGUNTA
    video, portada = carpeta / f"{cita['id']}-reel.mp4", carpeta / f"{cita['id']}-reel.jpg"
    portada_reel(cita, config).save(portada, "JPEG", quality=90)
    semilla = int(hashlib.sha1(cita["id"].encode()).hexdigest(), 16) % 1000
    with tempfile.TemporaryDirectory() as tmp:
        wav = Path(tmp) / "musica.wav"
        with wave.open(str(wav), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(44100)
            w.writeframes(musica(total, semilla).tobytes())
        ff = subprocess.Popen(
            ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{ANCHO}x{ALTO}",
             "-r", str(FPS), "-i", "-", "-i", str(wav), "-c:v", "libx264", "-preset", "medium", "-crf", "24",
             "-pix_fmt", "yuv420p", "-g", str(FPS * 2), "-flags", "+cgop", "-c:a", "aac", "-b:a", "128k", "-ar", "44100",
             "-ac", "2", "-af", "loudnorm=I=-16:TP=-1.5", "-movflags", "+faststart", "-shortest", str(video)],
            stdin=subprocess.PIPE)
        for i in range(int(total * FPS)):
            ff.stdin.write(fotograma(q, i / FPS, dur_cita, total).tobytes())
        ff.stdin.close()
        if ff.wait() != 0:
            raise RuntimeError("ffmpeg no pudo generar el Reel")
    return video, portada, total


if __name__ == "__main__":
    elegida = next(c for c in cargar_citas() if c["id"] == sys.argv[1])
    print(*generar_reel(elegida, sys.argv[2] if len(sys.argv) > 2 else "vista_previa"))
