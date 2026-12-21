"""Protocolo de red: mensajes JSON, uno por línea, sobre TCP. Solo biblioteca estándar.

Cada mensaje es un objeto con la clave "t" (tipo). Este módulo codifica, decodifica y valida: un
servidor nunca debe fiarse de lo que llega de la red, así que todo se comprueba aquí antes de usarse."""
import json

PROTOCOL_VERSION = 1
DEFAULT_PORT = 7777
MAX_LINE = 32 * 1024           # tamaño máximo de un mensaje (un tablero de 32x32 ocupa poco más de 1 KB)
MAX_NAME = 16
DIRECTIONS = ("left", "right", "up", "down")
DIFFICULTIES = ("beginner", "intermediate", "advanced", "expert", "master")
ROOM_CODE_MAX = 8

# Mensajes del cliente al servidor: tipo -> {campo: tipo (o tupla de tipos) o función validadora}
CLIENT = {
    "hello": {"v": int, "name": str},
    "create": {"difficulty": str},
    "join": {"room": str},
    "setdiff": {"difficulty": str},
    "ready": {"ready": bool},
    "move": {"kind": str, "x": int, "y": int},       # jump: tx, ty; shift: dir (ver validate_move)
    "sync": {},
    "surrender": {},
    "leave": {},
    "rematch": {},
    "resume": {"token": str},                        # volver a una partida en marcha tras perder la conexión
    "ping": {"n": int},
}

# Mensajes del servidor al cliente.
SERVER = {
    "welcome": {"v": int, "id": str},
    "error": {"code": str, "msg": str},
    "room": {"room": str, "difficulty": str, "players": list, "you": str},
    "countdown": {"n": int},
    "go": {"rows": list, "difficulty": str, "seed": int},
    "move_result": {"ok": bool, "score": int, "pieces": int},
    "rival": {"pieces": int, "percent_remaining": int},
    "state": {"rows": list, "score": int, "shifts_done": int, "moves_done": int},
    "finish": {"winner": str, "reason": str},
    "session": {"token": str},                       # secreto de este jugador para poder reconectarse (solo a él)
    "resumed": {"id": str},                          # la reconexión funcionó; "id" es el jugador de siempre
    "rival_status": {"away": bool, "seconds": int},  # el rival perdió la conexión (away) o ya volvió
    "pong": {"n": int},
}

FINISH_REASONS = ("cleared", "dead", "surrender", "disconnect")


class ProtocolError(ValueError):
    """Mensaje mal formado o no permitido."""


def encode(message):
    line = json.dumps(message, ensure_ascii=False, separators=(",", ":")) + "\n"
    data = line.encode("utf-8")
    if len(data) > MAX_LINE:
        raise ProtocolError("mensaje demasiado grande")
    return data


def _check_fields(message, spec):
    for field, kind in spec.items():
        if field not in message:
            raise ProtocolError(f"falta el campo {field}")
        value = message[field]
        # bool es subclase de int en Python: un entero no puede ser True y un booleano no es un número.
        if kind is int and (isinstance(value, bool) or not isinstance(value, int)):
            raise ProtocolError(f"el campo {field} debe ser un entero")
        if kind is not int and not isinstance(value, kind):
            raise ProtocolError(f"el campo {field} tiene un tipo incorrecto")


def _decode(data, table):
    if len(data) > MAX_LINE:
        raise ProtocolError("mensaje demasiado grande")
    try:
        message = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as e:
        raise ProtocolError("no es JSON válido") from e
    if not isinstance(message, dict) or not isinstance(message.get("t"), str):
        raise ProtocolError("falta el tipo del mensaje")
    spec = table.get(message["t"])
    if spec is None:
        raise ProtocolError(f"tipo desconocido: {message['t'][:20]}")
    _check_fields(message, spec)
    return message


def decode_client(data):
    """Valida un mensaje recibido de un cliente. Lanza ProtocolError si no es aceptable."""
    message = _decode(data, CLIENT)
    kind = message["t"]
    if kind == "hello":
        if message["v"] != PROTOCOL_VERSION:
            raise ProtocolError("versión de protocolo no compatible")
        message["name"] = clean_name(message["name"])
    elif kind == "create" or kind == "setdiff":
        if message["difficulty"] not in DIFFICULTIES:
            raise ProtocolError("dificultad desconocida")
    elif kind == "join":
        message["room"] = clean_room(message["room"])
    elif kind == "resume":
        if not 8 <= len(message["token"]) <= 64 or not message["token"].isalnum():
            raise ProtocolError("clave de reconexión no válida")
    elif kind == "move":
        validate_move(message)
    return message


def decode_server(data):
    """Valida un mensaje recibido del servidor (el cliente tampoco debe fiarse a ciegas)."""
    message = _decode(data, SERVER)
    if message["t"] == "finish" and message["reason"] not in FINISH_REASONS:
        raise ProtocolError("motivo de fin desconocido")
    if message["t"] == "go":
        if message["difficulty"] not in DIFFICULTIES:
            raise ProtocolError("dificultad desconocida")
        rows = message["rows"]
        if not rows or any(not isinstance(r, str) or len(r) != len(rows) or set(r) - {"#", "."} for r in rows):
            raise ProtocolError("tablero no válido")
    return message


def validate_move(message):
    kind = message["kind"]
    if kind == "jump":
        for f in ("tx", "ty"):
            if f not in message or isinstance(message[f], bool) or not isinstance(message[f], int):
                raise ProtocolError("un salto necesita tx y ty enteros")
    elif kind == "shift":
        if message.get("dir") not in DIRECTIONS:
            raise ProtocolError("un desplazamiento necesita una dirección válida")
    else:
        raise ProtocolError("tipo de jugada desconocido")
    for f in ("x", "y", "tx", "ty"):
        if f in message and not 1 <= message[f] <= 32:
            raise ProtocolError("coordenada fuera de rango")


def clean_name(name):
    """Nombre visible: sin caracteres de control, recortado, nunca vacío."""
    name = "".join(ch for ch in name if ch.isprintable()).strip()[:MAX_NAME]
    return name or "Player"


def clean_room(room):
    room = "".join(ch for ch in room if ch.isalnum()).upper()[:ROOM_CODE_MAX]
    return room


# ---------- constructores de mensajes ----------
def hello(name):
    return {"t": "hello", "v": PROTOCOL_VERSION, "name": name}


def resume(token):
    return {"t": "resume", "token": token}


def move_jump(x, y, tx, ty):
    return {"t": "move", "kind": "jump", "x": x, "y": y, "tx": tx, "ty": ty}


def move_shift(x, y, direction):
    return {"t": "move", "kind": "shift", "x": x, "y": y, "dir": direction}
