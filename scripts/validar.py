"""Comprueba que data/citas.json cumple las reglas de CRITERIOS.md (sin conexión a internet).

Uso: python scripts/validar.py   -> sale con código 1 si hay errores.
"""
import datetime as dt
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import ESTADOS, cargar_citas, cargar_config, palabras, pie_de_foto  # noqa: E402

OBLIGATORIOS = ["id", "estado", "autor", "fechas", "fallecimiento", "disciplina", "obra", "idioma",
                "texto_original", "texto_tarjeta", "tipo_texto", "bio", "fuente_nombre", "fuente_url",
                "urls_verificacion", "etiquetas"]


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
    if len(pie_de_foto(cita, config)) >= 2200:
        e.append("el pie de foto supera los 2.200 caracteres de Instagram")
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
