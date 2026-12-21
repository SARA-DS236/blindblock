"""Firma de archivos locales (partidas, récords) para detectar ediciones a mano.
Es un freno, no una seguridad real: la clave viaja dentro del programa. Quien quiera falsificar
un archivo puede, así que la defensa de verdad en línea será que el servidor valida las jugadas."""
import hashlib
import hmac
import json
import os

_KEY = b"blindblock-local-integrity-v1"


class IntegrityError(ValueError):
    """El archivo no existe en el formato esperado o su firma no coincide."""


def _canonical(data):
    return json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def sign(data):
    return hmac.new(_KEY, _canonical(data), hashlib.sha256).hexdigest()


def dumps_signed(data):
    return json.dumps({"data": data, "sig": sign(data)}, ensure_ascii=False, indent=1)


def loads_signed(text):
    try:
        obj = json.loads(text)
        data, sig = obj["data"], obj["sig"]
    except (ValueError, KeyError, TypeError) as e:
        raise IntegrityError("formato no válido") from e
    if not isinstance(sig, str) or not hmac.compare_digest(sig, sign(data)):
        raise IntegrityError("firma incorrecta")
    return data


def write_signed(path, data):
    """Escribe de forma atómica: primero un archivo temporal y luego se reemplaza."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(dumps_signed(data))
    os.replace(tmp, path)


def read_signed(path):
    with open(path, encoding="utf-8") as f:
        return loads_signed(f.read())
