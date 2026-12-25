# Hoja de ruta

## Siguiente: necesita tus manos

1. Instalar en el Xiaomi y ejecutar el diagnóstico.
2. Confirmar la revisión del router (etiqueta de la base).
3. Referencia de habitación vacía y piloto.
4. Prueba ciega.

## Después, según los resultados

- Si el refresco es de 3 a 6 s: comparar Termux con la app Android y con el modo de desarrollador.
- Si el movimiento se separa bien: interferencias, bandas y posiciones.
- Si las zonas se separan: 2 días de ensayos para el nivel 5.
- Si no se separan: segundo receptor (otro Android o el iPhone con Atajos).

## Por investigar

- `cmd wifi set-poll-rssi-interval-msecs`: existe en Android y podría acelerar el refresco mediante depuración inalámbrica desde el propio móvil. No está confirmado que funcione sin root.
- Presencia de una persona quieta mediante el nivel medio.
- Persistencia del modelo entre días.

## Ampliaciones con coste o riesgo

- **Dos o tres placas ESP32** con ESP-CSI: el mayor salto posible, por pocos euros. La entrada de receptores ya está preparada; el procesamiento de CSI no.
- **OpenWrt en el MR70X V1:** podría dar señal por antena y quizá CSI. Cambiar el firmware puede dejar el router inservible. No se recomienda.

## Descartado en esta versión

- SVM, gradient boosting, DTW, Isolation Forest y TensorFlow Lite: sin datos reales que justifiquen más complejidad.
- FFT y wavelets con refresco lento: la FFT solo se activa a partir de 4 actualizaciones por segundo.
- Trayectorias, varias personas y cuerpo (niveles 6 a 8).
