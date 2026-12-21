"""Tablero. Coordenadas (x, y) de 1 a size. (1, 1) es la esquina inferior izquierda.
x crece hacia la derecha e y crece hacia arriba."""
import random

DIRECTIONS = {"left": (-1, 0), "right": (1, 0), "up": (0, 1), "down": (0, -1)}


class Board:
    def __init__(self, size, occupied=None):
        self.size = size
        # grid[x-1][y-1] es True si hay pieza.
        self.grid = [[True] * size for _ in range(size)]
        if occupied is not None:
            self.grid = [[occupied[x][y] for y in range(size)] for x in range(size)]

    @classmethod
    def generate(cls, size, seed=None, avoid=()):
        """Tablero lleno de piezas con un único hueco al azar. Devuelve (tablero, semilla).

        El hueco es la única variable aleatoria, así que hay size*size tableros posibles.
        'avoid' es un conjunto de huecos recientes (x, y) que se evitan para no repetir
        la distribución en partidas seguidas. Solo se ignora si ya no queda otra opción.
        También se descartan los huecos que no permiten ningún salto (p. ej. el centro de 3x3)."""
        if seed is None:
            seed = random.SystemRandom().getrandbits(32)
        rng = random.Random(seed)
        avoid = {tuple(a) for a in avoid}
        valid = []
        for x in range(1, size + 1):
            for y in range(1, size + 1):
                # En un tablero lleno, hay salto hacia el hueco si alguna casilla a 2 pasos existe.
                if any(1 <= x + 2 * dx <= size and 1 <= y + 2 * dy <= size
                       for dx, dy in DIRECTIONS.values()):
                    valid.append((x, y))
        candidates = [h for h in valid if h not in avoid] or valid
        hx, hy = rng.choice(candidates)
        board = cls(size)
        board.grid[hx - 1][hy - 1] = False
        return board, seed

    def hole(self):
        """Posición del hueco en un tablero recién generado."""
        for x in range(1, self.size + 1):
            for y in range(1, self.size + 1):
                if not self.grid[x - 1][y - 1]:
                    return (x, y)
    def in_bounds(self, x, y):
        return 1 <= x <= self.size and 1 <= y <= self.size

    def has_piece(self, x, y):
        return self.in_bounds(x, y) and self.grid[x - 1][y - 1]

    def is_empty(self, x, y):
        return self.in_bounds(x, y) and not self.grid[x - 1][y - 1]

    def set_piece(self, x, y, value):
        self.grid[x - 1][y - 1] = value

    def count_pieces(self):
        return sum(1 for col in self.grid for cell in col if cell)

    def scan_row(self, y):
        """Lista de x (1..size) que tienen pieza en la fila y."""
        return [x for x in range(1, self.size + 1) if self.has_piece(x, y)]

    def scan_column(self, x):
        """Lista de y (1..size) que tienen pieza en la columna x."""
        return [y for y in range(1, self.size + 1) if self.has_piece(x, y)]

    def jumps_from(self, x, y):
        """Destinos de salto válidos desde una pieza: hueco a 2 casillas con pieza en medio."""
        if not self.has_piece(x, y):
            return []
        result = []
        for dx, dy in DIRECTIONS.values():
            if self.has_piece(x + dx, y + dy) and self.is_empty(x + 2 * dx, y + 2 * dy):
                result.append((x + 2 * dx, y + 2 * dy))
        return result

    def has_any_jump(self):
        return any(self.jumps_from(x, y)
                   for x in range(1, self.size + 1) for y in range(1, self.size + 1))

    def has_any_shift(self):
        for x in range(1, self.size + 1):
            for y in range(1, self.size + 1):
                if self.has_piece(x, y):
                    for dx, dy in DIRECTIONS.values():
                        if self.is_empty(x + dx, y + dy):
                            return True
        return False

    def to_rows(self):
        """Una cadena por fila (de y=1 a y=size): '#' pieza, '.' hueco."""
        return ["".join("#" if self.grid[x][y] else "." for x in range(self.size)) for y in range(self.size)]

    @classmethod
    def from_rows(cls, rows):
        size = len(rows)
        if size < 1 or any(len(r) != size or set(r) - {"#", "."} for r in rows):
            raise ValueError("tablero guardado no válido")
        board = cls(size)
        for y, row in enumerate(rows):
            for x, ch in enumerate(row):
                board.grid[x][y] = ch == "#"
        return board

    def copy(self):
        return Board(self.size, [col[:] for col in self.grid])



