"""Huecos usados recientemente por dificultad, para no repetir tableros en partidas seguidas."""
import json
import os


def load_history(path):
    if path and os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                raw = json.load(f)
            return {d: [tuple(h) for h in holes] for d, holes in raw.items()}
        except (OSError, ValueError, TypeError):
            pass
    return {}


def save_history(path, history):
    if not path:
        return
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump({d: [list(h) for h in holes] for d, holes in history.items()}, f)
    except OSError:
        pass
