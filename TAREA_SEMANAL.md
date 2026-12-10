# Tarea programada de búsqueda de citas

Claude la ejecuta dos veces por semana (domingo y miércoles, 20:37, hora de Madrid). Instrucciones que recibe:

1. Localizar este repositorio y clonarlo con permiso de escritura.
2. Leer [CRITERIOS.md](CRITERIOS.md), `data/citas.json` e `informes/verificacion.md`. Si ya hay 60 citas o más entre las `verificada` y las `pendiente`, terminar sin cambios.
3. Intentar arreglar las citas rechazadas por problemas de URL, buscando una URL mejor en una fuente admitida. Las que no aparecen en ninguna fuente fiable se quedan rechazadas.
4. Buscar entre 8 y 12 citas nuevas que cumplan los criterios: al menos un 60 % de mujeres, dominio público, texto copiado exactamente de una edición digital del original y biografía con datos comprobados.
5. Añadirlas como `pendiente` y ejecutar `scripts/validar.py` hasta que no haya errores.
6. Hacer commit y push. El push lanza el workflow «Verificar citas», que comprueba cada cita palabra por palabra en la fuente.
7. Revisar el resultado y corregir una vez las rechazadas por problemas de URL.
8. No tocar scripts, workflows, configuración ni citas publicadas. No publicar en Instagram: de eso se encarga el workflow diario.
