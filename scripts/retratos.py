#!/usr/bin/env python3
"""Busca retratos en Europeana, Library of Congress, Wellcome y Commons.

Uso: python scripts/retratos.py [--prueba]
--prueba inspecciona candidatos sin descargar ni escribir archivos.
"""

import argparse
import html
import io
import json
import os
import re
import sys
import time
import unicodedata
from pathlib import Path
from urllib.parse import quote

import requests
from PIL import Image, ImageOps

RAIZ = Path(__file__).resolve().parents[1]
# --prueba no debe crear bytecode ni modificar el árbol del proyecto.
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from tarjeta import RETRATOS, EXTENSIONES, slug_autor, escribir_faltan  # noqa: E402
from comun import cargar_citas  # noqa: E402

WIKIDATA_API = "https://www.wikidata.org/w/api.php"
COMMONS_API = "https://commons.wikimedia.org/w/api.php"
EUROPEANA_API = "https://api.europeana.eu/record/v2/search.json"
LOC_API = "https://www.loc.gov/photos/"
WELLCOME_API = "https://api.wellcomecollection.org/catalogue/v2/images"
PAUSA_MINIMA = 1.0
MAX_REINTENTOS = 5
DIAGNOSTICOS = []


def crear_sesion():
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    contacto = "https://github.com/" + repo if repo else "https://github.com/"
    sesion = requests.Session()
    sesion.headers.update({
        "User-Agent": f"Voces-al-margen-retratos/2.0 ({contacto})",
        "Accept": "application/json, image/*;q=0.9, */*;q=0.8",
    })
    return sesion


class ClienteAPI:
    """Sesión compartida con límite global de una petición por segundo."""
    def __init__(self):
        self.sesion = crear_sesion()
        self.ultima_peticion = 0.0

    def get(self, url, params=None, headers=None):
        for intento in range(MAX_REINTENTOS):
            espera = PAUSA_MINIMA - (time.monotonic() - self.ultima_peticion)
            if espera > 0:
                time.sleep(espera)
            self.ultima_peticion = time.monotonic()
            try:
                respuesta = self.sesion.get(url, params=params, headers=headers, timeout=40)
            except requests.RequestException:
                if intento == MAX_REINTENTOS - 1:
                    raise
                time.sleep(2 ** intento)
                continue
            if respuesta.status_code == 429 or 500 <= respuesta.status_code <= 599:
                if intento == MAX_REINTENTOS - 1:
                    respuesta.raise_for_status()
                retry_after = respuesta.headers.get("Retry-After")
                try:
                    demora = float(retry_after) if retry_after else 2 ** intento
                except (TypeError, ValueError):
                    demora = 2 ** intento
                time.sleep(max(demora, 2 ** intento))
                continue
            respuesta.raise_for_status()
            return respuesta
        raise RuntimeError("Se agotaron los reintentos de la API")


def normalizar(texto):
    texto = unicodedata.normalize("NFKD", str(texto or ""))
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", texto.casefold()).strip()


def limpiar_html(valor):
    if isinstance(valor, (list, tuple)):
        valor = " ".join(str(x) for x in valor)
    valor = html.unescape(str(valor or ""))
    valor = re.sub(r"<\s*br\s*/?>", " ", valor, flags=re.I)
    valor = re.sub(r"<[^>]+>", " ", valor)
    return re.sub(r"\s+", " ", valor).strip()


def contiene_persona_en_asunto(valores, autor):
    """Solo considera campos explícitos de asunto/depicción, nunca el texto de búsqueda."""
    esperado = normalizar(autor)
    if not esperado:
        return False
    if not isinstance(valores, (list, tuple, set)):
        valores = [valores]
    def etiquetas(valor):
        if isinstance(valor, dict):
            salida = []
            for clave in ("label", "name", "value"):
                if valor.get(clave):
                    salida.append(str(valor[clave]))
            for clave in ("concepts", "subjects", "depicts"):
                if valor.get(clave):
                    salida.extend(etiquetas(valor[clave]))
            return salida
        if isinstance(valor, (list, tuple, set)):
            salida = []
            for elemento in valor:
                salida.extend(etiquetas(elemento))
            return salida
        return [str(valor)] if valor else []

    valores = etiquetas(valores)
    for valor in valores:
        etiqueta = normalizar(valor)
        if etiqueta == esperado or etiqueta.startswith(esperado + " ") or etiqueta.endswith(" " + esperado):
            return True
        # Encabezamientos de autoridad de bibliotecas suelen invertir el orden:
        # «Apellido, Nombre, fechas». Exige que estén todos los componentes del nombre.
        tokens = [t for t in esperado.split() if len(t) > 1]
        if tokens and all(re.search(r"\b" + re.escape(token) + r"\b", etiqueta) for token in tokens):
            return True
    return False


def anio_nacimiento(cita):
    m = re.search(r"(?<!\d)(\d{3,4})(?!\d)", str(cita.get("fechas", "")))
    return int(m.group(1)) if m else None


def anios_wikidata(claims, propiedad):
    anios = set()
    for declaracion in claims.get(propiedad, []):
        try:
            fecha = declaracion["mainsnak"]["datavalue"]["value"]["time"]
            anios.add(int(fecha[1:5]))
        except (KeyError, IndexError, TypeError, ValueError):
            continue
    return anios


def fecha_anio(valor):
    """Año máximo explícito de una fecha/rango; None si no se puede determinar."""
    if isinstance(valor, (list, tuple)):
        anios = [fecha_anio(v) for v in valor]
        anios = [a for a in anios if a is not None]
        return max(anios) if anios else None
    if isinstance(valor, dict):
        valor = valor.get("label") or valor.get("value") or valor.get("date") or ""
    m = re.findall(r"(?<!\d)(1[0-9]{3}|20[0-9]{2}|21[0-9]{2})(?!\d)", str(valor or ""))
    return max(map(int, m)) if m else None


def categoria_licencia(declaracion, anio_objeto=None):
    """Clasifica una declaración de derechos en libre/sa/sin_restricciones/nc/rechazada."""
    texto = limpiar_html(declaracion).strip()
    t = texto.casefold().replace("‐", "-").replace("–", "-")
    if not t:
        return "rechazada"

    # Las exclusiones tienen prioridad incluso si la declaración contiene también CC BY.
    if (re.search(r"\bnd\b", t) or "by-nd" in t or "no derivatives" in t
            or "fair use" in t or "fair-use" in t
            or "all rights reserved" in t or "in copyright" in t
            or "copyright not evaluated" in t):
        return "rechazada"

    if (re.search(r"\bnc\b", t) or "non-commercial" in t or "noncommercial" in t
            or "non commercial" in t or "non-commercial use only" in t):
        return "nc"

    if ("free art license" in t or "licence art libre" in t
            or "by-sa" in t
            or re.search(r"\bsa\b", t) and ("cc" in t or "creative commons" in t)):
        return "sa"

    if ("public domain" in t or "public-domain" in t or "public domain mark" in t
            or re.search(r"\bpdm\b", t) or re.search(r"\bcc0\b", t)
            or "creativecommons.org/publicdomain/zero" in t
            or "creativecommons.org/publicdomain/mark" in t or "publicdomain/mark" in t
            or "open government licence" in t or "open government license" in t
            or "nationalarchives.gov.uk/doc/open-government-licence" in t
            or "licence ouverte" in t or "licence-ouverte" in t
            or "etalab.gouv.fr/licence-ouverte" in t):
        return "libre"

    if ("no known restrictions" in t or "no known copyright restrictions" in t
            or "no known copyright restrictions" in t):
        return "sin_restricciones" if anio_objeto is not None and anio_objeto < 1900 else "rechazada"

    # CC BY sin SA/NC/ND: cualquier versión, incluida la URI oficial.
    if (re.search(r"\bcc\s*by(?:\s|[-/]?)(?:1\.0|2\.0|2\.5|3\.0|4\.0|\d+(?:\.\d+)?)\b", t)
            or re.fullmatch(r"cc\s*by", t)
            or re.fullmatch(r"cc-by(?:-[0-9.]+)?", t)
            or "creativecommons.org/licenses/by/" in t):
        return "libre"
    return "rechazada"


def permitir_categoria(categoria, permitir_nc):
    return categoria in {"libre", "sa", "sin_restricciones"} or (categoria == "nc" and permitir_nc)


def motivo_contenido(texto):
    t = limpiar_html(texto).casefold()
    dudosa = (
        "possibly", "presumably", "presumed", "attributed", "posiblemente",
        "atribuido", "supuesto", "présumé", "présumée", "attribué", "attribuée",
        "supposé", "supposée", "vermutlich",
    )
    for palabra in dudosa:
        if re.search(r"\b" + re.escape(palabra) + r"\b", t):
            return f"descripción con identidad dudosa ({palabra})."
    prohibidas = (
        "ai-generated", "ai generated", "generated by ai", "generated with ai",
        "artificial intelligence generated", "reconstruction", "reconstructed portrait",
        "artist's impression", "artists impression", "modern illustration",
        "digital illustration", "contemporary illustration", "statue", "bust",
        "plaque", "sculpture", "monument", "unknown woman", "unknown man",
        "formerly known as", "formerly believed to be", "mujer desconocida",
        "hombre desconocido", "antes identificada como", "anteriormente identificada como",
        "reconstrucción", "reconstruccion", "ilustración moderna", "ilustracion moderna",
        "imagen generada por ia", "generada por inteligencia artificial", "estatua",
        "busto", "placa", "escultura",
    )
    for palabra in prohibidas:
        if palabra in t:
            return f"descripción incompatible ({palabra})."
    return None


def parece_retrato(texto):
    t = limpiar_html(texto).casefold()
    retrato = any(x in t for x in ("portrait", "portraits", "retrato", "ritratto", "porträt", "portraiture"))
    medio = any(x in t for x in (
        "photograph", "photography", "photo", "painting", "painted", "oil on",
        "engraving", "etching", "lithograph", "print", "drawing", "watercolour",
        "watercolor", "pencil", "photographic", "fotografía", "fotografia",
        "pintura", "grabado", "dibujo", "litografía", "litografia",
    ))
    return retrato and medio


def config_permitir_nc():
    try:
        with (RAIZ / "config.json").open(encoding="utf-8") as f:
            return json.load(f).get("permitir_retratos_nc") is True
    except (OSError, ValueError, TypeError):
        return False


def buscar_entidad_wikidata(cliente, cita):
    respuesta = cliente.get(WIKIDATA_API, {
        "action": "wbsearchentities", "search": cita["autor"],
        "language": "en", "uselang": "en", "type": "item",
        "limit": 20, "format": "json",
    }).json()
    ids = list(dict.fromkeys(r["id"] for r in respuesta.get("search", []) if r.get("id")))
    if not ids:
        return None, "Wikidata no devuelve entidades para ese nombre."
    entidades = {}
    for inicio in range(0, len(ids), 50):
        datos = cliente.get(WIKIDATA_API, {
            "action": "wbgetentities", "ids": "|".join(ids[inicio:inicio + 50]),
            "props": "claims|labels", "languages": "en|es", "format": "json",
        }).json()
        entidades.update(datos.get("entities", {}))
    muerte = int(cita["fallecimiento"])
    nacimiento = anio_nacimiento(cita)
    validas = []
    for entidad_id, entidad in entidades.items():
        claims = entidad.get("claims", {})
        if muerte not in anios_wikidata(claims, "P570"):
            continue
        if nacimiento is not None and nacimiento not in anios_wikidata(claims, "P569"):
            continue
        validas.append((entidad_id, claims))
    if len(validas) > 1:
        return None, "identidad ambigua en Wikidata: " + ", ".join(x[0] for x in validas)
    if not validas:
        return None, f"ninguna entidad Wikidata coincide con fallecimiento={muerte}" + (f" y nacimiento={nacimiento}" if nacimiento else "")
    entidad_id, claims = validas[0]
    p18 = claims.get("P18", [])
    if not p18:
        return None, f"la entidad {entidad_id} no tiene imagen principal P18"
    archivo = p18[0].get("mainsnak", {}).get("datavalue", {}).get("value")
    if not archivo:
        return None, f"P18 de {entidad_id} no contiene un nombre de archivo"
    return {"id": entidad_id, "archivo": archivo}, None


def registrar_candidato(base, motivo=None):
    DIAGNOSTICOS.append({
        "fuente": base.get("fuente", "fuente desconocida"),
        "licencia": base.get("licencia") or "desconocida",
        "categoria": base.get("categoria") or "rechazada",
        "autor": base.get("autor") or "autoría desconocida",
        "origen": base.get("origen") or "—",
        "motivo": motivo,
    })


def normalizar_autoria(valor):
    """Unifica las variantes habituales de autoría desconocida."""
    texto = limpiar_html(valor)
    normalizado = normalizar(texto)
    if (normalizado in {"unknown", "anonymous", "desconocido", "autor desconocido", "autoria desconocida"}
            or re.fullmatch(r"(?:unknown author\s*)+", normalizado)
            or re.fullmatch(r"(?:anonymous\s*)+", normalizado)):
        return "autoría desconocida"
    return texto or "autoría desconocida"


def parece_pagina_impresa(texto):
    """Detecta fichas que describen una página editorial, no un retrato aislado."""
    t = normalizar(texto)
    patrones = (
        r"\b(page|pagina) (of|de) (a )?(book|magazine|journal|newspaper|periodical)\b",
        r"\b(book|magazine|journal|newspaper|periodical) page\b",
        r"\b(printed|scanned) page\b",
        r"\b(page|pagina) (from|taken from|extraida de|procedente de)\b",
        r"\b(illustrated book|illustrated magazine|revista ilustrada|libro ilustrado)\b",
    )
    return any(re.search(patron, t) for patron in patrones)


def es_pintura_o_grabado(texto):
    t = normalizar(texto)
    terminos = (
        "painting", "painted", "oil on", "watercolour", "watercolor", "engraving",
        "etching", "lithograph", "woodcut", "intaglio", "pintura", "oleo", "grabado",
        "aguafuerte", "litografia", "xilografia",
    )
    return any(termino in t for termino in terminos)


def comprobar_resolucion(cliente, retrato):
    """Descarga la imagen y la acepta solo si ambos lados alcanzan 1000 px."""
    respuesta = cliente.get(retrato["imagen_url"], headers={"Accept": "image/*,*/*;q=0.8"})
    contenido = respuesta.content
    with Image.open(io.BytesIO(contenido)) as imagen:
        ancho, alto = imagen.size
        if min(ancho, alto) < 1000:
            return False, f"resolución insuficiente ({ancho}×{alto}; mínimo 1000 px en el lado menor)"
    retrato["_imagen_bytes"] = contenido
    retrato["_dimensiones"] = (ancho, alto)
    return True, None


def candidato(base, autor, permitir_nc):
    """Normaliza y aplica filtros comunes; devuelve candidato o motivo de descarte."""
    fecha = fecha_anio(base.get("fecha"))
    licencia = limpiar_html(base.get("licencia", "")).strip()
    licencia_url = limpiar_html(base.get("licencia_url", "")).strip()
    # Algunas APIs solo exponen la declaración de derechos como URI.
    declaracion = " ".join(x for x in (licencia, licencia_url) if x)
    categoria = categoria_licencia(declaracion, fecha)
    if not licencia and licencia_url:
        # Conserva la declaración exacta disponible para el crédito.
        base["licencia"] = licencia_url
    base["fecha_anio"] = fecha
    base["categoria"] = categoria

    def descartar(motivo):
        registrar_candidato(base, motivo)
        return None, motivo

    if fecha is not None and fecha > int(base["fallecimiento"]) + 30:
        return descartar(f"fecha del objeto ({fecha}) posterior a 30 años tras el fallecimiento")
    asunto = base.get("asunto", [])
    if not contiene_persona_en_asunto(asunto, autor):
        return descartar("los metadatos de asunto/depicción no identifican explícitamente a la persona")
    if not parece_retrato(base.get("tipo_texto", "")):
        return descartar("los metadatos no permiten confirmar que sea un retrato fotográfico o pictórico")
    contenido_motivo = motivo_contenido(base.get("descripcion", ""))
    if contenido_motivo:
        return descartar(contenido_motivo)
    if not permitir_categoria(categoria, permitir_nc):
        if categoria == "nc":
            return descartar("licencia no comercial y config.json no permite permitir_retratos_nc")
        return descartar(f"licencia o declaración de derechos rechazada ({base.get('licencia') or 'vacía/desconocida'})")
    if parece_pagina_impresa(base.get("tipo_texto", "") + " " + base.get("descripcion", "")):
        return descartar("la ficha parece una página escaneada de libro, revista o publicación")
    if not base.get("imagen_url") or not base.get("origen"):
        return descartar("la ficha no proporciona imagen descargable o URL de origen")
    base["autor"] = normalizar_autoria(base.get("autor"))
    base["tipo_credito"] = "Retrato" if es_pintura_o_grabado(base.get("tipo_texto", "")) else "Foto"
    registrar_candidato(base)
    return base, None


def texto_metadatos(valor):
    if isinstance(valor, (list, tuple, set)):
        return " ".join(limpiar_html(v) for v in valor)
    return limpiar_html(valor)


def buscar_europeana(cliente, cita, permitir_nc):
    clave = os.environ.get("EUROPEANA_API_KEY", "").strip()
    if not clave:
        return None, "EUROPEANA_API_KEY no está definida; se omite Europeana"
    data = cliente.get(EUROPEANA_API, {
        "wskey": clave, "query": f'"{cita["autor"]}"', "qf": "TYPE:IMAGE",
        "media": "true", "thumbnail": "true", "profile": "rich", "rows": 50,
    }).json()
    descartes = []
    for item in data.get("items", []):
        md = item.get(" edmIsShownBy") or item.get("edmIsShownBy") or []
        if isinstance(md, str):
            md = [md]
        preview = item.get("edmPreview") or []
        if isinstance(preview, str):
            preview = [preview]
        subjects = item.get("dcSubject") or item.get("edmConceptLabel") or []
        tipo = texto_metadatos(item.get("dcType")) + " " + texto_metadatos(item.get("edmType"))
        tipo += " " + texto_metadatos(item.get("dcDescription"))
        tipo += " " + texto_metadatos(item.get("dcTitle"))
        fecha = item.get("year") or item.get("edmYear") or item.get("dcDate") or item.get("edmTimespanLabel")
        derechos_raw = item.get("rights") or item.get("edmRights") or item.get("dcRights") or ""
        derechos = derechos_raw[0] if isinstance(derechos_raw, list) and derechos_raw else derechos_raw
        autores = item.get("dcCreator") or item.get("dcContributor") or []
        if isinstance(autores, str):
            autores = [autores]
        origen = item.get("guid") or item.get("edmIsShownAt") or ("https://www.europeana.eu/item/" + str(item.get("id", "")).lstrip("/"))
        base = {
            "fuente": "Europeana", "asunto": subjects, "tipo_texto": tipo,
            "fecha": fecha, "fallecimiento": cita["fallecimiento"],
            "descripcion": texto_metadatos(item.get("dcDescription")) + " " + texto_metadatos(item.get("dcTitle")),
            "licencia": derechos, "licencia_url": derechos if str(derechos).startswith("http") else "",
            "autor": limpiar_html(autores[0]) if autores else "autoría desconocida",
            "imagen_url": (md or preview or [None])[0], "origen": origen,
        }
        valido, motivo = candidato(base, cita["autor"], permitir_nc)
        if valido:
            return valido, None
        descartes.append(motivo)
    return None, "sin resultados válidos en Europeana" + (f" (primer descarte: {descartes[0]})" if descartes else "")


def buscar_loc(cliente, cita, permitir_nc):
    data = cliente.get(LOC_API, {
        "fo": "json", "q": cita["autor"], "c": 50,
    }).json()
    descartes = []
    for item in data.get("results", []):
        # La búsqueda se limita al endpoint /photos; si el resumen no trae metadatos
        # suficientes, se consulta la ficha oficial individual.
        ficha = item
        item_url = item.get("id") or item.get("url")
        if item_url:
            try:
                detalle = cliente.get(item_url.rstrip("/") + "/", {"fo": "json"}).json()
                ficha = detalle.get("item") or item
            except Exception:
                ficha = item
        subject = ficha.get("subject") or ficha.get("subjects") or []
        if isinstance(subject, str):
            subject = [subject]
        tipo = " ".join(str(ficha.get(k, "")) for k in (
            "title", "description", "genre", "original_format", "format", "medium"
        ))
        fecha = ficha.get("date") or ficha.get("dates")
        rights = ficha.get("rights") or ficha.get("rights_advisory") or ficha.get("rights_summary") or ""
        creators = ficha.get("contributor") or ficha.get("creator") or ficha.get("contributors") or []
        if isinstance(creators, str):
            creators = [creators]
        images = ficha.get("image_url") or item.get("image_url") or []
        if isinstance(images, str):
            images = [images]
        # La API de LoC puede incluir variantes en resources. Reunimos todas
        # las URL y preferimos explícitamente las que indiquen mayor tamaño.
        resources = ficha.get("resources") or []
        for resource in resources:
            if resource.get("image"):
                images.extend(resource["image"] if isinstance(resource["image"], list) else [resource["image"]])
        images = list(dict.fromkeys(str(url) for url in images if url))
        def puntuacion_resolucion(url):
            texto_url = url.casefold()
            if any(x in texto_url for x in ("thumbnail", "thumb", "small", "preview")):
                return -1
            if any(x in texto_url for x in ("original", "master", "full", "large")):
                return 3
            # LoC suele identificar derivadas pequeñas con sufijos de tamaño.
            if re.search(r"[-_](thumb|small|medium|preview)(\.|/|$)", texto_url):
                return -1
            return 1
        images.sort(key=puntuacion_resolucion, reverse=True)
        origen = item_url or ficha.get("url")
        base = {
            "fuente": "Library of Congress", "asunto": subject, "tipo_texto": tipo,
            "fecha": fecha, "fallecimiento": cita["fallecimiento"],
            "descripcion": limpiar_html(ficha.get("description", "")) + " " + limpiar_html(ficha.get("title", "")),
            "licencia": rights, "licencia_url": ficha.get("rights_url") or "",
            "autor": limpiar_html(creators[0]) if creators else "autoría desconocida",
            "imagen_url": images[0] if images else None, "origen": origen,
        }
        valido, motivo = candidato(base, cita["autor"], permitir_nc)
        if valido:
            return valido, None
        descartes.append(motivo)
    return None, "sin resultados válidos en Library of Congress" + (f" (primer descarte: {descartes[0]})" if descartes else "")


def buscar_wellcome(cliente, cita, permitir_nc):
    data = cliente.get(WELLCOME_API, {
        "query": cita["autor"], "pageSize": 100,
        "include": "source.subjects,source.genres,source.contributors",
    }).json()
    descartes = []
    for item in data.get("results", []):
        source = item.get("source") or {}
        subjects = source.get("subjects") or []
        genres = source.get("genres") or []
        genre_text = " ".join(limpiar_html(g.get("label", "")) for g in genres if isinstance(g, dict))
        locations = item.get("locations") or []
        thumb = item.get("thumbnail") or {}
        location = next((loc for loc in locations if loc.get("url")), {})
        license_info = location.get("license") or thumb.get("license") or {}
        rights = license_info.get("label") or license_info.get("id") or ""
        rights_url = license_info.get("url") or ""
        fecha = source.get("production") or source.get("date")
        # The image endpoint can omit production dates; fetch the linked work when needed.
        if not fecha and source.get("id"):
            try:
                work = cliente.get(
                    "https://api.wellcomecollection.org/catalogue/v2/works/" + quote(str(source["id"])),
                    {"include": "production,subjects,genres"},
                ).json()
                source = {**source, **work}
                subjects = source.get("subjects") or subjects
                genres = source.get("genres") or genres
                genre_text = " ".join(limpiar_html(g.get("label", "")) for g in genres if isinstance(g, dict))
                fecha = source.get("production") or source.get("date")
            except Exception:
                pass
        # Production is a list of events with dates; flatten only its date labels.
        if isinstance(fecha, list):
            fecha = [d.get("label", "") for ev in fecha if isinstance(ev, dict) for d in ev.get("dates", [])]
        credit = location.get("credit") or thumb.get("credit") or ""
        creators = source.get("contributors") or []
        if not credit and creators:
            credit = " ".join(
                c.get("agent", {}).get("label", "") for c in creators if isinstance(c, dict)
            )
        tipo = genre_text + " " + str(source.get("title", "")) + " " + str(source.get("description", ""))
        image_url = location.get("url") or thumb.get("url")
        origin = "https://wellcomecollection.org/works/" + str(source.get("id", "")) if source.get("id") else "https://wellcomecollection.org/images/" + str(item.get("id", ""))
        base = {
            "fuente": "Wellcome Collection", "asunto": subjects, "tipo_texto": tipo,
            "fecha": fecha, "fallecimiento": cita["fallecimiento"],
            "descripcion": str(source.get("description", "")) + " " + str(source.get("title", "")),
            "licencia": rights, "licencia_url": rights_url,
            "autor": limpiar_html(credit) if credit else "autoría desconocida",
            "imagen_url": image_url, "origen": origin,
        }
        valido, motivo = candidato(base, cita["autor"], permitir_nc)
        if valido:
            return valido, None
        descartes.append(motivo)
    return None, "sin resultados válidos en Wellcome Collection" + (f" (primer descarte: {descartes[0]})" if descartes else "")


def buscar_commons(cliente, cita, permitir_nc):
    entidad, motivo = buscar_entidad_wikidata(cliente, cita)
    if motivo:
        return None, motivo
    nombre_archivo = entidad["archivo"]
    datos = cliente.get(COMMONS_API, {
        "action": "query", "format": "json", "titles": "File:" + nombre_archivo,
        "prop": "imageinfo", "iiprop": "url|extmetadata", "iiurlwidth": 1600,
    }).json()
    pagina = next(iter(datos.get("query", {}).get("pages", {}).values()), {})
    info = (pagina.get("imageinfo") or [None])[0]
    if not info:
        return None, "Commons no devuelve metadatos para P18"
    meta = info.get("extmetadata", {})

    def campo(nombre):
        return limpiar_html(meta.get(nombre, {}).get("value", ""))

    licencia = campo("LicenseShortName")
    licencia_url = campo("LicenseUrl")
    artista = normalizar_autoria(campo("Artist") or campo("Credit"))
    descripcion = " ".join((nombre_archivo, campo("ObjectName"), campo("ImageDescription"), campo("Credit"), campo("Artist")))
    motivo_contenido_txt = motivo_contenido(descripcion)
    if not motivo_contenido_txt and parece_pagina_impresa(descripcion):
        motivo_contenido_txt = "la ficha parece una página escaneada de libro, revista o publicación"
    categoria = categoria_licencia(" ".join(x for x in (licencia, licencia_url) if x), None)
    diagnostico_base = {
        "fuente": "Wikimedia Commons", "autor": artista, "licencia": licencia,
        "categoria": categoria, "origen": "https://commons.wikimedia.org/wiki/File:" + quote(nombre_archivo.replace(" ", "_"), safe="()!,;@:$&=+~*'-._"),
    }
    if motivo_contenido_txt:
        registrar_candidato(diagnostico_base, motivo_contenido_txt)
        return None, motivo_contenido_txt
    if not permitir_categoria(categoria, permitir_nc):
        motivo_licencia = f"licencia Commons rechazada ({licencia or 'vacía/desconocida'})"
        registrar_candidato(diagnostico_base, motivo_licencia)
        return None, motivo_licencia
    origen = "https://commons.wikimedia.org/wiki/File:" + quote(nombre_archivo.replace(" ", "_"), safe="()!,;@:$&=+~*'-._")
    # La URL original conserva la resolución completa; la miniatura se reserva
    # como respaldo únicamente si la API no expone el original.
    url = info.get("url") or info.get("thumburl")
    if not url:
        motivo_url = "Commons no ofrece una URL de imagen"
        registrar_candidato(diagnostico_base, motivo_url)
        return None, motivo_url
    resultado = {
        "fuente": "Wikimedia Commons", "autor": artista, "licencia": licencia,
        "licencia_url": licencia_url, "categoria": categoria, "origen": origen,
        "imagen_url": url, "fecha_anio": None, "fallecimiento": cita["fallecimiento"],
        "descripcion": descripcion,
        "tipo_credito": "Retrato" if es_pintura_o_grabado(descripcion) else "Foto",
    }
    registrar_candidato(resultado)
    return resultado, None


def buscar_mejor_retrato(cliente, cita, permitir_nc, prueba=False):
    """Prioriza Commons; en ejecución real valida dimensiones antes de aceptar."""
    DIAGNOSTICOS.clear()
    fuentes = (
        ("Wikimedia Commons", buscar_commons),
        ("Europeana", buscar_europeana),
        ("Library of Congress", buscar_loc),
        ("Wellcome Collection", buscar_wellcome),
    )
    errores = []
    for nombre, funcion in fuentes:
        try:
            resultado, motivo = funcion(cliente, cita, permitir_nc)
        except Exception as exc:
            errores.append(f"{nombre}: error de API ({type(exc).__name__}: {exc})")
            continue
        if resultado:
            if prueba:
                return resultado, None
            try:
                valido, motivo_resolucion = comprobar_resolucion(cliente, resultado)
            except Exception as exc:
                valido, motivo_resolucion = False, f"no se pudo comprobar la imagen ({type(exc).__name__}: {exc})"
            if valido:
                return resultado, None
            registrar_candidato(resultado, motivo_resolucion)
            errores.append(f"{nombre}: {motivo_resolucion}")
        if motivo and not (nombre == "Europeana" and "no está definida" in motivo):
            errores.append(f"{nombre}: {motivo}")
    return None, "; ".join(errores) if errores else "ninguna fuente devolvió un retrato válido"


def tiene_archivo_retrato(slug):
    return any((RETRATOS / f"{slug}{ext}").exists() for ext in EXTENSIONES) or (RETRATOS / f"{slug}.txt").exists()


def preparar_personas(citas):
    vistas, personas = set(), []
    for cita in citas:
        if cita.get("estado") not in ("pendiente", "verificada"):
            continue
        autor = str(cita.get("autor", "")).strip()
        if not autor or autor in vistas:
            continue
        vistas.add(autor)
        slug = slug_autor(autor)
        if not tiene_archivo_retrato(slug):
            personas.append((cita, slug))
    return personas


def mostrar_prueba(autor, retrato, motivo):
    print(f"\n{autor}")
    if DIAGNOSTICOS:
        for indice, candidato_info in enumerate(DIAGNOSTICOS, 1):
            estado = "VÁLIDO" if not candidato_info["motivo"] else "DESCARTADO"
            print(f"  Candidato {indice}: {candidato_info['fuente']} · {estado}")
            print(f"    Licencia: {candidato_info['licencia']}")
            print(f"    Categoría: {candidato_info['categoria']}")
            print(f"    Autoría: {candidato_info['autor']}")
            print(f"    Ficha: {candidato_info['origen']}")
            if candidato_info["motivo"]:
                print(f"    Motivo: {candidato_info['motivo']}")
    else:
        print("  No se pudo obtener ningún candidato con metadatos.")
    if retrato:
        print(f"  Selección: {retrato['fuente']} · {retrato.get('categoria', 'rechazada')} · {retrato.get('origen')}")
    else:
        print(f"  Resultado: DESCARTAR — {motivo}")


def guardar_retrato(cliente, slug, retrato):
    RETRATOS.mkdir(parents=True, exist_ok=True)
    destino_jpg = RETRATOS / f"{slug}.jpg"
    destino_txt = RETRATOS / f"{slug}.txt"
    if tiene_archivo_retrato(slug) or destino_jpg.exists() or destino_txt.exists():
        raise FileExistsError("ya existe un archivo de retrato; no se sobrescribe")

    contenido = retrato.get("_imagen_bytes")
    if contenido is None:
        respuesta = cliente.get(retrato["imagen_url"], headers={"Accept": "image/*,*/*;q=0.8"})
        contenido = respuesta.content
    with Image.open(io.BytesIO(contenido)) as original:
        foto = ImageOps.exif_transpose(original).convert("RGB")
        buffer = io.BytesIO()
        foto.save(buffer, format="JPEG", quality=92, optimize=True)

    credito = (
        f"{retrato.get('tipo_credito') or 'Foto'}: {normalizar_autoria(retrato.get('autor'))} · "
        f"{retrato.get('licencia') or 'licencia desconocida'} · "
        f"{retrato['fuente']} · modificada"
    )
    with destino_jpg.open("xb") as f:
        f.write(buffer.getvalue())
    try:
        with destino_txt.open("x", encoding="utf-8") as f:
            f.write(
                credito + "\nencuadre: 0.2\n"
                + "origen: " + retrato["origen"] + "\n"
                + "licencia_url: " + (retrato.get("licencia_url") or "") + "\n"
                + "categoria: " + retrato["categoria"] + "\n"
            )
    except Exception:
        try:
            destino_jpg.unlink()
        except OSError:
            pass
        raise
    print(f"Retrato guardado: retratos/{slug}.jpg ({retrato['fuente']})")


def procesar(cita, slug, cliente, permitir_nc, prueba=False):
    retrato, motivo = buscar_mejor_retrato(cliente, cita, permitir_nc, prueba=prueba)
    if prueba:
        mostrar_prueba(cita["autor"], retrato, motivo)
        return
    if not retrato:
        print(f"::warning::{cita['autor']}: {motivo}")
        return
    try:
        guardar_retrato(cliente, slug, retrato)
    except Exception as exc:
        print(f"::warning::{cita['autor']}: {type(exc).__name__}: {exc}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prueba", action="store_true", help="inspecciona sin descargar ni escribir")
    args = parser.parse_args()
    try:
        citas = cargar_citas()
        personas = preparar_personas(citas)
        if not personas:
            print("No hay retratos pendientes.")
        cliente = ClienteAPI()
        permitir_nc = config_permitir_nc()
        for cita, slug in personas:
            try:
                procesar(cita, slug, cliente, permitir_nc, args.prueba)
            except Exception as exc:
                print(f"::warning::{cita.get('autor', 'Persona desconocida')}: {type(exc).__name__}: {exc}")
        if not args.prueba:
            escribir_faltan(cargar_citas())
    except Exception as exc:
        print(f"::warning::No se pudieron completar los retratos: {type(exc).__name__}: {exc}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
