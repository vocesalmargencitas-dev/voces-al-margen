"""Funciones compartidas: datos, verificación de citas y textos para Instagram."""
import datetime as dt
import hashlib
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


MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
         "octubre", "noviembre", "diciembre")
RUTA_EFEMERIDES = RAIZ / "data" / "efemerides.json"


def idioma_de(cita):
    return IDIOMAS.get(cita.get("idioma", ""), cita.get("idioma", ""))


def fecha_texto(fecha, con_anio=False):
    texto = f"{fecha.day} de {MESES[fecha.month - 1]}"
    return f"{texto} de {fecha.year}" if con_anio else texto


# ---------------------------------------------------------- efemérides y actualidad

def hoy_local(config):
    """Fecha de hoy en la zona horaria de la cuenta (por defecto, España peninsular)."""
    from zoneinfo import ZoneInfo
    return dt.datetime.now(ZoneInfo(config.get("zona_horaria", "Europe/Madrid"))).date()


def cargar_efemerides():
    if not RUTA_EFEMERIDES.exists():
        return {}
    return {k: v for k, v in json.loads(RUTA_EFEMERIDES.read_text(encoding="utf-8")).items()
            if not k.startswith("_")}


def fecha_del_dia(dia, anio):
    """Fecha de un día internacional en un año: fija (MM-DD) o por regla (n-ésimo día de la semana del mes)."""
    if "fecha" in dia:
        mes, d = (int(x) for x in dia["fecha"].split("-"))
        return dt.date(anio, mes, d)
    mes, dia_semana, orden = dia["regla"]
    primero = dt.date(anio, mes, 1)
    return primero + dt.timedelta(days=(dia_semana - primero.weekday()) % 7 + 7 * (orden - 1))


def _cuando(fecha, hoy):
    if fecha == hoy:
        return "Hoy"
    if fecha == hoy + dt.timedelta(days=1):
        return "Mañana"
    return "El"


def efemerides_de(cita, hoy, config, desde=0, hasta=None):
    """Efemérides de la cita entre hoy+desde y hoy+hasta (días, ambos incluidos).

    Cuentan: los días internacionales de su campo «dias», los aniversarios redondos de nacimiento o muerte
    (múltiplos de 25 años, o de 10 a partir de 100) y cualquier aniversario que caiga justo hoy.
    """
    hasta = config.get("ventana_efemerides_dias", 3) - 1 if hasta is None else hasta
    encontradas = []
    for n in range(desde, hasta + 1):
        fecha = hoy + dt.timedelta(days=n)
        cuando = _cuando(fecha, hoy)
        for clave, dia in cargar_efemerides().items():
            if clave in cita.get("dias", []) and fecha_del_dia(dia, fecha.year) == fecha:
                inicio = f"{cuando}, {fecha_texto(fecha)}," if cuando != "El" else f"El {fecha_texto(fecha)}"
                encontradas.append({"fecha": fecha.isoformat(), "tipo": "dia", "clave": clave,
                                    "hashtag": dia.get("hashtag"), "texto": f"{inicio} es {dia['nombre']}."})
        for evento, verbo_pasado, sustantivo in (("nacimiento", "nació", "nacimiento"),
                                                 ("muerte", "murió", "muerte")):
            iso = (cita.get("aniversarios") or {}).get(evento)
            if not iso:
                continue
            original = dt.date.fromisoformat(iso)
            if (original.month, original.day) != (fecha.month, fecha.day):
                continue
            anios = fecha.year - original.year
            redondo = anios > 0 and (anios % 25 == 0 or (anios >= 100 and anios % 10 == 0))
            if fecha == hoy:
                texto = f"Un día como hoy, el {fecha_texto(original, True)}, {verbo_pasado} {cita['autor']}."
                if redondo:
                    texto += f" Se cumplen {anios} años."
            elif redondo:
                inicio = "Mañana" if cuando == "Mañana" else f"El {fecha_texto(fecha)}"
                texto = f"{inicio} se cumplen {anios} años del {sustantivo} de {cita['autor']}."
            else:
                continue
            encontradas.append({"fecha": fecha.isoformat(), "tipo": evento, "anios": anios, "redondo": redondo,
                                "hashtag": None, "texto": texto})
    return encontradas


def efemeride_para_publicar(cita, hoy, config):
    """La efeméride que justifica publicar hoy esta cita (dentro de la ventana), o None."""
    candidatas = efemerides_de(cita, hoy, config)
    # primero las de hoy, luego los aniversarios redondos, luego los días internacionales
    candidatas.sort(key=lambda e: (e["fecha"], 0 if e["tipo"] != "dia" else 1))
    return candidatas[0] if candidatas else None


def efemeride_proxima(cita, hoy, config):
    """Una efeméride que llega después de la ventana de hoy, dentro del horizonte de reserva (o None).

    También cuenta un aniversario cualquiera que caiga exactamente en un próximo día de publicación.
    """
    ventana = config.get("ventana_efemerides_dias", 3)
    horizonte = config.get("reserva_efemerides_dias", 12)
    proximas = [e for e in efemerides_de(cita, hoy, config, ventana, horizonte)
                if e["tipo"] == "dia" or e.get("redondo")]
    dias_publicacion = config.get("dias_publicacion", [])
    for n in range(ventana, horizonte + 1):
        fecha = hoy + dt.timedelta(days=n)
        if fecha.weekday() in dias_publicacion:
            proximas += [e for e in efemerides_de(cita, fecha, config, 0, 0) if e["tipo"] != "dia"]
    proximas.sort(key=lambda e: e["fecha"])
    return proximas[0] if proximas else None


def actualidad_vigente(cita, hoy):
    a = cita.get("actualidad")
    if not a or not a.get("hasta"):
        return None
    try:
        return a if dt.date.fromisoformat(a["hasta"]) >= hoy else None
    except ValueError:
        return None


# --------------------------------------------------------------- hashtags

def hashtag_de_nombre(nombre):
    base = unicodedata.normalize("NFKD", nombre).encode("ascii", "ignore").decode()
    return "#" + "".join(p[:1].upper() + p[1:] for p in re.findall(r"[A-Za-z0-9]+", base))


def hashtags_para(cita, config, contexto=None):
    """Como máximo 5 (límite de Instagram desde diciembre de 2025): marca, contexto del día, autoría y tema."""
    maximo = config.get("max_hashtags", 5)
    lista = list(config.get("hashtags_fijos", []))
    if contexto and contexto.get("hashtag"):
        lista.append(contexto["hashtag"])
    lista.append(cita.get("hashtag_autor") or hashtag_de_nombre(cita["autor"]))
    lista += cita.get("etiquetas", [])
    vistos, final = set(), []
    for h in lista:
        clave = h.lower()
        if clave not in vistos:
            vistos.add(clave)
            final.append(h)
    return final[:maximo]


# ------------------------------------------------------------------ textos

def hay_diapositiva_origen(cita):
    return cita.get("tipo_texto") == "traduccion" or bool(cita.get("contexto"))


def pie_tarjeta(cita, config):
    traduccion = cita.get("tipo_texto") == "traduccion"
    origen = f"Traducción del {idioma_de(cita)}" if traduccion else "Texto original"
    if config.get("carrusel", True):
        return f"{origen} · Desliza: quién fue y qué leer →"
    return f"{origen} · {'Original y fuente' if traduccion else 'Fuente'} en la descripción"


LLAMADAS = (
    "Si te ha descubierto a alguien, compártela con quien también le pueda interesar.",
    "Guárdala para volver a ella con calma.",
    "Si conoces a alguien a quien le haría pensar, envíasela.",
    "Guárdala si quieres leer la obra más adelante.",
)


def llamada_de(cita):
    n = int(hashlib.sha1(cita["id"].encode()).hexdigest(), 16)
    return LLAMADAS[n % len(LLAMADAS)]


def obra_recomendada(cita):
    """Lo que se recomienda leer: el campo «lectura» si existe (p. ej., el libro que contiene una carta)."""
    return cita.get("lectura") or linea_obra(cita)


def linea_lectura(cita):
    idioma = idioma_de(cita)
    en_idioma = f" (en {idioma})" if cita.get("idioma") != "es" and idioma not in cita["fuente_nombre"] else ""
    return (f"Para leer: {obra_recomendada(cita)}. Puedes leer el texto gratis{en_idioma} "
            f"en {cita['fuente_nombre']}; enlace abajo.")


def pie_de_foto(cita, config, credito_retrato="", contexto=None, reel=False):
    """Texto de la publicación. «contexto» es una efeméride o la actualidad que justifica publicarla hoy.

    Instagram solo enseña la primera línea antes de «más», y esa línea también cuenta para la búsqueda: por eso
    empieza situando la cita (campo «gancho») y nombrando a la persona. El texto en su lengua original va en las
    imágenes; aquí solo se añade en los Reels, que no las tienen."""
    gancho = cita.get("gancho")
    bloques = []
    if gancho:
        cierre = "" if gancho[-1] in ".?!»" else "."
        bloques.append(("gancho", [f"{gancho}{cierre} {cita['autor']} ({cita['fechas']})."]))
        bloques.append(("cita", [f"«{cita['texto_tarjeta']}»"]))
    else:
        bloques.append(("cita", [f"«{cita['texto_tarjeta']}»", "",
                                 f"— {cita['autor']} ({cita['fechas']}), {linea_obra(cita)}."]))
    if contexto and contexto.get("texto"):
        bloques.append(("hoy", [contexto["texto"]]))
    if cita.get("contexto"):
        bloques.append(("contexto", [cita["contexto"]]))
    if cita.get("pregunta"):
        bloques.append(("pregunta", [f"💬 {cita['pregunta']}"]))
    bloques.append(("bio", [f"Quién fue: {cita['bio']}"]))
    if reel and cita.get("tipo_texto") == "traduccion":
        bloques.append(("original", [f"Texto original ({idioma_de(cita)}): «{cita['texto_original']}»"]))
    bloques.append(("llamada", [llamada_de(cita)]))
    fuente = f"Fuente: {linea_obra(cita)}"
    if cita.get("localizacion"):
        fuente += f", {cita['localizacion']}"
    lineas = [fuente.rstrip(".") + ".",
              f"Cita comprobada palabra por palabra. Texto completo gratis en {cita['fuente_nombre']}: {cita['fuente_url']}"]
    if cita.get("lectura"):
        lineas.append(f"Para seguir leyendo: {cita['lectura']}.")
    if cita.get("tipo_texto") == "traduccion":
        lineas.append(nota_traduccion(cita, config))
    if credito_retrato:
        lineas.append(credito_retrato + ".")
        if re.search(r"\bBY[\s-]*SA\b", credito_retrato, re.I):
            lineas.append("Esta publicación se comparte con licencia CC BY-SA 4.0, como exige la licencia de la foto.")
    bloques.append(("fuente", lineas))
    bloques.append(("hashtags", [" ".join(hashtags_para(cita, config, contexto))]))

    def unir(bs):
        return "\n\n".join("\n".join(l for l in lineas if l is not None) for _, lineas in bs)

    texto = unir(bloques)
    for prescindible in ("original", "llamada", "contexto"):  # si no cabe en 2.200 caracteres
        if len(texto) <= 2200:
            break
        bloques = [b for b in bloques if b[0] != prescindible]
        texto = unir(bloques)
    return texto[:2200]


def texto_alternativo(cita, con_retrato=False):
    tipo = "Tarjeta con retrato y" if con_retrato else "Tarjeta tipográfica con"
    return (f"{tipo} una cita de {cita['autor']} ({cita['fechas']}), "
            f"{linea_obra(cita)}: «{cita['texto_tarjeta']}»")[:1000]


def texto_alternativo_quien(cita, con_retrato=False):
    inicio = "Retrato en blanco y negro y biografía. " if con_retrato else ""
    return (f"{inicio}Quién fue {cita['autor']} ({cita['fechas']}), {cita['disciplina'].lower()}: {cita['bio']} "
            f"Para leer: {obra_recomendada(cita)}, gratis en {cita['fuente_nombre']}.")[:1000]


def texto_alternativo_origen(cita):
    partes = [f"De dónde sale la cita de {cita['autor']}."]
    if cita.get("contexto"):
        partes.append(cita["contexto"])
    if cita.get("tipo_texto") == "traduccion":
        partes.append(f"Texto original en {idioma_de(cita)}: «{cita['texto_original']}»")
    partes.append(f"Verificado palabra por palabra en {cita['fuente_nombre']}.")
    return " ".join(partes)[:1000]


def texto_alternativo_pregunta(cita):
    return f"Pregunta para conversar: {cita['pregunta']}"


def textos_alternativos(cita, con_retrato=False):
    """Un texto alternativo por imagen, en el mismo orden que genera tarjeta.generar_carrusel."""
    alts = [texto_alternativo(cita, con_retrato), texto_alternativo_quien(cita, con_retrato)]
    if hay_diapositiva_origen(cita):
        alts.append(texto_alternativo_origen(cita))
    if cita.get("pregunta"):
        alts.append(texto_alternativo_pregunta(cita))
    return alts
