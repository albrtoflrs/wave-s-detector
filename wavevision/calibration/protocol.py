"""Protocolo de entrenamiento A–H. Cada ejercicio declara qué etiquetas aporta a cada tarea."""

from __future__ import annotations

TASKS = {
    "movimiento": ("Movimiento frente a reposo", "Base de todo lo demás. El reposo incluye interferencias."),
    "estacionaria": ("Habitación vacía frente a persona quieta", "Investigación: con un solo RSSI suele ser muy difícil."),
    "zona": ("Zona de la actividad", "Requiere que cada zona deje una huella distinta."),
    "direccion": ("Entrada frente a salida", "Investigación: requiere un refresco de señal rápido."),
    "velocidad": ("Lento, normal o rápido", "Investigación."),
    "actividad": ("Tipo de actividad", "Investigación."),
    "personas": ("Número de personas en movimiento", "Investigación: un solo enlace no las separa físicamente."),
}


def _ex(eid, module, title, how, seconds, labels, countdown=5, consent=False, pilot=False):
    return {"id": eid, "module": module, "title": title, "how": how, "seconds": seconds,
            "labels": labels, "countdown": countdown, "consent": consent, "pilot": pilot}


MODULES = {
    "A": "Habitación vacía", "B": "Puerta 1", "C": "Puerta 2", "D": "Puerta 3",
    "E": "Desplazamiento", "F": "Actividades", "G": "Varias personas", "H": "Interferencias",
}

_EMPTY = {"movimiento": "reposo", "estacionaria": "vacia"}
_STILL = {"movimiento": "reposo", "estacionaria": "persona_quieta"}


def _build():
    out = [
        _ex("A1", "A", "Habitación vacía (inicial)", "Sal de la habitación, cierra las puertas y no vuelvas hasta que termine. No toques el Xiaomi.", 120, _EMPTY, 30, pilot=True),
        _ex("A2", "A", "Vacía, 5 minutos", "Igual que la inicial, durante 5 minutos.", 300, _EMPTY, 30),
        _ex("A3", "A", "Vacía, 15 minutos", "Aprovecha un rato en el que nadie vaya a entrar.", 900, _EMPTY, 30),
        _ex("A4", "A", "Vacía, 30 minutos", "Sirve para medir falsos positivos por hora.", 1800, _EMPTY, 30),
        _ex("A5", "A", "Vacía con puertas abiertas", "Abre las tres puertas y sal.", 120, _EMPTY, 30),
    ]
    for number, module in ((1, "B"), (2, "C"), (3, "D")):
        zone = f"puerta_{number}"
        for n, (speed, word) in enumerate((("lenta", "despacio"), ("normal", "a tu paso normal"), ("rapida", "deprisa"))):
            for m, (way, verb) in enumerate((("entrada", "Entra"), ("salida", "Sal"))):
                out.append(_ex(
                    f"{module}{n * 2 + m + 1}", module, f"{way.capitalize()} {speed}",
                    f"Espera quieto {'fuera' if way == 'entrada' else 'dentro'}. Al empezar, {verb.lower()} una sola vez por la "
                    f"puerta {number} {word} y quédate quieto hasta el final.",
                    30, {"movimiento": "movimiento", "zona": zone, "direccion": way, "velocidad": speed},
                    pilot=speed == "normal"))
        out.append(_ex(f"{module}7", module, "Abrir sin cruzar", f"Abre y cierra la puerta {number} desde fuera, sin entrar.",
                       30, {"movimiento": "reposo"}))
        out.append(_ex(f"{module}8", module, "Moverse junto a la puerta", f"Camina sin parar a menos de un metro de la puerta {number}.",
                       30, {"movimiento": "movimiento", "zona": zone}, pilot=True))
    walk = {"movimiento": "movimiento"}
    out += [
        _ex("E1", "E", "De izquierda a derecha", "Camina de pared a pared, hacia la derecha, sin parar.", 30, walk),
        _ex("E2", "E", "De derecha a izquierda", "Camina de pared a pared, hacia la izquierda.", 30, walk),
        _ex("E3", "E", "Hacia el router", "Camina desde el Xiaomi hasta el router. Vuelve por un lateral y repite.", 30, walk),
        _ex("E4", "E", "Alejándote del router", "Camina desde el router hasta el Xiaomi. Vuelve por un lateral y repite.", 30, walk),
        _ex("E5", "E", "Cruzar el enlace", "Cruza una y otra vez la línea recta entre el router y el Xiaomi.", 30, {**walk, "zona": "centro"}, pilot=True),
        _ex("E6", "E", "Alrededor de los muebles", "Rodea los muebles caminando.", 30, walk),
        _ex("E7", "E", "Por las esquinas", "Recorre las cuatro esquinas.", 30, walk),
        _ex("E8", "E", "Por el centro", "Camina en círculos por el centro de la habitación.", 30, {**walk, "zona": "centro"}, pilot=True),
        _ex("F1", "F", "De pie, quieto", "Quédate de pie sin moverte, en el centro.", 40, {**_STILL, "actividad": "de_pie"}, 10, pilot=True),
        _ex("F2", "F", "Sentarse y levantarse", "Siéntate y levántate cada 5 segundos.", 30, {**walk, "actividad": "sentarse_levantarse"}),
        _ex("F3", "F", "Tumbarse", "Túmbate y levántate dos veces.", 30, {**walk, "actividad": "tumbarse"}),
        _ex("F4", "F", "Tumbado, quieto", "Túmbate y no te muevas.", 40, {**_STILL, "actividad": "tumbado"}, 15),
        _ex("F5", "F", "Caminar despacio", "Camina despacio por toda la habitación.", 30, {**walk, "actividad": "caminar_lento", "velocidad": "lenta"}),
        _ex("F6", "F", "Caminar deprisa", "Camina deprisa por toda la habitación.", 30, {**walk, "actividad": "caminar_rapido", "velocidad": "rapida"}),
        _ex("G1", "G", "Una persona caminando", "Referencia para comparar con dos y tres personas.", 30, {**walk, "personas": "una"}),
        _ex("G2", "G", "Dos personas caminando", "Las dos caminan sin parar.", 30, {**walk, "personas": "dos"}, 10, True),
        _ex("G3", "G", "Tres personas caminando", "Las tres caminan sin parar.", 30, {**walk, "personas": "tres"}, 10, True),
        _ex("G4", "G", "Dos personas entrando", "Entran por la misma puerta, una tras otra.", 30, {**walk, "personas": "dos"}, 10, True),
        _ex("G5", "G", "Entradas por puertas distintas", "Entran a la vez por puertas diferentes.", 30, {**walk, "personas": "dos"}, 10, True),
        _ex("G6", "G", "Una quieta y otra en movimiento", "Una persona se queda quieta y la otra camina.", 30, {**walk, "personas": "una_y_quieta"}, 10, True),
        _ex("H1", "H", "Ventilador encendido", "Enciende el ventilador y sal de la habitación.", 60, _EMPTY, 30),
        _ex("H2", "H", "Movimiento de cortinas", "Deja la ventana abierta para que se muevan las cortinas y sal.", 60, _EMPTY, 30),
        _ex("H3", "H", "Descarga de archivos", "Inicia una descarga grande en otro dispositivo y sal.", 60, _EMPTY, 30),
        _ex("H4", "H", "Streaming", "Reproduce un vídeo en otro dispositivo, fuera de la habitación.", 60, _EMPTY, 30),
        _ex("H5", "H", "Movimiento fuera", "Camina por fuera de la habitación, cerca de sus paredes.", 60, _EMPTY, 30, pilot=True),
    ]
    return {e["id"]: e for e in out}


EXERCISES = _build()


def as_dict() -> dict:
    return {
        "modules": MODULES,
        "exercises": list(EXERCISES.values()),
        "tasks": [{"id": k, "title": v[0], "about": v[1]} for k, v in TASKS.items()],
    }


# Ensayos de la prueba ciega: instrucciones que el sistema sortea
BLIND = {
    "movimiento": {
        "movimiento": ("Camina por la habitación", "E8"),
        "reposo": ("Sal de la habitación", "A1"),
    },
    "zona": {
        "puerta_1": ("Muévete junto a la puerta 1", "B8"),
        "puerta_2": ("Muévete junto a la puerta 2", "C8"),
        "puerta_3": ("Muévete junto a la puerta 3", "D8"),
        "centro": ("Camina por el centro", "E8"),
    },
    "direccion": {"entrada": ("Entra una vez por la puerta 1", "B3"), "salida": ("Sal una vez por la puerta 1", "B4")},
}
