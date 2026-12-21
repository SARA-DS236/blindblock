"""Valores ajustables del juego. Se pueden cambiar tras las pruebas sin tocar las reglas."""
from dataclasses import dataclass

DIFFICULTIES = {
    "beginner": 3,
    "intermediate": 9,
    "advanced": 12,
    "expert": 20,
    "master": 32,
}
DIFFICULTY_ORDER = ["beginner", "intermediate", "advanced", "expert", "master"]

# Cuántas piezas eliminadas "vale" un desplazamiento en cada dificultad.
SHIFT_PIECES = {
    "beginner": 3,
    "intermediate": 4,
    "advanced": 4,
    "expert": 5,
    "master": 6,
}


@dataclass(frozen=True)
class Scoring:
    points_per_clear: int = 10
    win_bonus_per_piece: int = 5
    time_bonus_per_piece: int = 2
    seconds_per_time_point: int = 5
    # Cada desplazamiento ya hecho encarece el siguiente en este porcentaje del costo base.
    shift_escalation_percent: int = 25

    def shift_cost(self, difficulty):
        return self.points_per_clear * SHIFT_PIECES.get(difficulty, 3)


SCORING = Scoring()
