# Límites

## El límite principal

Android entrega **un número entero en dBm cada 3 a 6 segundos**. De ahí sale todo lo demás:

- **No se ve el movimiento en detalle.** Una persona cruza la línea entre router y Xiaomi en uno o dos segundos, y puede hacerlo entre dos lecturas.
- **La respuesta no es inmediata.** Hacen falta al menos 4 lecturas nuevas para decidir. Con un refresco de 3 s son unos 10 segundos, así que **la meta de menos de 3 segundos no es alcanzable** con este ritmo.
- **No hay Doppler, respiración ni velocidad.** Con una lectura cada 3 s solo se observan cambios más lentos que 0,17 Hz.
- **Los cambios menores de 1 dB desaparecen** en el redondeo.

Consultar más rápido no lo soluciona: Android repite el último valor.

## Qué no se puede hacer, y por qué

| Objetivo | Motivo |
|---|---|
| Contar o separar personas | Todas alteran el mismo número |
| Posición exacta | Muchas posiciones distintas producen el mismo valor |
| Trayectorias | Requiere varias posiciones fiables por segundo |
| Postura o esqueleto | Los trabajos publicados usan CSI, varias antenas y entrenamiento con cámaras |
| Mapa automático de la habitación | Una intensidad en un punto no contiene geometría. Por eso hay un editor manual |

Los niveles visuales 6, 7 y 8 están bloqueados en el código (`detection/levels.py`). Entrenar más no los desbloquea.

## Qué puede engañar al sistema

- Puertas, ventiladores, cortinas, mascotas y vecinos al otro lado de la pared.
- El propio router, si cambia de canal o de potencia.
- Mover el Xiaomi unos centímetros: hay que volver a calibrar.
- Días distintos: temperatura, humedad y muebles cambian la señal.

Por eso «perturbación» nunca se muestra como «persona». Y **«señal estable» no significa «habitación vacía»**: alguien quieto puede no notarse.

## Límites del método

- La validación cruzada es optimista, porque elige el mejor modelo con los mismos datos. La cifra válida es la de la prueba ciega.
- Repetir la prueba ciega hasta aprobar la invalida. Si cambias algo, graba ensayos nuevos.
- El aprendizaje diario depende de lo que recuerde la persona, y casi todos sus ejemplos vienen de momentos que el detector ya había notado. Sus aciertos son orientativos.
- Con 10 ensayos por categoría, un 100 % de aciertos significa «entre el 72 % y el 100 %». La interfaz muestra siempre el intervalo.
- Para afirmar menos de una falsa alarma por hora hacen falta unas 3 horas sin ninguna.
- La latencia medida incluye el llenado inicial de la ventana: es una cota superior.
- La prueba de zonas evalúa grabaciones completas; en directo hay además un suavizado temporal.

## No sirve como sistema de seguridad

No lo uses como alarma, para vigilar a nadie ni para cuidar de personas dependientes.
