# Progreso

## Estado por fases

| Fase | Estado |
|---|---|
| 0 Investigación | Hecha. Falta la revisión del router y la versión de Android |
| 1 Repositorio y arquitectura | Hecha |
| 2 Diagnóstico | Programado. **Falta ejecutarlo en el Xiaomi** |
| 3 Adquisición | Programada. Falta comprobarla en el Xiaomi |
| 4 Servidor y conexión con iPhone | Programados. Falta comprobarlos en Safari real |
| 5 Panel de señal | Programado |
| 6 Procesamiento | Programado |
| 7 Perturbaciones | Programado. Depende de la calibración real |
| 8 Calibración | Programada. Sin grabaciones reales |
| 9 Modelos | Programados. Sin entrenar con datos reales |
| 10 Editor 3D | Programado |
| 11 Visualización WiFi | Programada |
| 12 Cobertura | Programada. Sin recorrido real |
| 13 Puertas | Herramientas listas. Depende de experimentos |
| 14 Zonas | Herramientas listas. Depende de experimentos |
| 15 Seguimiento | Solo suavizado entre zonas. Trayectorias bloqueadas |
| 16 Avatares | Biblioteca lista. Solo aparecen con zona validada |
| 17 Varias personas y presencia quieta | Varias personas: incompatible. Presencia quieta: sin datos |
| 18 Optimización | Calidad gráfica adaptativa. Falta medir en los dos móviles |
| 19 Validación | Solo software |
| 20 Versión estable | Pendiente de las pruebas físicas |

## Resultados físicos reales

Instalación en el Xiaomi, conexión del iPhone y primera calibración de habitación vacía, comunicadas por el usuario. Primera «Perturbación detectada» al entrar en la habitación (una observación). Sin cifras todavía.

## Sesión del 25 de diciembre de 2026

**Hecho:** versión 0.1.0 completa (ver CHANGELOG.md).

**Decisiones:** servidor sin dependencias; niveles 6 a 8 bloqueados; ninguna fuente simulada en el producto; una prueba ciega es la única forma de validar una función.

**Problemas encontrados y resueltos:**

- Una palabra reservada de GLSL impedía dibujar las ondas esféricas.
- Entrar directamente al editor fallaba por el orden de carga.
- Al detener la detección se liberaba el bloqueo de reposo y el servidor podía dormirse.
- Una variación mínima del ritmo estimado inutilizaba los modelos entrenados.
- Si Termux:API se colgaba, cada consulta dejaba un proceso huérfano.

**Pendiente de saber:** revisión del MR70X, versión de Android del Redmi, ritmo real del RSSI.

## Sesión del 25 de diciembre de 2026 (continuación)

**Decisión del usuario:** usar el LiDAR del iPhone 14 Pro Max para copiar la habitación real. Solo para el plano.

**Hecho:** `mapping/roomplan.py` convierte el JSON de RoomPlan en habitación editable; se carga desde Editor 3D → Archivos. Acepta varias variantes del formato. **Sin probar con un archivo real:** no se pudo consultar un ejemplo oficial ni la ficha de la app RoomTrace. Si el archivo del usuario no se reconoce, adaptar el lector con su estructura, sin subir el archivo al repositorio.

**Primer uso real en el Xiaomi:** al instalar git sin actualizar antes Termux, git falló con «CANNOT LINK EXECUTABLE … libcrypto.so.4». Corregidos README e `install.sh`: primero se actualiza todo Termux.

**Escaneo real recibido:** la app exporta un plano por líneas (paredes con inicio y final, huecos sobre su pared), no el JSON de Apple. Añadido a `roomplan.py`. Orientación comprobada con las cuatro posiciones de cámara del propio archivo: y = +Z, sin espejo. No trae muebles. Incluye fotos de las paredes y altitud: el iPhone descarta las fotos antes de enviar y el resto se ignora. El archivo no está en el repositorio ni debe estarlo.

**Quejas del usuario tras unas 30 grabaciones:** demasiados pasos manuales, y al entrar una segunda vez el monitor siguió en «señal estable». Añadido el modo automático. El fallo de detección sigue sin diagnosticar: faltan la captura del Laboratorio (intensidad y ritmo) y el informe. El Xiaomi está en el lado opuesto al router.

**Petición del usuario:** no hacer ejercicios uno a uno. Añadido el aprendizaje diario, para todas las actividades y no solo el movimiento. Probado con señal simulada; sin uso real.

## Próxima tarea

Recibir el informe del diagnóstico. El usuario sigue con la prueba en vivo, las 5 repeticiones por categoría, el entrenamiento y la prueba ciega.

Recibir el diagnóstico del Xiaomi (`~/.wavevision/diagnostico.txt` o la pantalla de Inicio) y ajustar ventana y ritmo a lo medido.
