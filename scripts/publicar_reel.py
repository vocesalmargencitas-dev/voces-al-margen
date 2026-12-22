"""Publica como Reel una cita que ya salió como carrusel (la más antigua que aún no tenga Reel).

Variables de entorno: IG_TOKEN, IG_USER_ID y GITHUB_REPOSITORY, como en publicar.py;
MODO («publicar» o «prueba») y CITA (opcional: id de una cita ya publicada).
"""
import os
import sys
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
import publicar as pub  # noqa: E402
from comun import RAIZ, ahora_iso, cargar_citas, cargar_config, guardar_citas, pie_de_foto, verificar_cita  # noqa: E402
from reel import generar_reel  # noqa: E402
from tarjeta import retrato_de  # noqa: E402


def candidatas(citas, elegir=""):
    validas = [c for c in citas if c["estado"] == "publicada" and not c.get("reel") and c.get("gancho")
               and c.get("pregunta") and retrato_de(c, avisar=False)]
    if elegir:
        validas = [c for c in validas if c["id"] == elegir]
    return sorted(validas, key=lambda c: c.get("publicada_en", ""))


def subir_directamente(api, token, ig_id, cuerpo, video):
    """Plan B: envía el archivo a Instagram en lugar de darle una dirección para que lo descargue."""
    cuerpo = {k: v for k, v in cuerpo.items() if k != "video_url"} | {"upload_type": "resumable"}
    datos = pub.llamar("POST", f"{api}/{ig_id}/media", token, json=cuerpo)
    contenido = Path(video).read_bytes()
    r = requests.post(datos["uri"], data=contenido, timeout=180,
                      headers={"Authorization": f"OAuth {token}", "offset": "0", "file_size": str(len(contenido))})
    if r.status_code >= 400:
        raise pub.ErrorInstagram(f"No se pudo subir el vídeo (HTTP {r.status_code}): {r.text[:300]}")
    return datos["id"]


def publicar_reel(api, token, url_video, url_portada, video, pie, config):
    ig_id, usuario = pub.cuenta_instagram(api, token, config)
    cuerpo = {"media_type": "REELS", "video_url": url_video, "cover_url": url_portada, "caption": pie,
              "share_to_feed": True}
    try:
        contenedor = pub.llamar("POST", f"{api}/{ig_id}/media", token, json=cuerpo)["id"]
        pub.esperar_contenedor(api, token, contenedor)
    except pub.ErrorInstagram as e:
        print(f"::warning::Instagram no aceptó el vídeo por dirección ({e}). Se sube directamente.")
        contenedor = subir_directamente(api, token, ig_id, cuerpo, video)
        pub.esperar_contenedor(api, token, contenedor)
    media_id = pub.llamar("POST", f"{api}/{ig_id}/media_publish", token, json={"creation_id": contenedor})["id"]
    enlace = ""
    try:
        enlace = pub.llamar("GET", f"{api}/{media_id}", token, params={"fields": "permalink"}).get("permalink", "")
    except pub.ErrorInstagram:
        pass
    return media_id, enlace, usuario


def main():
    config = cargar_config()
    modo = os.environ.get("MODO", "prueba").strip() or "prueba"
    token = os.environ.get("IG_TOKEN", "").strip()
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    if modo == "publicar" and not token:
        print("::warning::Falta el secreto IG_TOKEN. No se publica nada.")
        return
    citas = cargar_citas()
    for cita in candidatas(citas, os.environ.get("CITA", "").strip()):
        if verificar_cita(cita)["ok"]:  # misma comprobación que antes de publicar el carrusel
            break
        print(f"::warning::{cita['id']}: no se ha podido comprobar en su fuente; hoy no se usa.")
    else:
        print("No hay ninguna cita publicada pendiente de Reel.")
        return

    carpeta = "publicadas" if modo == "publicar" else "vista_previa"
    video, portada, segundos = generar_reel(cita, RAIZ / carpeta, config)
    pie = pie_de_foto(cita, config, retrato_de(cita)["credito"], None, reel=True)
    print(f"Reel: {cita['id']} ({segundos:.0f} s, {video.stat().st_size / 1e6:.1f} MB)\n\n{pie}\n")
    if modo != "publicar":
        pub.guardar_en_repo(f"Vista previa del Reel: {cita['id']}", [video, portada])
        return
    pub.guardar_en_repo(f"Reel: {cita['id']}", [video, portada])
    urls = [f"https://raw.githubusercontent.com/{repo}/{config['rama']}/{carpeta}/{f.name}" for f in (video, portada)]
    for url in urls:
        pub.esperar_url_publica(url)
    media_id, enlace, usuario = publicar_reel(config["api_instagram"], token, *urls, video, pie, config)
    cita["reel"] = {"id": media_id, "url": enlace, "fecha": ahora_iso()}
    guardar_citas(citas)
    pub.guardar_en_repo(f"Reel publicado: {cita['id']}", [RAIZ / "data" / "citas.json"])
    print(f"Reel publicado en @{usuario}: {enlace or media_id}")


if __name__ == "__main__":
    try:
        main()
    except pub.ErrorInstagram as e:
        print(f"::error::Instagram rechazó el Reel: {e}")
        sys.exit(1)
