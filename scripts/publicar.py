"""Publica en Instagram la siguiente cita verificada (una por ejecución).

Variables de entorno:
  IG_TOKEN           token de acceso de Instagram (secreto de GitHub). Sin él no se publica nada.
  IG_USER_ID         opcional: ID de la cuenta de Instagram; si falta, se obtiene con el token.
  GITHUB_REPOSITORY  usuario/repositorio (lo pone GitHub Actions).
  MODO               «publicar» (por defecto) o «prueba» (genera la tarjeta y el texto sin publicar).
  CITA               opcional: id de una cita verificada concreta (si no, la siguiente de la cola).

Orden de la cola (dentro de cada nivel, por orden de llegada; primero las que tienen retrato):
  1. Citas con una efeméride en los próximos días: aniversario de la autora o el autor, o un día
     internacional enlazado en su campo «dias».
  2. Citas ligadas a un tema de actualidad todavía vigente (campo «actualidad», hasta su fecha «hasta»).
  3. El resto.
  4. Citas reservadas para una efeméride cercana: solo salen antes si no hay ninguna otra.
Las de solo texto salen cuando no queda ninguna con foto o cuando llevan más de «dias_maximos_sin_retrato»
días esperando (o nunca, si config.json exige retrato).
"""
import base64
import datetime as dt
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import (RAIZ, actualidad_vigente, ahora_iso, cargar_citas, cargar_config, efemeride_para_publicar,  # noqa: E402
                   efemeride_proxima, guardar_citas, hoy_local, linea_obra, pie_de_foto, texto_alternativo,
                   texto_alternativo_origen, texto_alternativo_quien, verificar_cita)
from tarjeta import escribir_faltan, generar_carrusel, retrato_de  # noqa: E402

RUTA_TOKEN = RAIZ / "data" / "token.enc"
RUTA_META = RAIZ / "data" / "token_meta.json"


class ErrorInstagram(Exception):
    pass


def contexto_del_dia(cita, hoy, config):
    """Efeméride o actualidad que justifica publicar hoy la cita (para el pie de foto), o None."""
    efemeride = efemeride_para_publicar(cita, hoy, config)
    if efemeride:
        return efemeride
    actualidad = actualidad_vigente(cita, hoy)
    if actualidad:
        return {"tipo": "actualidad", "texto": actualidad["nota"], "hashtag": actualidad.get("hashtag"),
                "tema": actualidad.get("tema")}
    return None


def orden_de_publicacion(citas, config, hoy=None):
    """Citas verificadas en el orden en que se publicarán (ver la explicación al principio del archivo)."""
    hoy = hoy or hoy_local(config)
    limite = config.get("dias_maximos_sin_retrato", 120)
    ahora = dt.datetime.now(dt.timezone.utc)

    def dias_en_cola(c):
        try:
            return (ahora - dt.datetime.fromisoformat(c["en_cola_desde"])).days
        except (KeyError, TypeError, ValueError):
            return 0

    def nivel(c):
        if efemeride_para_publicar(c, hoy, config):
            return 0
        if actualidad_vigente(c, hoy):
            return 1
        if efemeride_proxima(c, hoy, config):
            return 3
        return 2

    def sin_foto(c):
        if retrato_de(c, avisar=False):
            return 0
        return 0 if limite and dias_en_cola(c) >= limite else 1

    verificadas = [c for c in citas if c["estado"] == "verificada"]
    orden = sorted(verificadas, key=lambda c: (nivel(c), sin_foto(c)))  # estable: respeta el orden de llegada
    nombres = {0: "efeméride", 1: "actualidad", 2: "normal", 3: "reservada"}
    print(f"Cola del {hoy.isoformat()}: {len(verificadas)} citas verificadas.")
    for c in orden:
        extra = ""
        if nivel(c) == 3:
            extra = f" (espera a: {efemeride_proxima(c, hoy, config)['texto']})"
        print(f"  {nombres[nivel(c)]:>10} · {'con foto' if not sin_foto(c) else 'sin foto':8} · {c['id']}{extra}")
    return orden


# ------------------------------------------------------------------ git

def git(*args):
    subprocess.run(["git", *args], cwd=RAIZ, check=True)


def guardar_en_repo(mensaje, rutas):
    git("add", *[str(r) for r in rutas])
    if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=RAIZ).returncode == 0:
        return
    git("commit", "-q", "-m", mensaje)
    for intento in range(4):
        try:
            git("pull", "-q", "--rebase", "--autostash")
            git("push", "-q")
            return
        except subprocess.CalledProcessError:
            time.sleep(5 * (intento + 1))
    raise RuntimeError("No se pudo subir el cambio al repositorio")


# ---------------------------------------------------------------- token

def _clave(secreto):
    return base64.urlsafe_b64encode(hashlib.sha256(("voces-al-margen|" + secreto).encode()).digest())


def token_vigente(secreto):
    from cryptography.fernet import Fernet, InvalidToken
    if RUTA_TOKEN.exists():
        try:
            token = Fernet(_clave(secreto)).decrypt(RUTA_TOKEN.read_bytes()).decode()
            print(f"::add-mask::{token}")
            return token
        except InvalidToken:
            print("Aviso: el token guardado no corresponde al secreto actual; uso el del secreto.")
    return secreto


def renovar_token(secreto, token):
    """Los tokens de larga duración caducan a los 60 días; se renuevan cada semana."""
    from cryptography.fernet import Fernet
    meta = json.loads(RUTA_META.read_text()) if RUTA_META.exists() else {}
    if meta.get("renovado"):
        ultima = dt.datetime.fromisoformat(meta["renovado"])
        if dt.datetime.now(dt.timezone.utc) - ultima < dt.timedelta(days=7):
            return token, []
    r = requests.get("https://graph.instagram.com/refresh_access_token",
                     params={"grant_type": "ig_refresh_token", "access_token": token}, timeout=30)
    if r.status_code != 200:
        print(f"Aviso: el token aún no se puede renovar (HTTP {r.status_code}). Se intentará otro día.")
        return token, []
    datos = r.json()
    nuevo = datos["access_token"]
    print(f"::add-mask::{nuevo}")
    RUTA_TOKEN.write_bytes(Fernet(_clave(secreto)).encrypt(nuevo.encode()))
    RUTA_META.write_text(json.dumps({"renovado": ahora_iso(),
                                     "dias_de_validez": int(datos.get("expires_in", 0)) // 86400}) + "\n")
    print("Token renovado.")
    return nuevo, [RUTA_TOKEN, RUTA_META]


# ------------------------------------------------------------ instagram

def llamar(metodo, url, token, **kwargs):
    r = requests.request(metodo, url, headers={"Authorization": f"Bearer {token}"}, timeout=60, **kwargs)
    try:
        datos = r.json()
    except ValueError:
        datos = {"respuesta": r.text[:300]}
    if r.status_code >= 400 or "error" in datos:
        raise ErrorInstagram(f"HTTP {r.status_code}: {json.dumps(datos.get('error', datos), ensure_ascii=False)[:500]}")
    return datos


def esperar_url_publica(url, segundos=180):
    limite = time.time() + segundos
    while time.time() < limite:
        r = requests.head(url, timeout=20)
        if r.status_code == 200:
            return
        time.sleep(6)
    raise RuntimeError(f"La imagen no está accesible públicamente: {url}")


def cuenta_instagram(api, token, config):
    """Devuelve (id, usuario) de la cuenta profesional a la que da acceso el token."""
    if config.get("tipo_acceso", "unificado") == "unificado":
        # Instagram API con inicio de sesión unificado (token de usuario del sistema, graph.facebook.com)
        if os.environ.get("IG_USER_ID", "").strip():
            return os.environ["IG_USER_ID"].strip(), config.get("usuario_instagram", "").lstrip("@")
        datos = llamar("GET", f"{api}/me/assigned_instagram_accounts", token,
                       params={"fields": "id,username"}).get("data", [])
        if not datos:
            raise ErrorInstagram("El token no tiene ninguna cuenta de Instagram asignada.")
        buscado = config.get("usuario_instagram", "").lstrip("@").lower()
        elegida = next((c for c in datos if c.get("username", "").lower() == buscado), datos[0])
        return elegida["id"], elegida.get("username", buscado)
    # Instagram API con inicio de sesión de Instagram (graph.instagram.com)
    yo = llamar("GET", f"{api}/me", token, params={"fields": "user_id,username"})
    return yo.get("user_id") or yo["id"], yo.get("username", "")


def crear_contenedor(api, token, ig_id, cuerpo):
    try:
        return llamar("POST", f"{api}/{ig_id}/media", token, json=cuerpo)["id"]
    except ErrorInstagram as e:
        if "alt_text" not in cuerpo or "alt_text" not in str(e):
            raise
        cuerpo = {k: v for k, v in cuerpo.items() if k != "alt_text"}  # por si la API no admite texto alternativo
        return llamar("POST", f"{api}/{ig_id}/media", token, json=cuerpo)["id"]


def esperar_contenedor(api, token, contenedor):
    for _ in range(36):
        estado = llamar("GET", f"{api}/{contenedor}", token, params={"fields": "status_code"}).get("status_code")
        if estado == "FINISHED":
            return
        if estado in ("ERROR", "EXPIRED"):
            raise ErrorInstagram(f"Instagram no pudo procesar el contenido (estado {estado})")
        time.sleep(5)
    raise ErrorInstagram("Instagram tardó demasiado en procesar el contenido")


def publicar_en_instagram(api, token, urls, pie, alts, config):
    """Publica una imagen o, si hay varias, un carrusel. Si el carrusel falla antes de publicarse,
    publica solo la primera imagen para no perder el día."""
    ig_id, usuario = cuenta_instagram(api, token, config)
    contenedor, n_imagenes = None, len(urls)
    if len(urls) > 1:
        try:
            hijos = []
            for url, alt in zip(urls, alts):
                hijos.append(crear_contenedor(api, token, ig_id,
                                              {"image_url": url, "is_carousel_item": True, "alt_text": alt}))
            for hijo in hijos:
                esperar_contenedor(api, token, hijo)
            contenedor = llamar("POST", f"{api}/{ig_id}/media", token,
                                json={"media_type": "CAROUSEL", "children": ",".join(hijos), "caption": pie})["id"]
            esperar_contenedor(api, token, contenedor)
        except ErrorInstagram as e:
            print(f"::warning::No se pudo preparar el carrusel ({e}). Se publica solo la tarjeta de la cita.")
            contenedor = None
    if not contenedor:
        n_imagenes = 1
        contenedor = crear_contenedor(api, token, ig_id, {"image_url": urls[0], "caption": pie, "alt_text": alts[0]})
        esperar_contenedor(api, token, contenedor)
    media_id = llamar("POST", f"{api}/{ig_id}/media_publish", token, json={"creation_id": contenedor})["id"]
    enlace = ""
    try:
        enlace = llamar("GET", f"{api}/{media_id}", token, params={"fields": "permalink"}).get("permalink", "")
    except ErrorInstagram:
        pass
    return media_id, enlace, usuario, n_imagenes


# --------------------------------------------------------------- fuentes

def escribir_fuentes(citas, config):
    publicadas = sorted((c for c in citas if c["estado"] == "publicada"),
                        key=lambda c: c.get("publicada_en", ""), reverse=True)
    lineas = [f"# {config['nombre_cuenta']}: fuentes de cada publicación", "",
              "Cada cita se ha comprobado palabra por palabra en una edición digital del texto original "
              "antes de publicarse. Las traducciones al español son de la cuenta.", ""]
    for c in publicadas:
        enlace = f" · [ver en Instagram]({c['instagram']})" if c.get("instagram") else ""
        lineas += [f"## {c['autor']} ({c['fechas']})",
                   f"«{c['texto_tarjeta']}»", "",
                   f"- Obra: {linea_obra(c)}" + (f", {c['localizacion']}" if c.get("localizacion") else ""),
                   f"- Texto original: «{c['texto_original']}»" if c.get("tipo_texto") == "traduccion" else "- Texto original en español",
                   f"- Fuente: [{c['fuente_nombre']}]({c['fuente_url']})",
                   f"- Publicada: {c.get('publicada_en', '')[:10]}{enlace}", ""]
    (RAIZ / "FUENTES.md").write_text("\n".join(lineas), encoding="utf-8")


# ------------------------------------------------------------------ main

def main():
    config = cargar_config()
    modo = os.environ.get("MODO", "publicar").strip() or "publicar"
    secreto = os.environ.get("IG_TOKEN", "").strip()
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    if modo == "publicar" and not secreto:
        print("::warning::Falta el secreto IG_TOKEN. No se publica nada hasta completar la guía del README.")
        return

    citas = cargar_citas()
    n_publicadas = sum(1 for c in citas if c["estado"] == "publicada")
    cambios = [RAIZ / "data" / "citas.json"]
    elegida = None
    elegir = os.environ.get("CITA", "").strip()
    if elegir and not any(c["id"] == elegir and c["estado"] == "verificada" for c in citas):
        print(f"::error::No hay ninguna cita verificada con id «{elegir}».")
        sys.exit(1)
    for c in citas:
        if c["estado"] == "verificada":
            c.setdefault("en_cola_desde", (c.get("verificacion") or {}).get("fecha") or ahora_iso())
    hoy = hoy_local(config)
    for cita in orden_de_publicacion(citas, config, hoy):
        if elegir and cita["id"] != elegir:
            continue
        if config.get("exigir_retrato") and not retrato_de(cita):
            print(f"{cita['id']}: espera a que se añada su retrato (exigir_retrato está activado).")
            continue
        comprobacion = verificar_cita(cita)  # segunda comprobación justo antes de publicar
        if comprobacion["ok"]:
            cita["verificacion"] = comprobacion
            elegida = cita
            break
        cita["estado"], cita["verificacion"] = "rechazada", comprobacion
        print(f"::warning::{cita['id']} ya no se encuentra en su fuente y se descarta.")

    if not elegida:
        guardar_citas(citas)
        if modo == "publicar":
            guardar_en_repo("Verificación previa a publicar", cambios)
        esperando = sum(1 for c in citas if c["estado"] == "verificada")
        if esperando and config.get("exigir_retrato"):
            print(f"::warning::Hoy no se publica: las {esperando} citas verificadas de la cola no tienen retrato "
                  "y config.json exige foto. Se publicarán cuando se encuentre su retrato o lleguen citas nuevas con foto.")
        else:
            print("::warning::No hay citas verificadas en la cola. La tarea de búsqueda añadirá más.")
        return

    estilo = config["estilos"][n_publicadas % len(config["estilos"])]
    carpeta = "publicadas" if modo == "publicar" else "vista_previa"
    imagenes, estilo = generar_carrusel(elegida, estilo, RAIZ / carpeta, config)  # estilo donde la foto se ve nítida
    retrato = retrato_de(elegida)
    credito = retrato["credito"] if retrato else ""
    contexto = contexto_del_dia(elegida, hoy, config)
    pie = pie_de_foto(elegida, config, credito, contexto)
    alts = [texto_alternativo(elegida, bool(retrato)), texto_alternativo_quien(elegida, bool(retrato)),
            texto_alternativo_origen(elegida)][:len(imagenes)]
    print(f"Cita elegida: {elegida['id']} (estilo {estilo}, {'con' if retrato else 'sin'} retrato, "
          f"{len(imagenes)} {'imágenes' if len(imagenes) > 1 else 'imagen'}"
          f"{', ' + contexto['tipo'] if contexto else ''})\n\n{pie}\n")

    if modo != "publicar":
        if secreto:
            try:
                ig_id, usuario = cuenta_instagram(config["api_instagram"], secreto, config)
                print(f"Token correcto: da acceso a @{usuario} (id {ig_id}).")
            except ErrorInstagram as e:
                print(f"::error::El token no funciona: {e}")
        guardar_citas(citas)
        guardar_en_repo(f"Vista previa: {elegida['id']}", imagenes)
        print("Modo prueba: tarjeta guardada en vista_previa/, no se ha publicado nada.")
        return

    if config.get("tipo_acceso", "unificado") == "unificado":
        token, rutas_token = secreto, []  # el token de usuario del sistema no caduca
    else:
        token = token_vigente(secreto)
        token, rutas_token = renovar_token(secreto, token)
        cambios += rutas_token

    guardar_en_repo(f"Tarjeta: {elegida['id']}", [*imagenes, *rutas_token])
    urls = [f"https://raw.githubusercontent.com/{repo}/{config['rama']}/{carpeta}/{img.name}" for img in imagenes]
    for url in urls:
        esperar_url_publica(url)

    media_id, enlace, usuario, n_imagenes = publicar_en_instagram(config["api_instagram"], token, urls, pie, alts,
                                                                  config)
    elegida.update({"estado": "publicada", "publicada_en": ahora_iso(), "instagram_id": media_id,
                    "instagram": enlace, "estilo": estilo, "retrato": credito, "imagenes": n_imagenes})
    if contexto:
        elegida["publicada_por"] = {k: v for k, v in contexto.items() if k in ("tipo", "texto", "fecha", "tema")}
    guardar_citas(citas)
    escribir_fuentes(citas, config)
    faltan = escribir_faltan(citas)
    guardar_en_repo(f"Publicada: {elegida['id']}", cambios + [RAIZ / "FUENTES.md", faltan])
    restantes = sum(1 for c in citas if c["estado"] == "verificada")
    print(f"Publicada en @{usuario}: {enlace or media_id}. Quedan {restantes} citas verificadas en cola.")
    if restantes < 3:
        print("::warning::Quedan pocas citas verificadas en la cola.")


if __name__ == "__main__":
    try:
        main()
    except ErrorInstagram as e:
        print(f"::error::Instagram rechazó la publicación: {e}")
        sys.exit(1)
