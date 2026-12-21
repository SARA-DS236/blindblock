"""Récords locales por dificultad: las 10 mejores partidas ganadas, guardadas con firma."""
import datetime
import os

from .signing import IntegrityError, read_signed, write_signed

TOP = 10


class Records:
    def __init__(self, path=None):
        self.path = path
        self.entries = {}          # dificultad -> lista ordenada de {name, score, time, date}
        self.tampered = False      # el archivo existía pero estaba editado o dañado
        if path and os.path.exists(path):
            try:
                data = read_signed(path)
                self.entries = {d: list(rows) for d, rows in data.items()}
            except (IntegrityError, OSError, AttributeError, TypeError):
                self.tampered = True

    def top(self, difficulty):
        return list(self.entries.get(difficulty, []))

    def best(self, difficulty):
        rows = self.entries.get(difficulty)
        return rows[0] if rows else None

    def add(self, difficulty, name, score, seconds, date=None):
        """Registra una victoria. Devuelve la posición (1 a 10) o None si no entra en el top."""
        entry = {"name": name, "score": int(score), "time": round(float(seconds), 1),
                 "date": date or datetime.date.today().isoformat()}
        rows = self.entries.setdefault(difficulty, [])
        rows.append(entry)
        # Más puntos primero; a igualdad de puntos, menos tiempo; luego el más antiguo.
        rows.sort(key=lambda r: (-r["score"], r["time"], r["date"]))
        rank = rows.index(entry) + 1
        del rows[TOP:]
        self.save()
        return rank if rank <= TOP else None

    def save(self):
        if self.path:
            try:
                write_signed(self.path, self.entries)
                self.tampered = False
            except OSError:
                pass
