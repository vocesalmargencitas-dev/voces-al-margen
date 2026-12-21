# Voces al margen

Cuenta automática de Instagram con citas de pensadoras y pensadores poco conocidos de las humanidades, la filosofía y la ciencia, con especial atención a las mujeres. **Cada cita se comprueba palabra por palabra en una edición digital del texto original antes de publicarse.** Si no aparece en su fuente, no se publica.

## Cómo funciona

| Cuándo | Quién | Qué hace |
|---|---|---|
| Domingos y miércoles | Tarea programada de Claude | Busca nuevas citas siguiendo [CRITERIOS.md](CRITERIOS.md) y las añade a `data/citas.json` como `pendiente`, hasta tener unas 60 en cola (unos cinco meses de publicaciones). |
| Al añadir citas | GitHub Actions (`Verificar citas`) | Descarga cada fuente y comprueba que el texto aparece palabra por palabra. Marca la cita como `verificada` o `rechazada` y deja un informe en `informes/verificacion.md`. |
| Lunes, jueves y sábado, 17:23 UTC (una cita cada 2-3 días) | GitHub Actions (`Publicar en Instagram`) | Coge la siguiente cita verificada y **la vuelve a comprobar en la fuente**. Después genera la tarjeta y la publica con su descripción, el texto original y el enlace a la fuente. Actualiza [FUENTES.md](FUENTES.md). |

Si algo falla, GitHub te envía un correo con el aviso de que el flujo ha fallado. No tienes que hacer nada más.

Las tarjetas pueden llevar el retrato de la autora o el autor si tú lo añades (ver «Retratos»); si no, salen solo con texto. Todas las citas son de autoras y autores que murieron hace más de 80 años, así que sus obras están en dominio público.

## Configuración inicial (una sola vez, unos 15 minutos)

### 1. Cuenta de Instagram profesional

1. Crea la cuenta en la app de Instagram con el nombre que quieras.
2. Ve a **Ajustes → Tipo de cuenta y herramientas → Cambiar a cuenta profesional**. Elige **Creador**; no hace falta página de Facebook.
3. La cuenta tiene que ser **pública**.

### 2. App de Meta y token de acceso

Desde noviembre de 2026, las apps nuevas usan la **API de Instagram con inicio de sesión unificado**. Esta cuenta ya tiene creada la app `voces-al-margen`, que pertenece al portfolio comercial «Voces al margen». La cuenta @voces.al.margen está añadida como evaluadora de Instagram.

Para generar el token:
1. En [developers.facebook.com](https://developers.facebook.com/apps/), abre la app **voces-al-margen** → **Casos de uso** → **API de Instagram** → **Personalizar** → **API setup with Unified login**.
2. En el paso **2. Generar tokens de acceso**, pulsa **Generar token** junto a @voces.al.margen y acepta los permisos.
3. **Copia el token.** Solo se muestra una vez. Es un token de usuario del sistema que **no caduca**, así que no hay que renovarlo.

No hace falta pasar la revisión de Meta: la app puede publicar en @voces.al.margen porque esa cuenta tiene un rol en la app.

### 3. Guardar el token en GitHub

1. En este repositorio: **Settings → Secrets and variables → Actions → New repository secret**.
2. Nombre: `IG_TOKEN`. Valor: el token que copiaste. Pulsa **Add secret**.

### 4. Probar

1. Pestaña **Actions → Publicar en Instagram → Run workflow**, con modo **prueba**. Se genera la tarjeta en `vista_previa/` sin publicar nada.
2. Si te gusta, repite con modo **publicar**. A partir de ahí se publica sola los lunes, jueves y sábados.

### 5. Biografía sugerida para el perfil

> Pensadoras y pensadores al margen del canon. Cada cita, verificada en su texto original. Cuenta automatizada. Fuentes ↓

En el enlace del perfil, pon la dirección de [FUENTES.md](FUENTES.md) en este repositorio.

## Retratos (opcional)

La cuenta publica igual con o sin foto. Para que una tarjeta lleve retrato:

1. Mira en [retratos/FALTAN.md](retratos/FALTAN.md) qué personas de la cola no tienen foto y cómo deben llamarse los archivos. Se actualiza solo.
2. Sube a la carpeta `retratos/` dos archivos con ese nombre (en GitHub: **Add file → Upload files**):
   - la foto: `concepcion-arenal.jpg`, también vale `.jpeg`, `.png` o `.webp`;
   - un texto `concepcion-arenal.txt` cuya primera línea sea el crédito, por ejemplo: `Foto: Autoría · CC BY 4.0 · Wikimedia Commons · modificada`.
3. Opcional: añade al .txt una segunda línea `encuadre: 0.2` para subir o bajar el recorte (0 = parte de arriba de la foto, 1 = parte de abajo).

**Licencias de las fotos.** Las tarjetas siempre modifican la foto (recorte, retoque y texto encima), así que solo valen licencias que permitan obras derivadas:

| Licencia o declaración | ¿Se puede usar? | Qué hace falta |
|---|---|---|
| Dominio público, Public Domain Mark, CC0 | Sí | Nada obligatorio; se pone el crédito igualmente |
| CC BY (cualquier versión), licencias abiertas de gobiernos con atribución (OGL del Reino Unido, Licence Ouverte de Francia…) | Sí | Autoría, licencia, enlace y «modificada» en el crédito |
| CC BY-SA, Free Art License | Sí | Lo mismo, y la tarjeta se comparte con licencia CC BY-SA 4.0: el aviso se añade solo a la descripción |
| «No known copyright restrictions» (Library of Congress, Flickr Commons) | Solo en fotos anteriores a 1900 | Crédito y enlace a la ficha |
| CC BY-NC, CC BY-NC-SA, «solo uso no comercial» (por ejemplo, Gallica) | Solo si pones `"permitir_retratos_nc": true` en `config.json` y la cuenta nunca tiene publicidad, patrocinios ni ingresos | Crédito y enlace |
| CC BY-ND, CC BY-NC-ND, «fair use», «todos los derechos reservados», licencia desconocida | No | — |

La primera línea del .txt debe decir la autoría, la licencia y el origen. Si hay foto pero falta el .txt, la foto no se usa. Esto es una guía práctica, no asesoramiento legal.

**Estilo de la cuenta:** todas las publicaciones usan el estilo **noche** (fondo oscuro, tipografía Crimson Text y acentos dorados), para que el perfil tenga una identidad única. Si la foto es grande, va a pantalla completa con un degradado oscuro; si es más pequeña, va enmarcada arriba y se funde con el fondo, para que nunca se vea borrosa. El crédito de la foto va siempre en la franja inferior. Los estilos **papel** y **tinta** siguen disponibles: para alternarlos, añádelos a `"estilos"` en `config.json`.

**Automatizar los retratos con otro programa:** cualquier proceso que deje esos dos archivos en `retratos/` con el nombre correcto funciona sin tocar nada más. El nombre del archivo es el nombre de la persona en minúsculas, sin tildes y con guiones (función `slug_autor` de `scripts/tarjeta.py`). La lista de nombres está en `retratos/FALTAN.md`.

**Prioridad de las citas con foto:** cada publicación elige primero, por orden de llegada, las citas cuya autora o autor tiene retrato. Las de solo texto salen cuando no queda ninguna con foto, o cuando llevan más de `dias_maximos_sin_retrato` días (120 por defecto) esperando en la cola, para que no se queden atrás para siempre. Para que ninguna foto salga borrosa, nunca se amplía más de `retrato_ampliacion_maxima` veces (1,6): si no cabe nítida a pantalla completa, se usa la versión enmarcada del mismo estilo. Una foto que no se vería nítida en ningún estilo, o con el lado corto por debajo de `retrato_lado_minimo` píxeles (600), no se usa; `retratos/FALTAN.md` lo indica.

**Solo citas con foto (activado):** `"exigir_retrato": true` en `config.json` hace que solo se publiquen citas con retrato; las demás esperan en la cola hasta que aparezca su foto. Si ninguna cita de la cola tiene foto, ese día no se publica nada. Para volver a permitir tarjetas de solo texto, pon `false`.

## Cómo es cada publicación

Cada publicación es un **carrusel de tres imágenes** (o dos, si la cita está en español y no tiene contexto):

1. **La cita**, con el retrato de la autora o el autor.
2. **Quién fue**: el retrato en pequeño y en blanco y negro, una biografía breve y **qué leer**, con la edición digital gratuita donde está el texto.
3. **De dónde sale**: el contexto, el texto en su lengua original y dónde se ha verificado palabra por palabra.

El pie de foto empieza por la cita, explica por qué se publica ese día (si hay una efeméride o un tema de actualidad), añade el contexto, **una pregunta para conversar**, quién fue, qué leer, una invitación sobria a guardar o compartir, las fuentes y **5 hashtags** (el máximo que admite Instagram desde diciembre de 2025): #VocesAlMargen, el nombre de la persona, el del día o el tema si lo hay, y los del tema de la cita.

Si la cita tiene `gancho`, la portada lo muestra encima de la frase, y el carrusel termina con una imagen con la pregunta.

**Reels:** los martes y viernes, `.github/workflows/reels.yml` convierte en Reel una cita que ya se publicó como carrusel (`scripts/reel.py` y `scripts/publicar_reel.py`). No gasta citas de la cola. La música la compone el propio programa. Para pausarlos: Actions → Publicar Reel → «…» → *Disable workflow*.

Si Instagram rechazara el carrusel, se publica solo la tarjeta de la cita, para no perder el día. Para volver a imagen única, pon `"carrusel": false` en `config.json`.

### Qué se publica cada día

1. **Efemérides**: citas cuyo aniversario (de nacimiento o muerte) es redondo o cae justo ese día, o que están enlazadas a un día internacional de `data/efemerides.json` en los próximos 3 días (`ventana_efemerides_dias`).
2. **Actualidad**: citas que la tarea de búsqueda ha enlazado con un tema del momento, hasta la fecha `hasta`.
3. **El resto**, por orden de llegada.
4. Las citas con una efeméride en los próximos 12 días (`reserva_efemerides_dias`) **se guardan** para ese día, salvo que no quede otra cita disponible.

Siempre van primero las citas con foto. `dias_publicacion` indica los días de la semana en que se publica (0 = lunes): si cambias la línea `cron` de `publicar.yml`, cámbialo también.

## Cambiar cosas

- **Hora de publicación:** línea `cron` de `.github/workflows/publicar.yml`. Está en hora UTC.
- **Nombre y usuario que salen en la tarjeta:** `config.json`.
- **Pausar la cuenta:** Actions → Publicar en Instagram → «…» → *Disable workflow*.
- **Añadir una cita a mano:** sigue la plantilla de [CRITERIOS.md](CRITERIOS.md) y añádela a `data/citas.json` con estado `pendiente`. Se verificará sola.

## Archivos

```
config.json                 nombre de la cuenta, estilos, ajustes
data/citas.json             cola de citas y su estado
data/token.enc              token de Instagram renovado, cifrado (solo se descifra con tu secreto)
scripts/verificar.py        verificación palabra por palabra contra la fuente
scripts/validar.py          reglas de formato y de dominio público
scripts/tarjeta.py          generador de las tarjetas 1080 × 1350
scripts/publicar.py         publicación en Instagram con la API oficial
retratos/                   fotos y créditos que añades tú; FALTAN.md dice cuáles faltan
publicadas/                 tarjetas ya publicadas
informes/verificacion.md    resultado de la última verificación
FUENTES.md                  lista pública de citas publicadas con su fuente
CRITERIOS.md                reglas editoriales y de verificación
```

Tipografías: Crimson Text y Fira Sans, con licencia SIL Open Font License (ver `fonts/`).
