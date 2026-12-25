# WaveVision 3D

Sistema experimental que mide cómo cambia la señal WiFi de tu propia red cuando alguien se mueve en la habitación, y lo muestra en 3D en el iPhone.

- **Xiaomi (Termux):** lee la señal real, la procesa y sirve la interfaz.
- **iPhone (Safari):** muestra la habitación, controla el sistema y guía la calibración.
- Sin Internet, sin cuentas, sin cámaras, sin micrófonos y sin coste.

> **Estado: el programa funciona y está probado como software. Todavía no se ha probado con tu Xiaomi ni en tu habitación.** Ningún resultado de este repositorio es una medición física. Mira [TEST_RESULTS.md](TEST_RESULTS.md).

## Qué esperar

| Función | Estado |
|---|---|
| Ver la intensidad WiFi real y su ritmo de actualización | Implementada, pendiente de comprobar en tu móvil |
| Detectar perturbaciones respecto a la habitación vacía | Experimental |
| Avisar de «movimiento probable» | Solo se activa si supera tu prueba ciega |
| Distinguir puertas o zonas | Experimental. Puede que tu habitación no lo permita |
| Detectar a alguien quieto | Pendiente de investigación |
| Contar personas, ver posturas o esqueletos | Incompatible con este hardware |

El motivo está en [LIMITATIONS.md](LIMITATIONS.md): Android entrega un único número entero (dBm) cada 3 a 6 segundos.

## Instalación en el Xiaomi

1. Desde el navegador del Xiaomi, instala **Termux** y **Termux:API** desde [F-Droid](https://f-droid.org). Los dos del mismo sitio: la versión de Google Play no sirve.
2. Abre **Termux:API** una vez. Si pide permiso de ubicación, concédelo: Android lo exige para dar datos WiFi.
3. Abre **Termux** y ejecuta, una por una. La primera tarda unos minutos; si pregunta algo, pulsa Intro:

```bash
pkg upgrade -y
```

```bash
pkg install -y git
```

```bash
git clone https://github.com/albrtoflrs/wave-s-detector.git
```

```bash
cd wave-s-detector && ./install.sh
```

4. Evita que MIUI cierre Termux: Ajustes → Aplicaciones → Termux → Ahorro de batería → **Sin restricciones**, y activa **Inicio automático**. Haz lo mismo con Termux:API.

## Uso diario

```bash
./start.sh
```

Termux muestra una dirección y un código de 6 cifras. En el iPhone, conectado a la misma WiFi, abre la dirección en Safari y escribe el código. La detección está apagada hasta que pulses **Iniciar detección**.

| Orden | Para qué |
|---|---|
| `./diagnose.sh` | Comprobar el móvil y medir el ritmo real de la señal |
| `./status.sh` | Ver si está en marcha y el código actual |
| `./stop.sh` | Apagarlo todo |
| `./update.sh` | Actualizar sin perder tus datos |

## Primeros pasos

1. **Diagnóstico** (45 segundos), caminando cerca del Xiaomi.
2. **Editor 3D:** ajusta medidas, puerta 2 y posición de los dispositivos. Con un iPhone Pro puedes escanear la habitación con una app que exporte RoomPlan en JSON e importarla en **Archivos**.
3. **Calibrar:** graba la habitación vacía y repite los ejercicios piloto de 5 a 10 veces.
4. **Entrenar** y mirar si las categorías se diferencian.
5. **Prueba ciega:** es lo único que activa «movimiento probable».

La guía completa está en [CALIBRATION.md](CALIBRATION.md).

## Problemas frecuentes

- **«CANNOT LINK EXECUTABLE … library not found»:** Termux está a medio actualizar. Ejecuta `pkg upgrade -y` y repite la orden que falló.
- **«Termux:API no responde»:** falta la app Termux:API, o procede de otra tienda que Termux.
- **El iPhone no abre la dirección:** comprueba que los dos están en la misma WiFi y que no es la red de invitados.
- **Safari avisa de que no es seguro:** es normal. La conexión es local y no usa HTTPS.
- **Se detiene solo:** revisa el paso 4 de la instalación. La detección también se apaga tras 10 minutos sin ningún visor; se cambia en Configuración.
- **El iPhone se bloquea:** Ajustes → Pantalla y brillo → Bloqueo automático. Una web local no puede impedirlo.
- **Sale «inestable» y habla de la banda:** el Xiaomi cambió entre 2,4 y 5 GHz. Conéctalo siempre a la misma.

## App opcional WaveVision Sensor

Sustituye a Termux:API para leer la señal con menos consumo. También convierte otro Android viejo en un segundo receptor. Se compila en GitHub Actions: pestaña **Actions** → última ejecución de **CI** → **Artifacts** → `WaveVisionSensor`. Detalles en [android/README.md](android/README.md).

## Privacidad

Los datos se guardan en `~/.wavevision` del Xiaomi, fuera del repositorio. No se guarda historial salvo que lo actives. No se leen nombres de red, direcciones ni dispositivos conectados. La conexión entre los móviles va sin cifrar por tu red local.

Úsalo solo en tu habitación y con el consentimiento de quien participe.

## Documentación

[Arquitectura](ARCHITECTURE.md) · [Hardware](HARDWARE.md) · [Investigación](SCIENTIFIC_RESEARCH.md) · [Límites](LIMITATIONS.md) · [Calibración](CALIBRATION.md) · [Pruebas](TEST_RESULTS.md) · [Hoja de ruta](ROADMAP.md) · [Progreso](PROGRESS.md)

Three.js se incluye con licencia MIT (`wavevision/web/vendor/three.LICENSE.txt`).
