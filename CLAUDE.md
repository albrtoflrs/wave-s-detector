# WaveVision 3D

Detección experimental de movimiento mediante el RSSI de la WiFi doméstica. Python en un Xiaomi (Termux), interfaz web en un iPhone. Lee también `PROGRESS.md` antes de continuar.

## Usuario

Habla español y trabaja solo con los dos móviles: sin ordenador y con presupuesto 0. Las instrucciones que se le den tienen que poder hacerse desde el Xiaomi o el iPhone. Toda la interfaz y la documentación van en español.

## Reglas de veracidad (no negociables)

- Nada inventado: ni personas, ni posiciones, ni mediciones, ni precisión.
- No hay fuentes simuladas en `wavevision/`. Los datos sintéticos viven solo en `tests/`.
- «Movimiento», zonas y avatar solo aparecen si `evaluation/bench.py` lo autoriza tras una prueba ciega.
- Los niveles visuales 6 a 8 están bloqueados en `detection/levels.py`. No desbloquear con RSSI.
- Etiquetas permitidas: las de `truth.py`.
- Las pruebas de software nunca se presentan como físicas. Resultados reales, solo en `TEST_RESULTS.md` con fecha y muestra.
- No relajar umbrales ni compuertas para que una función «apruebe».

## Hardware

- Redmi Note 11S: Helio G96, WiFi 5 (no WiFi 6), sin CSI. RSSI entero cada 3–6 s según Android; el real está por medir.
- MR70X: revisión sin confirmar (V1 MediaTek, V2 Qualcomm). Firmware oficial, sin tocar.
- iPhone 14 Pro Max (confirmado por el usuario): visor. Safari no lee RSSI ni el LiDAR.

## Restricciones

Sin root, bootloader ni firmware. Sin servicios de pago, nube, cámaras, micrófonos ni GPS. Excepción autorizada por el usuario: escanear la habitación una vez con el LiDAR del iPhone, mediante una app externa, solo para dibujar el plano (`mapping/roomplan.py`). El LiDAR no interviene en la detección. El repositorio es **público**: nunca subir datos de `~/.wavevision`, tokens ni planos reales.

## Órdenes

```bash
python -m pytest -q            # pruebas
node scripts/check_web.mjs     # módulos web
./scripts/vendor_three.sh      # regenerar Three.js (si se añade algo a three-entry.js)
```

Servidor con sensor falso, para revisar la interfaz:

```bash
PATH="$PWD/tests/fake_bin:$PATH" WAVEVISION_HOME=/tmp/wv WV_FAKE_SCENE=/tmp/escena.txt ./start.sh
```

`/tmp/escena.txt` contiene `reposo`, `movimiento` o `sin_senal`.

## Convenciones

- Solo biblioteca estándar de Python (3.10+). Sin dependencias nuevas: Termux las compila mal.
- La detección en vivo y la evaluación comparten `detection/pipeline.py`. No duplicar lógica.
- El periodo de refresco es único por perfil (`Core._period`); estimarlo por grabación filtra la etiqueta.
- La unidad estadística es la grabación, nunca la ventana.
- El aprendizaje diario (`calibration/daily.py`) solo aprende de respuestas humanas, nunca de sus propias predicciones, y no abre compuertas de validación.
- Web sin compilación: módulos ES, DOM con `h()` de `util.js`, sin `innerHTML` y sin recursos de Internet.
- Los efectos 3D se atenúan o activan con datos reales; su forma es ilustrativa y se rotula así.
- Cualquier cambio de esquema de SQLite debe conservar los datos existentes.

## Al terminar cada sesión

Actualiza `PROGRESS.md`, y `TEST_RESULTS.md` si hubo pruebas físicas.
