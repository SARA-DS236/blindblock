"""Partidas guardadas: 5 ranuras con firma. Una posición solo se puede cargar una vez.

Reglas contra el "recargar gratis":
- Cada guardado lleva un identificador único. Al cargarlo se borra la ranura y el identificador queda
  en un registro firmado: restaurar una copia del archivo no sirve.
- Cada posición se identifica por (partida, jugadas hechas). Una posición que ya se cargó no puede
  volver a guardarse hasta que se haga una jugada nueva; si no, se podría cargar, guardar de
  inmediato y repetir sin límite.
- Guardar una posición que ya está en otra ranura reemplaza esa copia: nunca hay dos copias de la
  misma posición, así que no se puede "comprar" varios reintentos guardándola en varias ranuras.
Límite honesto: quien restaure a la vez todos los archivos de userdata a un momento anterior engaña a
un juego local. La defensa real en línea es que el servidor lleva la cuenta."""
import datetime
import os
import uuid

from ..core.game import Game
from .signing import IntegrityError, read_signed, write_signed

SLOTS = 5
KEEP = 2000


class SaveError(Exception):
    """No se pudo cargar o guardar. 'reason': empty, corrupt, used o state_used."""

    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


def fingerprint(game):
    """Identifica una posición: la partida y cuántas jugadas lleva."""
    return f"{game.run_id}:{game.moves_done}"


class SaveManager:
    def __init__(self, folder):
        self.folder = folder

    def _slot_path(self, n):
        if not 1 <= n <= SLOTS:
            raise ValueError("ranura fuera de rango")
        return os.path.join(self.folder, f"slot{n}.json")

    def _consumed_path(self):
        return os.path.join(self.folder, "consumed.json")

    # ---------- registro de lo que ya se cargó ----------
    def _registry(self):
        """(ids de guardados cargados, posiciones cargadas)."""
        path = self._consumed_path()
        if not os.path.exists(path):
            return set(), set()
        try:
            data = read_signed(path)
        except (IntegrityError, OSError):
            return set(), set()
        if isinstance(data, list):                       # formato anterior: solo identificadores
            return set(data), set()
        try:
            return set(data.get("ids", [])), set(data.get("states", []))
        except AttributeError:
            return set(), set()

    def _remember(self, save_id, state):
        ids, states = self._registry()
        ids.add(save_id)
        states.add(state)
        write_signed(self._consumed_path(), {"ids": sorted(ids)[-KEEP:], "states": sorted(states)[-KEEP:]})

    def state_used(self, game):
        """¿Esta posición ya se cargó de un guardado? Entonces no se puede guardar de nuevo."""
        return fingerprint(game) in self._registry()[1]

    # ---------- guardar ----------
    def save(self, n, game, cursor):
        """Guarda en la ranura n. Devuelve la lista de ranuras cuya copia idéntica se quitó."""
        path = self._slot_path(n)
        state = fingerprint(game)
        if state in self._registry()[1]:
            raise SaveError("state_used")
        removed = []
        for m in range(1, SLOTS + 1):
            if m == n or not os.path.exists(self._slot_path(m)):
                continue
            try:
                if read_signed(self._slot_path(m)).get("state") == state:
                    os.remove(self._slot_path(m))
                    removed.append(m)
            except (IntegrityError, OSError, AttributeError):
                continue
        payload = {"id": uuid.uuid4().hex, "state": state,
                   "saved_at": datetime.datetime.now().isoformat(timespec="seconds"),
                   "game": game.to_dict(), "cursor": list(cursor)}
        write_signed(path, payload)
        return removed

    # ---------- cargar ----------
    def _read(self, n):
        path = self._slot_path(n)
        if not os.path.exists(path):
            raise SaveError("empty")
        try:
            payload = read_signed(path)
            ids, states = self._registry()
            if payload["id"] in ids:
                raise SaveError("used")
            game = Game.from_dict(payload["game"])
            cursor = tuple(payload["cursor"])
            if len(cursor) != 2 or not game.board.in_bounds(*cursor):
                raise ValueError("cursor fuera del tablero")
            state = fingerprint(game)
            if state != payload.get("state", state):
                raise ValueError("la posición no coincide con la firmada")
        except SaveError:
            raise
        except (IntegrityError, OSError, KeyError, TypeError, ValueError) as e:
            raise SaveError("corrupt") from e
        return payload["id"], state, game, cursor

    def summary(self, n):
        """Resumen de una ranura sin consumirla: dict con status ok/empty/corrupt/used."""
        try:
            _, _, game, _ = self._read(n)
        except SaveError as e:
            return {"status": e.reason}
        return {"status": "ok", "difficulty": game.difficulty, "elapsed": game.elapsed(),
                "pieces": game.pieces, "score": game.score}

    def load(self, n):
        """Carga la partida y consume la ranura y la posición: no se podrá cargar ni volver a guardar igual."""
        save_id, state, game, cursor = self._read(n)
        self._remember(save_id, state)
        try:
            os.remove(self._slot_path(n))
        except OSError:
            pass
        return game, cursor

    def delete(self, n):
        try:
            os.remove(self._slot_path(n))
        except OSError:
            pass
