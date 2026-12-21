"""Valores ajustables del juego. Se pueden cambiar tras las pruebas sin tocar las reglas."""
from dataclasses import dataclass, field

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
    "beginner": 1,
    "intermediate": 4,
    "advanced": 4,
    "expert": 5,
    "master": 6,
}


# Cuánto encarece cada desplazamiento ya hecho al siguiente, como % del costo base.
# En principiante el primero cuesta solo 10 (hace falta justo después de la primera jugada en los
# tableros con el hueco en un borde) y los siguientes se encarecen rápido: 10, 20, 30.
SHIFT_ESCALATION = {
    "beginner": 100,
}


@dataclass(frozen=True)
class Scoring:
    points_per_clear: int = 10
    win_bonus_per_piece: int = 5
    time_bonus_per_piece: int = 2
    seconds_per_time_point: int = 5
    # Cada desplazamiento ya hecho encarece el siguiente en este porcentaje del costo base.
    shift_escalation_percent: int = 25
    shift_escalation_by_difficulty: dict = field(default_factory=lambda: dict(SHIFT_ESCALATION))
    # Bono por vaciar una fila o columna: este % de los puntos del tablero, repartido entre las líneas.
    line_bonus_percent: int = 10
    line_bonus_min: int = 5

    def line_bonus(self, board_size, initial_pieces):
        """Puntos por dejar vacía una fila o columna (igual para ambas, una vez por línea).
        Equivale a repartir entre todas las líneas un % de los puntos de limpiar el tablero,
        con un mínimo para que en tableros pequeños no sea mezquino."""
        lines = max(1, 2 * board_size - 2)          # la fila y columna de la última pieza nunca se vacían
        share = self.line_bonus_percent / 100 * self.points_per_clear * (initial_pieces - 1) / lines
        return max(self.line_bonus_min, int(share + 0.5))

    def escalation(self, difficulty):
        return self.shift_escalation_by_difficulty.get(difficulty, self.shift_escalation_percent)

    def shift_cost(self, difficulty):
        return self.points_per_clear * SHIFT_PIECES.get(difficulty, 3)


SCORING = Scoring()
