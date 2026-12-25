# Hardware

Cada dato indica si está confirmado con una fuente o pendiente de comprobar en tus dispositivos.

## Xiaomi Redmi Note 11S (receptor)

| Dato | Valor | Estado |
|---|---|---|
| Procesador | MediaTek Helio G96 (MT6781) | Confirmado: [Xiaomi](https://www.mi.com/my/product/redmi-note-11s/specs/), [firmware](https://firmwarefile.com/?p=116399) |
| WiFi | 802.11 a/b/g/n/ac, doble banda. **No es WiFi 6** | Confirmado: [Xiaomi](https://www.mi.com/my/product/redmi-note-11s/specs/), [GSMArena](https://m.gsmarena.com/xiaomi_redmi_note_11s-11335.php) |
| Chip de radio concreto | Integrado de MediaTek | Sin confirmar el modelo |
| Android | Salió con Android 11 y MIUI 13 | Tu versión actual la dirá el diagnóstico |
| CSI | No disponible para aplicaciones | Ver más abajo |
| Ritmo de RSSI | 3 s por defecto en Android, hasta 6 s con el móvil quieto y buena señal | Documentado por [Android](https://source.android.com/docs/core/connect/wifi-network-selection). El real lo mide el diagnóstico |

Consecuencia: aunque el router sea WiFi 6, el enlace entre ambos funciona como WiFi 5 (5 GHz) o WiFi 4 (2,4 GHz).

## Mercusys MR70X (transmisor)

La revisión cambia por completo el interior. **Mira la etiqueta de la base del router: pone «Ver:».**

| Revisión | Interior | Fuente |
|---|---|---|
| V1 | MediaTek MT7621AT + MT7915D, 128 MB de RAM, 16 MB de flash. Compatible con OpenWrt | [Commit de OpenWrt](https://lists.infradead.org/pipermail/lede-commits/2023-March/017673.html) |
| V2 | Qualcomm IPQ5018 | [Foro de OpenWrt](https://forum.openwrt.org/t/mr70x-v2-0-development-help-opinions/252628), en desarrollo, no oficial |
| Otras | Sin información fiable | Pendiente |

Con el firmware oficial no hemos encontrado ninguna vía documentada para obtener CSI ni la intensidad por antena. Por eso:

- Las cuatro antenas mejoran la conexión, pero **no** son cuatro medidas separadas que podamos leer.
- El beamforming orienta la señal hacia dispositivos conectados. No da coordenadas de personas.

### Ajustes recomendados en el router

- Desactiva la unión automática de bandas (suele llamarse Smart Connect) y da un nombre distinto a cada una. Así el Xiaomi no cambia de banda solo.
- Fija el canal en lugar de dejarlo en automático. Un cambio de canal altera la señal como si alguien se moviera.

## iPhone (visor)

- Safari **no** puede leer la intensidad WiFi. Apple no ofrece una vía general para las apps: [foro de Apple](https://developer.apple.com/forums/thread/835163).
- La app **Atajos** sí la muestra desde iOS 17: [intuitibits](https://www.intuitibits.com/4mt0). WaveVision puede recibir esos datos (Configuración → «iPhone como receptor»), pero el iPhone tiene que quedarse quieto y con la pantalla encendida. Sin validar.
- Los modelos Pro llevan LiDAR ([lista de Apple](https://support.apple.com/en-kg/guide/iphone/aside/iphc07537a89/26/ios/27)). Safari no puede usarlo, pero WaveVision importa el plano que exporte otra app. No interviene en la detección.
- En una web local sin HTTPS, Safari no permite mantener la pantalla encendida.

## ¿Por qué no hay CSI?

| Vía | Por qué no sirve aquí |
|---|---|
| API de Android | No existe ninguna API pública de CSI |
| [Nexmon CSI](https://www.seemoo.tu-darmstadt.de/nexmon/) | Solo chips Broadcom/Cypress concretos y modificando su firmware. El Redmi lleva MediaTek |
| Herramienta Intel 5300 | Requiere un PC con esa tarjeta |
| [CSI para mt76 en OpenWrt](https://forum.openwrt.org/t/csi-extraction-for-mediatek-based-wi-fi-chipsets/244703) | Requiere cambiar el firmware del router. Compatibilidad con el MT7915 del V1 sin confirmar |
| ESP-CSI | Requiere una placa ESP32 |
| IEEE 802.11bf | [Publicado en 2025](https://webstore.ansi.org/standards/ieee/ieee80211bf2025), pero no encontramos soporte anunciado para estos dispositivos |
