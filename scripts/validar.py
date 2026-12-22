"""Comprueba que data/citas.json cumple las reglas de CRITERIOS.md (sin conexión a internet).

Uso: python scripts/validar.py   -> sale con código 1 si hay errores.
"""
import datetime as dt
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import ESTADOS, cargar_citas, cargar_config, cargar_efemerides, palabras, pie_de_foto  # noqa: E402

OBLIGATORIOS = ["id", "estado", "autor", "fechas", "fallecimiento", "disciplina", "obra", "idioma",
                "texto_original", "texto_tarjeta", "tipo_texto", "bio", "fuente_nombre", "fuente_url",
                "urls_verificacion", "etiquetas", "pregunta"]


def errores_de_cita(cita, config):
    e = []
    for campo in OBLIGATORIOS:
        if campo not in cita or cita[campo] in (None, "", []):
            e.append(f"falta el campo «{campo}»")
    if e:
        return e
    if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", cita["id"]):
        e.append("el id solo puede tener minúsculas, números y guiones")
    if cita["estado"] not in ESTADOS:
        e.append(f"estado desconocido: {cita['estado']}")
    limite = dt.date.today().year - config.get("anios_dominio_publico", 80) - 1
    if int(cita["fallecimiento"]) > limite:
        e.append(f"la autoría murió en {cita['fallecimiento']}: debe ser {limite} o antes (dominio público)")
    if cita.get("traductor_fallecimiento") and int(cita["traductor_fallecimiento"]) > limite:
        e.append("la traducción usada como texto original no está en dominio público")
    if cita["tipo_texto"] not in ("original", "traduccion"):
        e.append("tipo_texto debe ser «original» o «traduccion»")
    if cita["tipo_texto"] == "original":
        if cita["idioma"] != "es":
            e.append("una cita «original» en la tarjeta debe estar en español")
        if palabras(cita["texto_tarjeta"]) != palabras(cita["texto_original"]):
            e.append("en una cita «original», la tarjeta debe decir exactamente las mismas palabras que el texto verificado")
    if cita["tipo_texto"] == "traduccion" and cita["idioma"] == "es":
        e.append("una cita en español no puede ser «traduccion»")
    if len(cita["texto_tarjeta"]) > 320:
        e.append("texto_tarjeta demasiado largo (máx. 320 caracteres)")
    if len(palabras(cita["texto_original"])) < 6:
        e.append("texto_original demasiado corto para verificarlo con garantías (mín. 6 palabras)")
    if len(cita["bio"]) > 450:
        e.append("bio demasiado larga (máx. 450 caracteres)")
    urls = cita["urls_verificacion"]
    if not isinstance(urls, list) or not all(isinstance(u, str) and u.startswith("https://") for u in urls):
        e.append("urls_verificacion debe ser una lista de direcciones https://")
    if not cita["fuente_url"].startswith("https://"):
        e.append("fuente_url debe empezar por https://")
    if len(cita["etiquetas"]) > 6 or not all(re.fullmatch(r"#\w+", t) for t in cita["etiquetas"]):
        e.append("etiquetas: hasta 6, cada una con # y sin espacios")
    e += errores_de_alcance(cita)
    if len(pie_de_foto(cita, config)) >= 2200:
        e.append("el pie de foto supera los 2.200 caracteres de Instagram")
    return e


def es_fecha(texto):
    try:
        dt.date.fromisoformat(texto)
        return True
    except (TypeError, ValueError):
        return False


def errores_de_alcance(cita):
    """Campos para llegar a más gente: pregunta, efemérides y actualidad (ver CRITERIOS.md)."""
    e = []
    pregunta = cita.get("pregunta", "")
    if not (pregunta.startswith("¿") and pregunta.rstrip().endswith("?") and 15 <= len(pregunta) <= 160):
        e.append("pregunta: una sola pregunta abierta, entre ¿ y ?, de 15 a 160 caracteres")
    gancho = cita.get("gancho")
    if gancho is not None and not (isinstance(gancho, str) and 15 <= len(gancho) <= 72):
        e.append("gancho: una línea que sitúe la cita, de 15 a 72 caracteres")
    if len(cita["etiquetas"]) > 3:
        e.append("etiquetas: como máximo 3 (Instagram admite 5 hashtags y dos son la marca y la autoría)")
    aniv = cita.get("aniversarios")
    if aniv is not None:
        if not isinstance(aniv, dict) or not set(aniv) <= {"nacimiento", "muerte", "fuente"}:
            e.append("aniversarios: solo «nacimiento», «muerte» (AAAA-MM-DD) y «fuente» (https://)")
        else:
            if not str(aniv.get("fuente", "")).startswith("https://"):
                e.append("aniversarios: falta «fuente», la URL fiable donde se comprobaron las fechas")
            for clave in ("nacimiento", "muerte"):
                if clave in aniv and not es_fecha(aniv[clave]):
                    e.append(f"aniversarios.{clave} debe ser una fecha AAAA-MM-DD")
            if es_fecha(aniv.get("muerte")) and int(aniv["muerte"][:4]) != int(cita["fallecimiento"]):
                e.append("aniversarios.muerte no coincide con el año de «fallecimiento»")
            if es_fecha(aniv.get("nacimiento")) and aniv["nacimiento"][:4] not in cita["fechas"]:
                e.append("aniversarios.nacimiento no coincide con «fechas»")
    dias = cita.get("dias", [])
    conocidos = cargar_efemerides()
    if not isinstance(dias, list) or any(d not in conocidos for d in dias):
        e.append(f"dias: claves de data/efemerides.json ({', '.join(sorted(conocidos))})")
    act = cita.get("actualidad")
    if act is not None:
        if not isinstance(act, dict):
            e.append("actualidad debe ser un objeto")
        else:
            if not act.get("tema") or len(act["tema"]) > 80:
                e.append("actualidad.tema: obligatorio, máx. 80 caracteres")
            if not act.get("nota") or len(act["nota"]) > 280:
                e.append("actualidad.nota: obligatoria, máx. 280 caracteres")
            if not str(act.get("fuente", "")).startswith("https://"):
                e.append("actualidad.fuente: URL https:// de una noticia o fuente fiable")
            if not es_fecha(act.get("hasta")):
                e.append("actualidad.hasta: fecha AAAA-MM-DD hasta la que el tema sigue vigente")
            if act.get("hashtag") and not re.fullmatch(r"#\w+", act["hashtag"]):
                e.append("actualidad.hashtag: un hashtag con # y sin espacios")
    if cita.get("hashtag_autor") and not re.fullmatch(r"#\w+", cita["hashtag_autor"]):
        e.append("hashtag_autor: un hashtag con # y sin espacios")
    return e


def main():
    config = cargar_config()
    citas = cargar_citas()
    total = 0
    ids = [c.get("id") for c in citas]
    for repetido in {i for i in ids if ids.count(i) > 1}:
        print(f"ERROR id repetido: {repetido}")
        total += 1
    for c in citas:
        if c.get("estado") in ("publicada", "rechazada"):
            continue
        for err in errores_de_cita(c, config):
            print(f"ERROR {c.get('id', '?')}: {err}")
            total += 1
    print(f"{len(citas)} citas revisadas, {total} errores.")
    sys.exit(1 if total else 0)


if __name__ == "__main__":
    main()
