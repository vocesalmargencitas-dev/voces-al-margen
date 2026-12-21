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
- Para la tarjeta, la frase debe tener entre 6 palabras y 320 caracteres. Las mejores suelen tener entre 15 y 45 palabras.

### Frases que la gente quiere guardar y compartir

Antes de añadir una cita, pregúntate si alguien la guardaría o se la enviaría a otra persona. Puntúan alto las frases que:

- **Sorprenden**: dicen algo que no esperarías de esa época, o le dan la vuelta a una idea común.
- **Siguen vivas**: hablan de algo que hoy sigue en debate (educación, trabajo, ciencia y sociedad, tecnología, salud, ciudades, naturaleza, igualdad, lenguaje, felicidad, conocimiento…).
- **Tienen una imagen o una tensión clara**, sin necesidad de explicar nada.
- **Abren una puerta**: dan ganas de saber quién era esa persona y de leer la obra.

Se descartan las frases solemnes pero vacías, las que necesitan un párrafo de explicación y las que solo funcionan sacadas de contexto.

## Llegar a más gente sin perder el rigor

El objetivo es que más personas descubran a autoras y autores, sus ideas y sus libros. Nunca a costa de la exactitud:

- **Nada de sensacionalismo**: ni titulares exagerados, ni «lo que nadie te contó», ni «ya lo predijo», ni atribuir a la autora o el autor una opinión sobre hechos de hoy. Se puede decir que un tema está de actualidad y que alguien escribió sobre él; no que «tenía razón» sobre el presente.
- **Sin partidismo**: no se enlaza una cita con un partido, una candidatura, una campaña electoral ni una persona política actual.
- **Sin aprovechar tragedias**: no se enlazan citas con catástrofes, crímenes, guerras o muertes recientes.

Campos de la cita que sirven para esto (`scripts/validar.py` los comprueba):

- `pregunta` (**obligatoria**): una pregunta abierta para invitar a comentar, entre ¿ y ?, de 15 a 160 caracteres. Debe poder responderla cualquiera desde su experiencia o su opinión, sin sesgo ni respuesta correcta implícita, y sin poner palabras en boca de la autora o el autor.
- `gancho` (**muy recomendado**): la línea que va encima de la cita en la portada y que abre el pie de foto y el Reel. Sitúa la frase para quien no conoce a la persona: cuándo, quién (por oficio, sin nombre) o qué pregunta responde. De 15 a 72 caracteres, sin punto final. Solo con datos que ya estén en `contexto`, `bio` o `localizacion`. Nada de «no creerás», «lo que nadie te contó» ni superlativos. Ejemplos: «Harvard, 1900. Una astrónoma pregunta por su sueldo», «1898. ¿Existe una «mente femenina»?». Si falta, se usa la portada antigua y la cita no tiene Reel.
- `etiquetas`: **hasta 3** hashtags concretos del tema (Instagram admite 5 por publicación; los otros dos son #VocesAlMargen y el nombre de la persona). Mejor temas específicos y con comunidad (#mujeresenlaciencia, #historiadelaciencia, #filosofía) que genéricos (#frases, #motivación).
- `aniversarios` (recomendado): fechas exactas de nacimiento y muerte (`AAAA-MM-DD`, calendario gregoriano) **comprobadas** en una fuente fiable (MacTutor, Britannica, Real Academia de la Historia, una universidad…), con su URL en `fuente`. Si no se conoce la fecha exacta, no se pone. La cuenta publica la cita cerca de su aniversario cuando es redondo o cae en día de publicación.
- `dias`: días internacionales de `data/efemerides.json` con los que la cita tiene una relación clara (por ejemplo, `dia-mujer-ciencia` para una científica, `dia-libro` para una cita sobre la lectura). No se fuerza: mejor ninguno que uno traído por los pelos.
- `actualidad` (opcional): enlaza la cita con un tema que está en la conversación pública **esta semana**. Objeto con:
  - `tema`: el asunto, en pocas palabras.
  - `nota`: una frase neutral y comprobable que explica por qué la cita viene a cuento hoy, como «Esta semana la UNESCO ha publicado su informe mundial sobre la educación.» Máximo 280 caracteres.
  - `fuente`: URL de una noticia o fuente institucional fiable que confirma la nota.
  - `hasta`: fecha (`AAAA-MM-DD`) a partir de la cual el tema deja de estar de actualidad; normalmente entre 7 y 14 días.
  - `hashtag` (opcional): el hashtag del tema, si existe uno sobrio y extendido.
  Buenos temas: un descubrimiento científico, un premio (Nobel, Princesa de Asturias…), un aniversario cultural, un informe internacional, un debate social amplio (inteligencia artificial y trabajo, educación, salud mental, clima, ciudades…).
- `lectura` (opcional): si la obra de la cita no es la mejor puerta de entrada (por ejemplo, una carta), el libro que se recomienda leer, que debe estar en la fuente gratuita enlazada.
- `hashtag_autor` (opcional): si el nombre completo da un hashtag confuso o que ya usa otra persona.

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
- `etiquetas`: hasta tres hashtags del tema, en español (ver «Llegar a más gente»).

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
  "gancho": "1892. Quién habla o qué pregunta responde",
  "tipo_texto": "original",
  "contexto": "",
  "bio": "Dos o tres frases con datos comprobados.",
  "fuente_nombre": "Wikisource",
  "fuente_url": "https://…",
  "urls_verificacion": ["https://…"],
  "etiquetas": ["#tema", "#disciplina", "#mujeresenlaciencia"],
  "pregunta": "¿Pregunta abierta para conversar?",
  "aniversarios": {"nacimiento": "1820-01-31", "muerte": "1893-02-04", "fuente": "https://…"},
  "dias": ["dia-mujer-ciencia"],
  "actualidad": {"tema": "…", "nota": "…", "fuente": "https://…", "hasta": "2026-12-31", "hashtag": "#…"},
  "verificacion": null
}
```

`aniversarios`, `dias` y `actualidad` son opcionales: si no se pueden comprobar, se omiten (no se dejan vacíos con datos inventados).
