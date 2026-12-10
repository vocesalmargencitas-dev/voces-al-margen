"""Funciones compartidas: datos, verificación de citas y textos para Instagram."""
import datetime as dt
import html
import json
import os
import re
import unicodedata
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
RUTA_CITAS = RAIZ / "data" / "citas.json"
RUTA_CONFIG = RAIZ / "config.json"

IDIOMAS = {
    "es": "español", "en": "inglés", "fr": "francés", "de": "alemán",
    "it": "italiano", "pt": "portugués", "la": "latín", "ca": "catalán",
    "gl": "gallego", "nl": "neerlandés", "ru": "ruso",
}

ESTADOS = ("pendiente", "verificada", "rechazada", "publicada")


def cargar_config():
    return json.loads(RUTA_CONFIG.read_text(encoding="utf-8"))


def cargar_citas():
    return json.loads(RUTA_CITAS.read_text(encoding="utf-8"))


def guardar_citas(citas):
    RUTA_CITAS.write_text(json.dumps(citas, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def ahora_iso():
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


# ---------------------------------------------------------------- verificación

AGENTE = "VocesAlMargenVerificador/1.0 (cuenta educativa de citas; verificacion de fuentes)"


def descargar(url, timeout=45):
    import requests
    r = requests.get(url, headers={"User-Agent": AGENTE, "Accept-Language": "es,en;q=0.8"},
                     timeout=timeout, allow_redirects=True)
    r.raise_for_status()
    if not r.encoding or r.encoding.lower() == "iso-8859-1":
        r.encoding = r.apparent_encoding
    return r.text


def html_a_texto(contenido):
    if "<" not in contenido[:2000] and "</" not in contenido:
        return contenido
    contenido = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", contenido)
    contenido = re.sub(r"(?s)<!--.*?-->", " ", contenido)
    contenido = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</li>|</h\d>", "\n", contenido)
    contenido = re.sub(r"(?s)<[^>]+>", " ", contenido)
    return html.unescape(contenido)


def palabras(texto):
    """Normaliza (ligaduras, s larga, guiones de fin de línea) y devuelve la lista de palabras."""
    texto = unicodedata.normalize("NFKC", texto).replace("­", "")
    texto = re.sub(r"(\w)-[ \t]*\r?\n[ \t]*(\w)", r"\1\2", texto)
    texto = texto.replace("_", " ")
    return re.findall(r"\w+", texto.lower())


def fragmentos(texto_original):
    """Una cita puede omitir partes con […]; cada fragmento debe aparecer, en orden."""
    partes = re.split(r"\[\s*(?:…|\.\.\.)\s*\]", texto_original)
    return [p for p in (x.strip() for x in partes) if palabras(p)]


def buscar_en_texto(texto_original, texto_fuente):
    """Devuelve (True, contexto) si todos los fragmentos aparecen palabra por palabra y en orden."""
    fuente = palabras(texto_fuente)
    unida = " " + " ".join(fuente) + " "
    pos = 0
    contexto = ""
    for frag in fragmentos(texto_original):
        aguja = " " + " ".join(palabras(frag)) + " "
        i = unida.find(aguja, pos)
        if i < 0:
            return False, ""
        if not contexto:
            antes = unida[:i].split()[-12:]
            despues = unida[i:].split()[len(aguja.split()): len(aguja.split()) + 12]
            contexto = " ".join(antes + ["[" + aguja.strip() + "]"] + despues)
        pos = i + len(aguja) - 1
    return True, contexto


def verificar_cita(cita):
    """Comprueba la cita contra cada URL de verificación. Devuelve un dict con el resultado."""
    errores = []
    for url in cita.get("urls_verificacion", []):
        try:
            texto = html_a_texto(descargar(url))
        except Exception as e:  # noqa: BLE001
            errores.append(f"{url}: no se pudo descargar ({e.__class__.__name__}: {e})"[:300])
            continue
        ok, contexto = buscar_en_texto(cita["texto_original"], texto)
        if ok:
            return {"ok": True, "fecha": ahora_iso(), "url": url, "contexto": contexto}
        errores.append(f"{url}: el texto no aparece palabra por palabra")
    return {"ok": False, "fecha": ahora_iso(), "errores": errores}


# ------------------------------------------------------------ textos de salida

def linea_obra(cita):
    obra = cita["obra"]
    return f"{obra} ({cita['anio_obra']})" if cita.get("anio_obra") else obra


def nota_traduccion(cita, config):
    if cita.get("tipo_texto") != "traduccion":
        return ""
    if cita.get("nota_traduccion"):
        return cita["nota_traduccion"]
    idioma = IDIOMAS.get(cita.get("idioma", ""), cita.get("idioma", ""))
    return f"Traducción del {idioma}: {config['nombre_cuenta']}."


def pie_tarjeta(cita, config):
    if cita.get("tipo_texto") == "traduccion":
        idioma = IDIOMAS.get(cita.get("idioma", ""), cita.get("idioma", ""))
        return f"Traducción del {idioma} · Original y fuente en la descripción"
    return "Texto original · Fuente en la descripción"


def pie_de_foto(cita, config, credito_retrato=""):
    partes = [f"«{cita['texto_tarjeta']}»", "",
              f"— {cita['autor']} ({cita['fechas']}), {linea_obra(cita)}."]
    if cita.get("contexto"):
        partes += ["", cita["contexto"]]
    partes += ["", cita["bio"]]
    if cita.get("tipo_texto") == "traduccion":
        idioma = IDIOMAS.get(cita.get("idioma", ""), cita.get("idioma", ""))
        partes += ["", f"Texto original ({idioma}): «{cita['texto_original']}»",
                   nota_traduccion(cita, config)]
    fuente = f"Fuente: {cita['obra']}"
    if cita.get("localizacion"):
        fuente += f", {cita['localizacion']}"
    if credito_retrato:
        partes += ["", credito_retrato]
        if re.search(r"\bBY[\s-]*SA\b", credito_retrato, re.I):
            partes += ["Esta tarjeta se comparte con licencia CC BY-SA 4.0, como exige la licencia de la foto."]
    partes += ["", fuente + ".",
               f"Texto verificado palabra por palabra en: {cita['fuente_nombre']} — {cita['fuente_url']}"]
    etiquetas = list(dict.fromkeys(config.get("hashtags_fijos", []) + cita.get("etiquetas", [])))[:20]
    partes += ["", " ".join(etiquetas)]
    texto = "\n".join(partes)
    return texto[:2200]


def texto_alternativo(cita, con_retrato=False):
    tipo = "Tarjeta con retrato y" if con_retrato else "Tarjeta tipográfica con"
    return (f"{tipo} una cita de {cita['autor']} ({cita['fechas']}), "
            f"{linea_obra(cita)}: «{cita['texto_tarjeta']}»")[:1000]
