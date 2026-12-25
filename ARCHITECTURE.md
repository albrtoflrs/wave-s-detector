# Arquitectura

```
Xiaomi (Termux)                                          iPhone (Safari)
┌──────────────────────────────────────────────┐        ┌───────────────────┐
│ Termux:API ─┐                                │  SSE   │ Monitor 3D        │
│ App Android ┼─> adquisición ─> procesamiento ├───────>│ Calibración       │
│ Otros ──────┘        │              │        │        │ Laboratorio       │
│                 calibración ─> detección     │<───────┤ Editor, historial │
│                      │              │        │  HTTP  └───────────────────┘
│                 SQLite local   niveles 0–5   │
└──────────────────────────────────────────────┘
```

## Módulos (`wavevision/`)

| Componente pedido | Ubicación |
|---|---|
| 01 Diagnóstico | `hardware/diagnostics.py` |
| 02 Adquisición | `acquisition/`: fuentes, calidad, ritmo real, varios receptores |
| 03 Procesamiento | `signal/`: filtros, estadísticas, características por ventana |
| 04 Calibración | `calibration/protocol.py`, grabación en `core.py` |
| 05 Huella espacial | tareas `zona` y `direccion` en `ml/trainer.py` |
| 06 Aprendizaje | `ml/`: siete modelos en Python puro |
| 07 Movimiento | `detection/baseline.py`, `pipeline.py`, `states.py` |
| 08 Zonas | `pipeline.py` + `ml/` |
| 09 Seguimiento | `tracking/hmm.py`: suaviza zonas, no dibuja trayectorias |
| 10 Habitación | `mapping/` |
| 11 Visualización 3D | `web/js/scene.js`, `avatar.js` |
| 12 Servidor | `server/app.py` |
| 13 Interfaz móvil | `web/` |
| 14 Evaluación | `evaluation/` |
| 15 Privacidad | `privacy/`: base de datos local y vinculación |

`core.py` los coordina. La estructura difiere de la propuesta inicial porque un único paquete de Python se importa y se prueba mejor que quince carpetas sueltas.

## Decisiones

- **Sin dependencias.** FastAPI exige compilar Rust en Termux. El servidor usa la biblioteca estándar.
- **SSE en lugar de WebSockets.** El iPhone solo recibe; las órdenes van por HTTP. SSE se reconecta solo.
- **Modelos en Python puro.** Con decenas de grabaciones no hace falta más. Se elige el más sencillo entre los que rinden igual.
- **Three.js incluido** en un solo archivo de 600 KB: el iPhone no necesita Internet.
- **Una sola escena WebGL** compartida entre pantallas, por los límites de memoria de Safari.
- **La misma cadena** (`Pipeline`) se usa en directo y al evaluar grabaciones.
- **Un único periodo de refresco por perfil.** Estimarlo por grabación filtraría la etiqueta al clasificador.

## Cómo se decide

1. Se descartan las consultas repetidas dentro de un mismo refresco.
2. Con 4 o más actualizaciones se calculan las características de la ventana.
3. La anomalía es la variación dividida por el límite observado con la habitación vacía.
4. Histéresis: umbral doble, confirmación, duración mínima y enfriamiento.
5. Si hay modelo de movimiento, decide él; si no, decide la anomalía.
6. El estado se traduce a un nivel visual **limitado por lo que ha superado la prueba ciega**.

## Compuertas de validación (`evaluation/bench.py`)

- **Movimiento:** 10 ensayos ciegos por categoría, precisión ≥ 85 %, sensibilidad ≥ 80 % e intervalos de confianza por encima del azar.
- **Zonas:** 8 ensayos por zona, 60 % de acierto en cada una y resultado claramente superior al azar.
- **Avatar (nivel 5):** además, 3 zonas o más, 80 % de acierto equilibrado y ensayos en 2 días distintos.
- Cada evaluación guarda una huella de la configuración. Si cambia el modelo, la referencia o la sensibilidad, deja de ser válida.

## Seguridad

- Solo acepta clientes de redes privadas y comprueba `Host` y `Origin`.
- Código de 6 cifras de un solo uso, con bloqueo tras 5 fallos. Los tokens se guardan como huella SHA-256.
- Los receptores externos tienen un token que solo permite enviar mediciones.
- Sin HTTPS: alguien dentro de tu red WiFi podría observar el tráfico.

## Añadir un receptor

Envía a `POST /api/ingest`, con la cabecera `Authorization: Bearer <token>`:

```json
{"receiver": "esp32-1", "rssi": -61, "freq": 2437}
```

`receiver`: minúsculas, números y guiones. Sus características se añaden con prefijo y los modelos las usan al volver a entrenar.
