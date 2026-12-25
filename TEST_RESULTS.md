# Resultados de pruebas

## Pruebas físicas

**Todavía no hay ninguna medida de detección.** Según el usuario, el sistema ya se instala en el Redmi Note 11S, se abre en Safari en un iPhone 14 Pro Max y ha completado una grabación de habitación vacía. No se han recibido aún los datos del diagnóstico.

| Prueba | Resultado | Fecha | Muestra |
|---|---|---|---|
| Diagnóstico en el Xiaomi | Ejecutado por el usuario. Informe sin recibir | 25/12/2026 | 1 |
| Reacción al entrar en la habitación | El usuario comunica «Perturbación detectada» al entrar. Observación suelta: no mide aciertos ni falsas alarmas | 25/12/2026 | 1 |
| Ritmo real de actualización | Pendiente | | |
| 2,4 GHz frente a 5 GHz | Pendiente | | |
| Prueba ciega de movimiento | Pendiente | | |
| Falsas alarmas por hora | Pendiente | | |
| Zonas o puertas | Pendiente | | |
| Fluidez en el iPhone | Pendiente | | |
| Importar un escaneo LiDAR real | Leído en el entorno de desarrollo: 4 paredes y 3 huecos, con la misma superficie que indica la app. Falta comprobar las medidas con cinta | 25/12/2026 | 1 archivo |

## Pruebas de software (25 de diciembre de 2026)

Usan señales sintéticas que solo existen en `tests/`. **Demuestran que el código hace lo previsto, no que detecte personas.** Las señales de prueba separan movimiento y reposo mucho mejor de lo que cabe esperar en la realidad.

| Prueba | Resultado |
|---|---|
| 125 pruebas automáticas de Python | Superadas |
| Importar un escaneo RoomPlan sintético, girado y en seis variantes de formato | Superado |
| Compilación y 3 pruebas de la app Android en GitHub Actions | Superadas |
| Comprobación de los 15 módulos web | Superada |
| Recorrido completo en Chromium emulando un iPhone 14: vincular, calibrar, detectar, perder la señal, detener | Superado |
| Entrenar, informe, prueba ciega, editor, cobertura, avatares y modo horizontal | Superado |

Propiedades comprobadas de forma automática:

- Arranca apagado y al detener no queda ningún dato en memoria.
- Diez minutos de señal tranquila no producen detecciones.
- «Movimiento» no aparece hasta superar la prueba ciega, y se bloquea si cambia la configuración.
- Las grabaciones de prueba no llegan nunca al entrenamiento.
- Ninguna grabación se reparte entre entrenamiento y validación.
- Con categorías sin relación con la señal, el resultado ronda el azar.
- Una persona simulada no se absorbe como ruido ambiental.
- Sin vincular no se accede a nada; un token de receptor no puede ver ni controlar.

No probado: Safari real (se usó Chromium), consumo de batería, temperatura, sesiones de horas y MIUI.
