# Criterios editoriales y de verificación

Estas reglas valen para cualquiera que añada citas a `data/citas.json`, sea una persona o la tarea semanal automática. `scripts/validar.py` comprueba las que se pueden comprobar sin conexión. `scripts/verificar.py` comprueba en la fuente, palabra por palabra, que el texto existe.

## A quién citamos

- Personas **poco conocidas por el gran público** que trabajaron en humanidades, filosofía, ciencias, medicina, matemáticas, derecho, pedagogía o pensamiento social.
- **Al menos 6 de cada 10 citas deben ser de mujeres.**
- Buscamos variedad de épocas, disciplinas, lenguas y regiones: España, América Latina, Europa, Asia, África… siempre que exista un texto digitalizado fiable.
- Evitamos a las figuras archiconocidas (Einstein, Curie, Darwin, Newton, Wollstonecraft, Beauvoir, Lovelace, Frida Kahlo, etc.). Si una persona famosa aparece, debe ser con una faceta poco conocida.
- Como máximo **una cita por persona** en la cola al mismo tiempo. Nunca repetimos una cita ya publicada.

## Dominio público (obligatorio)

- La persona autora murió hace **más de 80 años**. En 2026, eso significa en 1945 o antes. Así la obra está en dominio público en España y en la mayoría de países.
- Si el texto original que verificamos es una traducción ajena (por ejemplo, del ruso al inglés), la persona traductora también debe cumplir la regla: campo `traductor_fallecimiento`.
- Los retratos solo los añade el usuario en `retratos/`, con una licencia admitida en la tabla «Licencias de las fotos» del README y su crédito. La búsqueda automática de citas no busca ni añade fotos.

## Qué frase vale la pena

- Se entiende sola, sin contexto, y **no tergiversa** lo que la autora o el autor pensaba en ese pasaje.
- Aporta una idea, un argumento o una imagen memorable, no un tópico de autoayuda.
- Nada ofensivo ni discriminatorio, aunque fuera habitual en su época.
- Para la tarjeta, la frase debe tener entre 6 palabras y 320 caracteres.

## Fuentes admitidas para verificar

La cita se copia **literalmente** de una edición digital del **texto original** en una de estas fuentes:
Wikisource, Project Gutenberg, Projekt Gutenberg-DE, Project Runeberg, Biblioteca Virtual Miguel de Cervantes, Biblioteca Digital Hispánica (BNE), Gallica (modo texto), Internet Archive (texto completo `_djvu.txt`), HathiTrust (texto completo), Proyecto Filosofía en español (filosofia.org), Marxists Internet Archive, Memoria Chilena, bibliotecas universitarias y ediciones académicas en abierto.

**No valen como fuente** (como mucho, sirven de pista): webs de frases célebres (Goodreads, BrainyQuote, AZ Quotes, Proverbia, citas.in…), Wikiquote, Pinterest, redes sociales, blogs o artículos que no reproducen el texto completo.

Cada URL de `urls_verificacion` debe devolver el pasaje como texto (HTML o TXT), no solo como PDF escaneado o imagen. Si una obra está partida en capítulos, se usa la página del capítulo.

## Cómo se transcribe

- `texto_original`: copia exacta de la fuente, sin modernizar ni corregir. Se puede omitir un tramo con `[…]`, nunca cambiar palabras.
- `texto_tarjeta`:
  - Si el original está en español (`tipo_texto: "original"`), debe tener **exactamente las mismas palabras**. Solo se permite cambiar la mayúscula inicial o la puntuación final.
  - Si está en otra lengua (`tipo_texto: "traduccion"`), lleva una traducción propia, fiel y sobria, sin embellecerla. Si se traduce a partir de otra traducción, lo explica `nota_traduccion`.
- `contexto` (opcional): una frase que parafrasee fielmente lo que rodea la cita.
- `bio`: dos o tres frases con datos comprobados en una fuente fiable (enciclopedia, universidad, institución). Sin superlativos del tipo «la primera…» salvo que la fuente lo diga claramente.
- `etiquetas`: tres hashtags en español.

## Ciclo de vida de una cita

`pendiente` → (verificación automática) → `verificada` o `rechazada` → (segunda verificación justo antes de publicar) → `publicada`.

Las rechazadas no se borran. Si el problema es la URL, se puede corregir la URL, volver a poner `pendiente` y dejar que se verifique otra vez. Si la frase no aparece en ninguna fuente fiable, se queda rechazada: probablemente esté mal atribuida.

## Plantilla de una cita

```json
{
  "id": "apellido-tema-breve",
  "estado": "pendiente",
  "autor": "Nombre Apellido",
  "fechas": "1820–1893",
  "fallecimiento": 1893,
  "disciplina": "Astronomía",
  "obra": "Título de la obra",
  "anio_obra": "1892",
  "localizacion": "cap. II / p. 45 / edición",
  "idioma": "es",
  "texto_original": "Texto exacto copiado de la fuente",
  "texto_tarjeta": "Texto exacto copiado de la fuente.",
  "tipo_texto": "original",
  "contexto": "",
  "bio": "Dos o tres frases con datos comprobados.",
  "fuente_nombre": "Wikisource",
  "fuente_url": "https://…",
  "urls_verificacion": ["https://…"],
  "etiquetas": ["#tema", "#disciplina", "#mujeresenlaciencia"],
  "verificacion": null
}
```
