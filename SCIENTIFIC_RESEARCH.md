# Investigación

Revisión hecha el 25 de diciembre de 2026 para decidir qué técnicas sirven con un Redmi Note 11S y un MR70X.

**Cómo leerlo.** «Fuente» indica lo encontrado mediante búsqueda. Varias páginas originales no eran accesibles desde el entorno de desarrollo, así que esos datos proceden de los extractos del buscador. Lo marcado con † es conocimiento general no comprobado en esta revisión.

## Resumen

| Técnica | Qué necesita | ¿Aplicable aquí? |
|---|---|---|
| Detección por variación de RSSI | RSSI y referencia sin movimiento | **Sí. Es la base del sistema** |
| Anomalía no paramétrica (RASID) | RSSI de varios enlaces | **Sí, adaptada a un enlace** |
| Huella RF por zonas | Diferencias repetibles entre zonas | Experimental: se decide con tus datos |
| Detección de ocupación | Cambios de nivel sostenidos | Solo como «actividad indeterminada» |
| Tomografía de radio (RTI) | Muchos nodos alrededor de la zona | No: solo hay un enlace |
| Doppler y seguimiento pasivo | CSI a cientos de paquetes por segundo † | No |
| Reconocimiento de actividad | Normalmente CSI | Solo diferencias gruesas, si aparecen |
| DensePose, WiPose | CSI de varias antenas y entrenamiento con cámaras † | No |

## Detección con RSSI

- **RASID** (Kosba, Saeed y Youssef): construye un perfil sin movimiento y detecta anomalías, con actualización del perfil. Publica una medida F de al menos 0,93 en dos entornos. [arXiv:1105.6084](https://arxiv.org/abs/1105.6084). Usaba infraestructura propia, así que **esa cifra no es trasladable a este sistema**.
- **Et Tu Alexa** (Zhu et al.): detecta presencia por habitaciones escuchando WiFi con un móvil. Reconoce que no distingue velocidad, actividad, identidad ni animales grandes. [arXiv:1810.10109](https://arxiv.org/abs/1810.10109).
- **Límites del RSSI:** es una medida gruesa, sensible al control automático de ganancia y a la orientación, y empeora al cambiar el entorno. [arXiv:2602.14004](https://arxiv.org/abs/2602.14004), [PMC4721815](https://pmc.ncbi.nlm.nih.gov/articles/PMC4721815).

**Qué hemos tomado:** perfil de habitación vacía, umbral no paramétrico (percentil 99), y actualización lenta con freno para no aprender a una persona como si fuera ruido.

## Tomografía de radio

Wilson y Patwari estiman imágenes de movimiento con la varianza de muchos enlaces; la capacidad crece aproximadamente con el cuadrado del número de nodos. [arXiv:0909.5417](https://arxiv.org/abs/0909.5417). Otros autores no lograron repetir su error de 0,6 m en el mismo tipo de prueba, lo que muestra cuánto depende del montaje. [arXiv:1110.1569](https://arxiv.org/abs/1110.1569).

**Aquí:** un enlace no forma ninguna imagen. Con receptores adicionales, la arquitectura ya admite varios enlaces.

## Sistemas con CSI

- **CSI** describe amplitud y fase por subportadora. Las herramientas clásicas usan tarjetas Intel 5300 (30 grupos) o Atheros. [Tutorial](https://arxiv.org/abs/2206.09532), [revisión de 10 años](https://arxiv.org/abs/2111.07038).
- **Widar 3.0:** 258 000 gestos en 75 dominios, con desplazamiento Doppler y perfil de velocidad corporal, a partir de tarjetas WiFi que entregan CSI. [IEEE DataPort](https://ieee-dataport.org/open-access/widar-30-wifi-based-activity-recognition-dataset).
- **DensePose From WiFi** (Geng, Huang y De la Torre): convierte amplitud y fase en 24 regiones corporales. [arXiv:2301.00250](https://arxiv.org/abs/2301.00250). El montaje usaba varias antenas emisoras y receptoras †.
- **mD-Track, Widar, WiPose:** seguimiento y postura con CSI de equipos especializados †. No encontramos una versión para móviles sin modificar.
- **Nexmon CSI:** chips Broadcom como el del Nexus 5. [Proyecto](https://www.seemoo.tu-darmstadt.de/nexmon/).
- **ESP-CSI:** CSI en placas ESP32 †. Es la ampliación más barata si algún día hay presupuesto.
- **IEEE 802.11bf-2025:** norma de detección con WiFi, publicada en septiembre de 2025. [ANSI](https://webstore.ansi.org/standards/ieee/ieee80211bf2025). Sin soporte conocido en estos dispositivos.

## Ritmo del RSSI en Android

Android consulta el RSSI cada 3 s de forma predeterminada. Si el ajuste dinámico está activo, pasa a 6 s con el móvil quieto y una señal mejor que -68 dBm. [Documentación de Android](https://source.android.com/docs/core/connect/wifi-network-selection). El fabricante puede cambiarlo, por eso el diagnóstico lo mide.

Los escaneos no son una alternativa: están limitados a 4 cada 2 minutos en primer plano. [Android](https://developer.android.com/develop/connectivity/wifi/wifi-scan).

## Primera zona de Fresnel

Un cuerpo altera más la señal cuando está cerca de la línea entre emisor y receptor. El radio en el punto medio es √(λ·d)/2: con 4,6 m de distancia, unos 26 cm a 5 GHz y 38 cm a 2,4 GHz. El monitor 3D dibuja esa zona a escala. Es teoría, no una medición de tu habitación.

## Preguntas abiertas

1. ¿Qué ritmo real entrega este Redmi, y cambia con la app Android?
2. ¿Qué banda separa mejor el movimiento en esta habitación?
3. ¿Dejan las puertas huellas distintas y repetibles?
4. ¿Se mantiene el modelo de un día para otro?
