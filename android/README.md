# WaveVision Sensor

App Android mínima que lee el RSSI de la conexión WiFi del propio móvil y lo envía al servidor local.

- No pide ubicación, cámara, micrófono ni almacenamiento.
- Mientras la detección está apagada solo pregunta al servidor si debe empezar; no lee la señal.
- Solo acepta direcciones de la red local.
- Muestra un aviso permanente mientras está activa.

**Estado: implementada sin validación física.** Que compile no demuestra que funcione en el Redmi Note 11S.

## Instalar

1. Descarga el artefacto `WaveVisionSensor` de la última ejecución de CI (hay que iniciar sesión en GitHub) y descomprímelo.
2. Abre `WaveVisionSensor.apk` y permite instalar aplicaciones de ese origen.
3. Con `./start.sh` en marcha, escribe el código de Termux y pulsa **Vincular** y después **Activar sensor**.
4. Ajustes → Aplicaciones → WaveVision Sensor → Ahorro de batería → **Sin restricciones**.

Cada compilación se firma con una clave de depuración distinta: para actualizar, desinstala la versión anterior.

## Otro Android como segundo receptor

Escribe la dirección que muestra Termux (por ejemplo `192.168.1.100:8080`) y un nombre distinto de `xiaomi`, como `movil-2`. Déjalo quieto. Sus mediciones se suman a las del Xiaomi al entrenar.

## Compilar

`gradle testDebugUnitTest assembleDebug` con JDK 17, Gradle 8.10 y el SDK de Android 35.
