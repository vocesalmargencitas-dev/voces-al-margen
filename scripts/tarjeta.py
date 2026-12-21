"""Genera la tarjeta 1080x1350 (4:5) en JPEG para Instagram.

Si en retratos/ hay una foto de la autora o el autor (aportada por el usuario, con su crédito),
la tarjeta la incluye. Si no, se genera una tarjeta solo tipográfica.

Archivos de cada retrato (el nombre sale del nombre de la persona, sin tildes):
  retratos/concepcion-arenal.jpg   (o .jpeg, .png, .webp)
  retratos/concepcion-arenal.txt   1.ª línea: crédito, p. ej. «Foto: Autoría · Dominio público · Wikimedia Commons»
                                   línea opcional: «encuadre: 0.25» (0 = arriba, 1 = abajo)
"""
import re
import sys
import unicodedata
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFont, ImageOps

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import (RAIZ, cargar_config, cargar_citas, hay_diapositiva_origen, idioma_de, linea_obra,  # noqa: E402
                   obra_recomendada, pie_tarjeta)

ANCHO, ALTO = 1080, 1350
MARGEN = 96
FUENTES = RAIZ / "fonts"
RETRATOS = RAIZ / "retratos"
EXTENSIONES = (".jpg", ".jpeg", ".png", ".webp")

PALETAS = {
    "noche": {"fondo": "#14110f", "texto": "#f3eee6", "suave": "#a59c90", "acento": "#d9a441", "linea": "#2a2622"},
    "papel": {"fondo": "#f3ede2", "texto": "#1f1b17", "suave": "#6e655b", "acento": "#a5432b", "linea": "#ddd3c3"},
    "tinta": {"fondo": "#18263a", "texto": "#f1ebdf", "suave": "#a7b2c1", "acento": "#9fcbb5", "linea": "#25364d"},
}
PALETAS["noche_marco"] = PALETAS["noche"]


# ------------------------------------------------------------- utilidades

def fuente(nombre, tam):
    return ImageFont.truetype(str(FUENTES / nombre), tam)


def rgb(hexa):
    hexa = hexa.lstrip("#")
    return tuple(int(hexa[i:i + 2], 16) for i in (0, 2, 4))


def con_espaciado(draw, xy, texto, f, color, espaciado=0.0, ancla_derecha=False):
    ancho = sum(f.getlength(c) for c in texto) + espaciado * max(len(texto) - 1, 0)
    x, y = xy
    if ancla_derecha:
        x -= ancho
    for c in texto:
        draw.text((x, y), c, font=f, fill=color)
        x += f.getlength(c) + espaciado
    return ancho


def partir(texto, f, ancho_max):
    lineas, actual = [], ""
    for palabra in texto.split():
        prueba = f"{actual} {palabra}".strip()
        if f.getlength(prueba) <= ancho_max or not actual:
            actual = prueba
        else:
            lineas.append(actual)
            actual = palabra
    if actual:
        lineas.append(actual)
    return lineas


def partir_sin_viudas(texto, f, ancho_max):
    lineas = partir(texto, f, ancho_max)
    if len(lineas) > 1 and len(lineas[-1].split()) == 1:
        for factor in (0.95, 0.9, 0.86):
            alt = partir(texto, f, ancho_max * factor)
            if len(alt) == len(lineas) and len(alt[-1].split()) > 1:
                return alt
    return lineas


def ajustar(texto, nombre_fuente, ancho_max, alto_max, tam_max, tam_min, interlinea=1.3, max_lineas=10):
    for tam in range(tam_max, tam_min - 1, -2):
        f = fuente(nombre_fuente, tam)
        lineas = partir_sin_viudas(texto, f, ancho_max)
        if len(lineas) * tam * interlinea <= alto_max and len(lineas) <= max_lineas:
            return f, lineas, tam
    f = fuente(nombre_fuente, tam_min)
    return f, partir_sin_viudas(texto, f, ancho_max), tam_min


# --------------------------------------------------------------- retratos

def slug_autor(autor):
    base = unicodedata.normalize("NFKD", autor).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", base).strip("-")


LADO_MINIMO = 600  # px del lado corto; por debajo, la foto se ve pixelada en la tarjeta
AMPLIACION_MAXIMA = 1.6  # cuánto se puede ampliar una foto sin que se note borrosa
# Hueco que ocupa la foto en cada estilo (ancho, alto). La foto se recorta para llenarlo.
HUECO_FOTO = {"noche": (ANCHO, ALTO), "noche_marco": (ANCHO - 2 * MARGEN, round(ALTO * 0.42)),
              "papel": (ANCHO - 2 * MARGEN, round(ALTO * 0.36)), "tinta": (round(ANCHO * 0.43), ALTO)}
# Variante del mismo estilo para fotos que no se verían nítidas a pantalla completa.
VARIANTES = {"noche": ["noche_marco"]}


def ampliacion(tamano, estilo):
    """Cuántas veces hay que ampliar una foto de ese tamaño para llenar el hueco del estilo."""
    hueco_ancho, hueco_alto = HUECO_FOTO[estilo]
    return max(hueco_ancho / tamano[0], hueco_alto / tamano[1])


def estilo_nitido(retrato, preferido, config):
    """El estilo preferido si la foto se ve nítida en él; si no, otro estilo donde sí. None si en ninguno."""
    if not retrato:
        return preferido
    limite = config.get("retrato_ampliacion_maxima", AMPLIACION_MAXIMA)
    estilos = [preferido] + VARIANTES.get(preferido, [])
    estilos += [e for e in config.get("estilos", list(HUECO_FOTO)) if e not in estilos]
    return next((e for e in estilos if e in HUECO_FOTO and ampliacion(retrato["tamano"], e) <= limite), None)


def limpiar_credito(credito):
    """Pasa al español y desduplica créditos como «Unknown author Unknown author · Public domain»."""
    credito = re.sub(r"\b(\w[\w ]*?)\s+\1\b", r"\1", credito)
    cambios = [(r"\b(unknown author|author unknown|unknown|anonymous|anonyme)\b", "autoría desconocida"),
               (r"\bpublic domain\b", "Dominio público"),
               (r"\bno known restrictions on publication\.?", "sin restricciones conocidas")]
    for patron, texto in cambios:
        credito = re.sub(patron, texto, credito, flags=re.I)
    return credito


def archivo_retrato(cita):
    slug = slug_autor(cita["autor"])
    return next((RETRATOS / f"{slug}{ext}" for ext in EXTENSIONES if (RETRATOS / f"{slug}{ext}").exists()), None)


def retrato_de(cita, avisar=True):
    """Devuelve {'ruta', 'credito', 'foco'} si hay una foto utilizable y su crédito; si no, None."""
    foto = archivo_retrato(cita)
    texto = RETRATOS / f"{slug_autor(cita['autor'])}.txt"
    if not foto:
        return None
    if not texto.exists():
        if avisar:
            print(f"::warning::Hay foto de {cita['autor']} pero falta {texto.name} con el crédito: no se usa.")
        return None
    lineas = [l.strip() for l in texto.read_text(encoding="utf-8").splitlines() if l.strip()]
    if not lineas:
        if avisar:
            print(f"::warning::{texto.name} está vacío: falta el crédito de la foto.")
        return None
    try:
        with Image.open(foto) as im:
            ancho, alto = im.size
    except Exception:
        if avisar:
            print(f"::warning::No se puede abrir {foto.name}: no se usa.")
        return None
    config = cargar_config()
    minimo = config.get("retrato_lado_minimo", LADO_MINIMO)
    limite = config.get("retrato_ampliacion_maxima", AMPLIACION_MAXIMA)
    if min(ancho, alto) < minimo or min(ampliacion((ancho, alto), e) for e in HUECO_FOTO) > limite:
        if avisar:
            print(f"::warning::La foto de {cita['autor']} es demasiado pequeña ({ancho}×{alto} px, mínimo "
                  f"{minimo} px de lado corto): se publica sin foto. Bórrala de retratos/ para que se busque otra.")
        return None
    credito = limpiar_credito(lineas[0])
    if not re.match(r"(foto|retrato|imagen|grabado|pintura)\b", credito, re.I):
        credito = "Foto: " + credito
    foco = 0.25
    for l in lineas[1:]:
        m = re.match(r"encuadre\s*:\s*([0-9.]+)", l, re.I)
        if m:
            foco = max(0.0, min(1.0, float(m.group(1))))
    return {"ruta": foto, "credito": credito, "foco": foco, "tamano": (ancho, alto)}


def escribir_faltan(citas):
    """retratos/FALTAN.md: qué personas de la cola aún no tienen foto y cómo llamar los archivos."""
    vistas, filas = set(), []
    for c in citas:
        if c["estado"] not in ("pendiente", "verificada") or c["autor"] in vistas:
            continue
        vistas.add(c["autor"])
        if not retrato_de(c, avisar=False):
            s = slug_autor(c["autor"])
            nota = " — la foto actual no sirve (muy pequeña o sin crédito): bórrala para que se busque otra" \
                if archivo_retrato(c) else ""
            filas.append(f"- **{c['autor']}** ({c['fechas']}) → `{s}.jpg` y `{s}.txt`{nota}")
    texto = ["# Retratos que faltan", "",
             "Sube a esta carpeta la foto y un .txt con el crédito (autoría de la foto, licencia y origen). "
             + ("Solo se publican citas con foto: las de esta lista esperan en la cola hasta tener retrato."
                if cargar_config().get("exigir_retrato") else
                "Las citas con foto se publican primero; las que no tienen foto salen después, solo con texto."), ""]
    texto += filas or ["Todas las personas de la cola tienen retrato."]
    RETRATOS.mkdir(exist_ok=True)
    (RETRATOS / "FALTAN.md").write_text("\n".join(texto) + "\n", encoding="utf-8")
    return RETRATOS / "FALTAN.md"


def recortar(img, ancho, alto, foco):
    img = ImageOps.exif_transpose(img).convert("RGB")
    escala = max(ancho / img.width, alto / img.height)
    nw, nh = round(img.width * escala), round(img.height * escala)
    img = img.resize((nw, nh), Image.LANCZOS)
    x = (nw - ancho) // 2
    y = round((nh - alto) * foco)
    return img.crop((x, y, x + ancho, y + alto))


def cara_en(ruta):
    """(centro_y, alto) de la cara más grande, como fracción del alto de la foto; None si no se detecta."""
    try:
        import cv2
        import numpy as np
        img = ImageOps.exif_transpose(Image.open(ruta)).convert("L")
        img.thumbnail((700, 700))
        gris = cv2.equalizeHist(np.array(img))
        carpeta, minimo = cv2.data.haarcascades, max(40, min(img.size) // 9)
        for nombre in ("haarcascade_frontalface_alt2.xml", "haarcascade_frontalface_default.xml",
                       "haarcascade_profileface.xml"):
            clasificador = cv2.CascadeClassifier(carpeta + nombre)
            for vista in (gris, gris[:, ::-1].copy()):
                caras = clasificador.detectMultiScale(vista, 1.08, 5, minSize=(minimo, minimo))
                caras = [c for c in caras if (c[1] + c[3] / 2) / img.height < 0.7]
                if caras:
                    _, y, _, h = max(caras, key=lambda c: c[2])
                    return (y + h / 2) / img.height, h / img.height
    except Exception as e:  # sin OpenCV o con una foto rara, se usa el encuadre del .txt
        print(f"Aviso: no se pudo buscar la cara en {ruta} ({e.__class__.__name__}).")
    return None


def recortar_con_cara(r, ancho, alto, visible, arriba=0):
    """Recorta la foto a ancho×alto dejando la cara centrada en la franja que no tapa el texto
    (de «arriba» a «visible», en píxeles). Si no se detecta la cara, usa el encuadre del .txt."""
    img = ImageOps.exif_transpose(Image.open(r["ruta"])).convert("RGB")
    escala = max(ancho / img.width, alto / img.height)
    sobra = round(img.height * escala) - alto
    foco, cara = r["foco"] * 0.35, cara_en(r["ruta"])
    if cara and sobra > 0:
        centro, alto_cara = cara[0] * img.height * escala, cara[1] * img.height * escala
        destino = min(arriba + (visible - arriba) * 0.52, visible - alto_cara * 0.62)
        destino = max(destino, arriba + alto_cara * 0.45)  # si la cara no cabe entera, que se vean los ojos
        foco = max(0.0, min(1.0, (centro - destino) / sobra))
    return recortar(img, ancho, alto, foco)


def en_gris(img, contraste=1.12):
    return ImageEnhance.Contrast(ImageOps.grayscale(img)).enhance(contraste).convert("RGB")


def degradado(ancho, alto, color, paradas):
    """Capa RGBA vertical. paradas = [(posición 0-1, opacidad 0-1), ...]."""
    capa = Image.new("RGBA", (ancho, alto), color + (0,))
    px = []
    for y in range(alto):
        t = y / max(alto - 1, 1)
        for (p0, a0), (p1, a1) in zip(paradas, paradas[1:]):
            if p0 <= t <= p1:
                a = a0 + (a1 - a0) * ((t - p0) / (p1 - p0) if p1 > p0 else 0)
                break
        else:
            a = paradas[-1][1]
        px.append(round(a * 255))
    mascara = Image.new("L", (1, alto))
    mascara.putdata(px)
    capa.putalpha(mascara.resize((ancho, alto)))
    return capa


# ------------------------------------------------------- piezas comunes

def cabecera(d, cita, config, p, x, ancho, apilada=False):
    f_cab = fuente("FiraSans-Medium.ttf", 23)
    f_disc = fuente("FiraSans-Regular.ttf", 21)
    con_espaciado(d, (x, MARGEN - 8), config["nombre_cuenta"].upper(), f_cab, p["acento"], 4)
    if apilada:
        con_espaciado(d, (x, MARGEN + 26), cita["disciplina"].upper(), f_disc, p["suave"], 3)
        return MARGEN + 60
    con_espaciado(d, (x + ancho, MARGEN - 6), cita["disciplina"].upper(), f_disc, p["suave"], 3, ancla_derecha=True)
    d.line([(x, MARGEN + 38), (x + ancho, MARGEN + 38)], fill=p["linea"], width=2)
    return MARGEN + 40


def pie(d, cita, config, p, x, ancho):
    y = ALTO - MARGEN + 8
    usuario = config.get("usuario_instagram", "")
    if ancho >= 760:
        f = fuente("FiraSans-Regular.ttf", 19)
        d.text((x, y), pie_tarjeta(cita, config), font=f, fill=p["suave"], anchor="ls")
        d.text((x + ancho, y), usuario, font=f, fill=p["suave"], anchor="rs")
        return y
    f = fuente("FiraSans-Regular.ttf", 17)
    lineas = partir(pie_tarjeta(cita, config), f, ancho)
    for linea in reversed(lineas):
        d.text((x, y), linea, font=f, fill=p["suave"], anchor="ls")
        y -= 24
    d.text((x, y - 4), usuario, font=f, fill=p["acento"], anchor="ls")
    return y - 24


def bloque_autor(d, cita, p, x, ancho, y_base, tam_autor=50):
    """Dibuja de abajo arriba obra, fechas, autor y una regla de acento. Devuelve la y de la regla."""
    f_obra, lineas_obra, tam_obra = ajustar(linea_obra(cita), "CrimsonText-Italic.ttf", ancho, 80, 31, 22, 1.2, 2)
    y = y_base
    for linea in reversed(lineas_obra):
        d.text((x, y), linea, font=f_obra, fill=p["suave"], anchor="ls")
        y -= int(tam_obra * 1.2)
    d.text((x, y - 4), cita["fechas"], font=fuente("FiraSans-Regular.ttf", 23), fill=p["suave"], anchor="ls")
    y -= 40
    f_autor, lineas_autor, tam = ajustar(cita["autor"], "CrimsonText-SemiBold.ttf", ancho, 120, tam_autor, 32, 1.1, 2)
    for linea in reversed(lineas_autor):
        d.text((x, y), linea, font=f_autor, fill=p["texto"], anchor="ls")
        y -= int(tam * 1.1)
    y_regla = y - 22
    d.rectangle([x, y_regla, x + 72, y_regla + 4], fill=p["acento"])
    return y_regla


def escribir_cita(d, texto, p, x, ancho, y_sup, y_inf, tam_max, tam_min, alineacion="arriba"):
    f, lineas, tam = ajustar(texto, "CrimsonText-Regular.ttf", ancho, y_inf - y_sup, tam_max, tam_min, 1.28, 11)
    paso = int(tam * 1.28)
    alto = len(lineas) * paso
    if alineacion == "abajo":
        y = y_inf - alto
    elif alineacion == "centro":
        y = y_sup + max(0, (y_inf - y_sup - alto) // 2)
    else:
        y = y_sup + max(0, (y_inf - y_sup - alto) // 3)
    y_primera = y
    for linea in lineas:
        d.text((x, y), linea, font=f, fill=p["texto"])
        y += paso
    return y_primera, tam


def credito_en(d, texto, x, y, ancho, color, ancla="ls", tam=16):
    f = fuente("FiraSans-Regular.ttf", tam)
    lineas = partir(texto, f, ancho)[:3]
    for i, linea in enumerate(lineas):
        d.text((x, y + i * (tam + 6)), linea, font=f, fill=color, anchor=ancla)


def credito_abajo(d, texto, p):
    """Crédito de la foto en la franja inferior, sobre fondo oscuro, donde siempre se lee."""
    f = fuente("FiraSans-Regular.ttf", 15)
    lineas = partir(texto, f, ANCHO - 2 * MARGEN)[:2]
    y = ALTO - 50 - (len(lineas) - 1) * 20
    for linea in lineas:
        d.text((MARGEN, y), linea, font=f, fill=p["suave"], anchor="ls")
        y += 20


# ------------------------------------------------------------ maquetas

def solo_texto(cita, p, config):
    img = Image.new("RGB", (ANCHO, ALTO), p["fondo"])
    d = ImageDraw.Draw(img)
    util = ANCHO - 2 * MARGEN
    cabecera(d, cita, config, p, MARGEN, util)
    pie(d, cita, config, p, MARGEN, util)
    y_regla = bloque_autor(d, cita, p, MARGEN, util, ALTO - MARGEN + 8 - 62)
    zona_sup = MARGEN + 110
    d.text((MARGEN - 8, zona_sup - 40), "“", font=fuente("CrimsonText-SemiBold.ttf", 240), fill=p["acento"])
    escribir_cita(d, cita["texto_tarjeta"], p, MARGEN, util, zona_sup + 150, y_regla - 70, 86, 34)
    return img


def noche_con_foto(cita, p, config, r):
    """Foto a sangre con degradado oscuro y la cita abajo (como el estilo «Oscuro elegante»)."""
    foto = recortar(Image.open(r["ruta"]), ANCHO, ALTO, r["foco"])
    img = ImageEnhance.Color(foto).enhance(0.85).convert("RGBA")
    fondo = rgb(p["fondo"])
    img.alpha_composite(degradado(ANCHO, ALTO, fondo, [(0, 0.0), (0.26, 0.05), (0.48, 0.72), (0.72, 0.95), (1, 0.99)]))
    img.alpha_composite(degradado(ANCHO, ALTO, fondo, [(0, 0.8), (0.17, 0.0), (1, 0.0)]))
    img = img.convert("RGB")
    d = ImageDraw.Draw(img)
    util = ANCHO - 2 * MARGEN
    y_cab = cabecera(d, cita, config, p, MARGEN, util)
    credito_abajo(d, r["credito"], p)
    pie(d, cita, config, p, MARGEN, util)
    y_regla = bloque_autor(d, cita, p, MARGEN, util, ALTO - MARGEN + 8 - 62)
    y_primera, tam = escribir_cita(d, cita["texto_tarjeta"], p, MARGEN, util, int(ALTO * 0.47), y_regla - 48,
                                   64, 32, "abajo")
    d.text((MARGEN - 6, y_primera - 18), "“", font=fuente("CrimsonText-SemiBold.ttf", 140),
           fill=p["acento"], anchor="ls")
    return img


def papel_con_foto(cita, p, config, r):
    """Papel crema, foto en blanco y negro arriba y la cita debajo (estilo «B/N editorial»)."""
    img = Image.new("RGB", (ANCHO, ALTO), p["fondo"])
    d = ImageDraw.Draw(img)
    d.rectangle([34, 34, ANCHO - 34, ALTO - 34], outline=p["linea"], width=3)
    util = ANCHO - 2 * MARGEN
    y_cab = cabecera(d, cita, config, p, MARGEN, util)
    alto_foto = round(ALTO * 0.36)
    y_foto = y_cab + 24
    img.paste(en_gris(recortar(Image.open(r["ruta"]), util, alto_foto, r["foco"])), (MARGEN, y_foto))
    y_bajo = y_foto + alto_foto
    credito_en(d, r["credito"], ANCHO - MARGEN, y_bajo + 26, util, p["suave"], ancla="rs")
    pie(d, cita, config, p, MARGEN, util)
    y_regla = bloque_autor(d, cita, p, MARGEN, util, ALTO - MARGEN + 8 - 62, tam_autor=46)
    escribir_cita(d, cita["texto_tarjeta"], p, MARGEN, util, y_bajo + 64, y_regla - 40, 58, 30, "centro")
    return img


def tinta_con_foto(cita, p, config, r):
    """Foto en blanco y negro a la izquierda y la cita a la derecha (estilo «Dividido»)."""
    img = Image.new("RGB", (ANCHO, ALTO), p["fondo"])
    corte = round(ANCHO * 0.43)
    foto = en_gris(recortar(Image.open(r["ruta"]), corte, ALTO, r["foco"])).convert("RGBA")
    foto.alpha_composite(degradado(corte, ALTO, (0, 0, 0), [(0, 0), (0.8, 0), (1, 0.75)]))
    img.paste(foto.convert("RGB"), (0, 0))
    d = ImageDraw.Draw(img)
    d.rectangle([corte, 0, corte + 5, ALTO], fill=p["acento"])
    credito_en(d, r["credito"], 36, ALTO - 96, corte - 72, "#e8e4dc")
    x = corte + 56
    ancho = ANCHO - x - 64
    y_cab = cabecera(d, cita, config, p, x, ancho, apilada=True)
    y_pie = pie(d, cita, config, p, x, ancho)
    y_regla = bloque_autor(d, cita, p, x, ancho, y_pie - 40, tam_autor=42)
    escribir_cita(d, cita["texto_tarjeta"], p, x, ancho, y_cab + 60, y_regla - 50, 52, 28, "centro")
    return img


def noche_marco_con_foto(cita, p, config, r):
    """Estilo noche para fotos más pequeñas: foto enmarcada arriba que se funde con el fondo oscuro."""
    img = Image.new("RGB", (ANCHO, ALTO), p["fondo"])
    d = ImageDraw.Draw(img)
    util = ANCHO - 2 * MARGEN
    y_cab = cabecera(d, cita, config, p, MARGEN, util)
    ancho_f, alto_f = HUECO_FOTO["noche_marco"]
    y_foto = y_cab + 28
    foto = ImageEnhance.Color(recortar(Image.open(r["ruta"]), ancho_f, alto_f, r["foco"])).enhance(0.85)
    foto = foto.convert("RGBA")
    foto.alpha_composite(degradado(ancho_f, alto_f, rgb(p["fondo"]), [(0, 0.0), (0.55, 0.0), (1, 0.92)]))
    img.paste(foto.convert("RGB"), (MARGEN, y_foto))
    d = ImageDraw.Draw(img)
    credito_abajo(d, r["credito"], p)
    pie(d, cita, config, p, MARGEN, util)
    y_regla = bloque_autor(d, cita, p, MARGEN, util, ALTO - MARGEN + 8 - 62)
    y_texto = y_foto + alto_f - 20
    y_primera, tam = escribir_cita(d, cita["texto_tarjeta"], p, MARGEN, util, y_texto + 40, y_regla - 48,
                                   60, 30, "centro")
    d.text((MARGEN - 6, y_primera - 18), "“", font=fuente("CrimsonText-SemiBold.ttf", 140),
           fill=p["acento"], anchor="ls")
    return img


MAQUETAS_CON_FOTO = {"noche": noche_con_foto, "noche_marco": noche_marco_con_foto, "papel": papel_con_foto,
                     "tinta": tinta_con_foto}


# ------------------------------------------- portada con gancho (campo «gancho»)

ALTO_FOTO_GANCHO = 960  # la foto ocupa la parte de arriba y se funde con el fondo


def portada_gancho(cita, p, config, r):
    """Portada pensada para quien no conoce la cuenta: la cara despejada arriba, una línea que sitúa la cita
    (campo «gancho») y la cita lo más grande posible. Sin datos secundarios: van en las otras imágenes."""
    img = Image.new("RGB", (ANCHO, ALTO), p["fondo"])
    util = ANCHO - 2 * MARGEN
    f_gancho, l_gancho, tam_g = ajustar(cita["gancho"], "FiraSans-SemiBold.ttf", util, 120, 44, 34, 1.22, 2)
    largo = len(cita["texto_tarjeta"])
    alto_cita = 330 if largo < 100 else 400 if largo < 190 else 490
    f_cita, l_cita, tam_c = ajustar(cita["texto_tarjeta"], "CrimsonText-SemiBold.ttf", util, alto_cita, 78, 40, 1.16, 10)
    paso_g, paso_c = round(tam_g * 1.22), round(tam_c * 1.16)

    lineas_credito = len(partir(r["credito"], fuente("FiraSans-Regular.ttf", 15), util)[:2]) if r else 1
    y_autor = ALTO - 118 - 20 * (lineas_credito - 1)
    y_cita = y_autor - 92 - len(l_cita) * paso_c
    y_gancho = y_cita - 26 - len(l_gancho) * paso_g
    if r:
        alto_foto = max(620, min(ALTO_FOTO_GANCHO, y_gancho + 170))
        foto = ImageEnhance.Brightness(recortar_con_cara(r, ANCHO, alto_foto, y_gancho - 40, 60)).enhance(1.04)
        foto = foto.convert("RGBA")
        corte = max(0.3, (y_gancho - 150) / alto_foto)
        solido = min(0.98, max(corte + 0.1, (y_gancho + 10) / alto_foto))
        foto.alpha_composite(degradado(ANCHO, alto_foto, rgb(p["fondo"]), [(0, 0.0), (corte, 0.0), (solido, 0.86), (1, 1)]))
        foto.alpha_composite(degradado(ANCHO, alto_foto, rgb(p["fondo"]), [(0, 0.88), (0.09, 0.62), (0.2, 0.0), (1, 0.0)]))
        img.paste(foto.convert("RGB"), (0, 0))
    d = ImageDraw.Draw(img)
    con_espaciado(d, (MARGEN, 58), config["nombre_cuenta"].upper(), fuente("FiraSans-Medium.ttf", 24), p["acento"], 4)
    for i, linea in enumerate(l_gancho):
        d.text((MARGEN, y_gancho + i * paso_g), linea, font=f_gancho, fill=p["acento"])
    for i, linea in enumerate(l_cita):
        d.text((MARGEN, y_cita + i * paso_c), linea, font=f_cita, fill=p["texto"])
    f_nombre, l_nombre, _ = ajustar(cita["autor"], "CrimsonText-SemiBold.ttf", util - 230, 60, 46, 32, 1.1, 1)
    d.text((MARGEN, y_autor), l_nombre[0], font=f_nombre, fill=p["texto"], anchor="ls")
    d.text((MARGEN, y_autor + 38), cita["fechas"], font=fuente("FiraSans-Regular.ttf", 26), fill=p["suave"], anchor="ls")
    d.text((ANCHO - MARGEN, y_autor + 38), "Desliza →", font=fuente("FiraSans-SemiBold.ttf", 30), fill=p["acento"],
           anchor="rs")
    if r:
        credito_abajo(d, r["credito"], p)
    return img


def diapositiva_pregunta(cita, estilo, config):
    """Última imagen: la pregunta para conversar y qué encontrará quien siga la cuenta."""
    img, d, p = _lienzo(estilo)
    y_sup = _cabecera_seccion(d, config, p, "Y tú") + 40
    y_inf = ALTO - 330

    def componer(img, d, y):
        y = _parrafo(d, cita["pregunta"], "CrimsonText-SemiBold.ttf", p["texto"], y, 620, 84, 48, 1.16, 8) + 34
        d.text((MARGEN, y), "Cuéntalo en los comentarios", font=fuente("FiraSans-SemiBold.ttf", 34), fill=p["acento"])
        return y + 40

    _centrar(componer, y_sup, y_inf, img)
    d.line([(MARGEN, ALTO - 262), (ANCHO - MARGEN, ALTO - 262)], fill=p["linea"], width=2)
    d.text((MARGEN, ALTO - 186), config.get("usuario_instagram", ""), font=fuente("CrimsonText-SemiBold.ttf", 46),
           fill=p["texto"], anchor="ls")
    d.text((MARGEN, ALTO - 138), config.get("promesa", ""), font=fuente("FiraSans-Regular.ttf", 28), fill=p["suave"],
           anchor="ls")
    return img


# ------------------------------------------------------------ generación

def generar(cita, estilo, salida, config=None):
    config = config or cargar_config()
    p = PALETAS[estilo]
    r = retrato_de(cita)
    estilo = estilo_nitido(r, estilo, config) or estilo
    p = PALETAS[estilo]
    if cita.get("gancho"):
        img = portada_gancho(cita, p, config, r)
    else:
        img = MAQUETAS_CON_FOTO[estilo](cita, p, config, r) if r else solo_texto(cita, p, config)
    salida = Path(salida)
    salida.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(salida, "JPEG", quality=92, optimize=True)
    return salida


# ------------------------------------------------- diapositivas del carrusel

def _cabecera_seccion(d, config, p, titulo):
    util = ANCHO - 2 * MARGEN
    con_espaciado(d, (MARGEN, MARGEN - 8), config["nombre_cuenta"].upper(), fuente("FiraSans-Medium.ttf", 23),
                  p["acento"], 4)
    con_espaciado(d, (MARGEN + util, MARGEN - 6), titulo.upper(), fuente("FiraSans-Regular.ttf", 21), p["suave"], 3,
                  ancla_derecha=True)
    d.line([(MARGEN, MARGEN + 38), (MARGEN + util, MARGEN + 38)], fill=p["linea"], width=2)
    return MARGEN + 40


def _pie_seccion(d, config, p, izquierda):
    y = ALTO - MARGEN + 8
    f = fuente("FiraSans-Regular.ttf", 19)
    d.text((MARGEN, y), izquierda, font=f, fill=p["suave"], anchor="ls")
    d.text((ANCHO - MARGEN, y), config.get("usuario_instagram", ""), font=f, fill=p["suave"], anchor="rs")
    return y - 40


def _etiqueta(d, texto, p, y):
    con_espaciado(d, (MARGEN, y), texto.upper(), fuente("FiraSans-Medium.ttf", 21), p["acento"], 3)
    return y + 42


def _parrafo(d, texto, nombre_fuente, color, y, alto_max, tam_max, tam_min, interlinea=1.32, max_lineas=12):
    util = ANCHO - 2 * MARGEN
    f, lineas, tam = ajustar(texto, nombre_fuente, util, alto_max, tam_max, tam_min, interlinea, max_lineas)
    paso = int(tam * interlinea)
    for linea in lineas:
        d.text((MARGEN, y), linea, font=f, fill=color)
        y += paso
    return y


def _lienzo(estilo):
    p = PALETAS[estilo]
    img = Image.new("RGB", (ANCHO, ALTO), p["fondo"])
    d = ImageDraw.Draw(img)
    if estilo == "papel":
        d.rectangle([34, 34, ANCHO - 34, ALTO - 34], outline=p["linea"], width=3)
    return img, d, p


def _centrar(componer, y_sup, y_inf, img_ref):
    """Mide el bloque en un lienzo de prueba y lo dibuja centrado ópticamente entre y_sup e y_inf."""
    prueba = Image.new("RGB", img_ref.size)
    alto = componer(prueba, ImageDraw.Draw(prueba), 0)
    y0 = y_sup + max(0, int((y_inf - y_sup - alto) * 0.4))
    return componer(img_ref, ImageDraw.Draw(img_ref), y0)


RETRATO_PEQUENO = (280, 350)  # tamaño del retrato en la imagen «Quién fue» (4:5)


def diapositiva_quien(cita, estilo, config, ultima):
    """Segunda imagen: quién fue la persona y qué leer de ella."""
    img, d, p = _lienzo(estilo)
    y_sup = _cabecera_seccion(d, config, p, "Quién fue") + 40
    y_inf = _pie_seccion(d, config, p, "Cada cita, verificada en su fuente original" if ultima
                         else "Desliza: de dónde sale la cita →") - 20
    util = ANCHO - 2 * MARGEN
    r = retrato_de(cita, avisar=False)
    miniatura = None
    if r:
        ancho_r, alto_r = RETRATO_PEQUENO
        miniatura = en_gris(recortar(Image.open(r["ruta"]), ancho_r, alto_r, r["foco"]))

    def componer(img, d, y):
        y_inicio = y
        ancho_texto = util - (RETRATO_PEQUENO[0] + 44 if miniatura else 0)
        if miniatura:
            x_r = ANCHO - MARGEN - RETRATO_PEQUENO[0]
            img.paste(miniatura, (x_r, y))
            y += max(0, (RETRATO_PEQUENO[1] - 230) // 2)  # el nombre, a media altura del retrato
        f_nombre, lineas, tam = ajustar(cita["autor"], "CrimsonText-SemiBold.ttf", ancho_texto, 170, 76, 44, 1.08, 2)
        for linea in lineas:
            d.text((MARGEN, y), linea, font=f_nombre, fill=p["texto"])
            y += int(tam * 1.08)
        y += 18
        f_datos, lineas_datos, tam_datos = ajustar(f"{cita['fechas']} · {cita['disciplina']}", "FiraSans-Regular.ttf",
                                                   ancho_texto, 80, 26, 20, 1.3, 2)
        for linea in lineas_datos:
            d.text((MARGEN, y), linea, font=f_datos, fill=p["suave"])
            y += int(tam_datos * 1.3)
        y += 30
        d.rectangle([MARGEN, y, MARGEN + 72, y + 4], fill=p["acento"])
        y += 46
        if miniatura:
            y = max(y, y_inicio + RETRATO_PEQUENO[1] + 50)
        y = _parrafo(d, cita["bio"], "CrimsonText-Regular.ttf", p["texto"], y, 520, 46, 28)
        y = _etiqueta(d, "Para leer", p, y + 70)
        y = _parrafo(d, obra_recomendada(cita), "CrimsonText-Italic.ttf", p["texto"], y, 110, 40, 28, 1.2, 2) + 10
        d.text((MARGEN, y), f"Texto gratuito en {cita['fuente_nombre']}", font=fuente("FiraSans-Regular.ttf", 23),
               fill=p["suave"])
        return y + 30

    _centrar(componer, y_sup, y_inf, img)
    return img


def diapositiva_origen(cita, estilo, config):
    """Tercera imagen: contexto, texto en su lengua original y dónde se ha verificado."""
    img, d, p = _lienzo(estilo)
    nota = "Traducción: " + config["nombre_cuenta"] if cita.get("tipo_texto") == "traduccion" else "Cita literal"
    if cita.get("nota_traduccion"):
        nota = "Traducción hecha a partir de una versión intermedia (detalles en la descripción)"
    y_sup = _cabecera_seccion(d, config, p, "De dónde sale") + 40
    y_inf = _pie_seccion(d, config, p, nota) - 20
    traduccion = cita.get("tipo_texto") == "traduccion"

    def componer(img, d, y):
        if cita.get("contexto"):
            y = _etiqueta(d, "Contexto", p, y)
            y = _parrafo(d, cita["contexto"], "CrimsonText-Regular.ttf", p["texto"], y,
                         300 if traduccion else 420, 36 if traduccion else 50, 26) + 50
        if traduccion:
            sin_contexto = not cita.get("contexto")
            y = _etiqueta(d, f"Texto original ({idioma_de(cita)})", p, y)
            y = _parrafo(d, f"«{cita['texto_original']}»", "CrimsonText-Italic.ttf", p["texto"], y, 380,
                         50 if sin_contexto else 44, 26) + 50
            if sin_contexto:  # sin contexto, se muestra también la traducción para comparar
                y = _etiqueta(d, "Nuestra traducción", p, y)
                y = _parrafo(d, f"«{cita['texto_tarjeta']}»", "CrimsonText-Regular.ttf", p["suave"], y, 300,
                             40, 26) + 50
        y = _etiqueta(d, "Verificado palabra por palabra en", p, y + 20)
        y = _parrafo(d, cita["fuente_nombre"], "CrimsonText-SemiBold.ttf", p["texto"], y, 90, 36, 26, 1.2, 2) + 8
        detalle = cita["obra"] + (f", {cita['localizacion']}" if cita.get("localizacion") else "")
        return _parrafo(d, detalle, "FiraSans-Regular.ttf", p["suave"], y, 70, 22, 18, 1.3, 2)

    _centrar(componer, y_sup, y_inf, img)
    return img


def generar_carrusel(cita, estilo, carpeta, config=None):
    """Genera las imágenes de la publicación. Devuelve (rutas, estilo usado)."""
    config = config or cargar_config()
    carpeta = Path(carpeta)
    r = retrato_de(cita, avisar=False)
    estilo = estilo_nitido(r, estilo, config) or estilo
    rutas = [generar(cita, estilo, carpeta / f"{cita['id']}.jpg", config)]
    if config.get("carrusel", True):
        con_origen = hay_diapositiva_origen(cita)
        diapositivas = [diapositiva_quien(cita, estilo, config, ultima=not con_origen)]
        if con_origen:
            diapositivas.append(diapositiva_origen(cita, estilo, config))
        if cita.get("pregunta"):
            diapositivas.append(diapositiva_pregunta(cita, estilo, config))
        for n, img in enumerate(diapositivas, start=2):
            ruta = carpeta / f"{cita['id']}-{n}.jpg"
            img.save(ruta, "JPEG", quality=92, optimize=True)
            rutas.append(ruta)
    return rutas, estilo


if __name__ == "__main__":
    # Uso: python scripts/tarjeta.py [carpeta_salida]  -> genera una vista previa de cada cita
    destino = Path(sys.argv[1] if len(sys.argv) > 1 else "vista_previa")
    cfg = cargar_config()
    for i, c in enumerate(cargar_citas()):
        estilo = cfg["estilos"][i % len(cfg["estilos"])]
        print(*generar_carrusel(c, estilo, destino, cfg)[0])
