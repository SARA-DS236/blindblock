"""Prototipo de consola para validar las reglas. Cada mensaje se imprime en su propia línea,
así NVDA lo lee. Uso: python tools/console_game.py [dificultad] [semilla]
Dificultades: beginner, intermediate, advanced, expert, master."""
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "src"))

from blindblock.core.config import DIFFICULTIES  # noqa: E402
from blindblock.core.game import Game, Result, Status  # noqa: E402

MOVES = {"left": (-1, 0), "right": (1, 0), "up": (0, 1), "down": (0, -1)}
HELP = ("Flechas: moverse. Espacio: seleccionar o soltar. Enter y flecha: desplazar una casilla. "
        "O: coordenadas. C: columna. R: fila. T: tiempo. S: puntos. B: porcentaje. "
        "X: decir qué pieza está seleccionada. G: ir a la pieza seleccionada. "
        "V: anunciar coordenadas al moverse. P: pausa. H: ayuda. "
        "Escape: quitar la selección, o salir si no hay ninguna.")


def read_key():
    import msvcrt
    ch = msvcrt.getwch()
    if ch in ("\x00", "\xe0"):
        return {"H": "up", "P": "down", "K": "left", "M": "right"}.get(msvcrt.getwch(), "?")
    return {" ": "space", "\r": "enter", "\x1b": "escape"}.get(ch, ch.lower())


def say(text):
    print(text, flush=True)


def play(difficulty, seed=None, keys=read_key):
    g = Game(difficulty, seed=seed)
    size = g.board.size
    x, y = 1, 1
    announce = False
    say(f"Partida {difficulty}, tablero {size} por {size}, semilla {g.seed}. {g.pieces} piezas. H para ayuda.")
    while True:
        key = keys()
        if key in MOVES:
            dx, dy = MOVES[key]
            nx, ny = x + dx, y + dy
            if not g.board.in_bounds(nx, ny):
                say("borde")
            else:
                x, y = nx, ny
                say(("pieza" if g.board.has_piece(x, y) else "vacío")
                    + (f", {x}, {y}" if announce else ""))
        elif key == "space":
            r = g.press_space(x, y)
            if r.kind == Result.SELECTED:
                say("pieza seleccionada")
            elif r.kind == Result.CLEARED:
                say(f"pieza eliminada, {g.score} puntos")
            elif r.kind == Result.DESELECTED:
                say("selección quitada")
            elif r.kind == Result.RESELECTED:
                say("selección cambiada a esta pieza")
            elif r.kind == Result.PAUSED:
                say("en pausa")
            elif r.kind == Result.INVALID:
                say("movimiento inválido")
                if r.return_to:
                    x, y = r.return_to
                    say(f"vuelves a {x}, {y}")
        elif key == "enter":
            if not g.board.has_piece(x, y):
                say("movimiento inválido")
                continue
            say("mover pieza hacia:")
            d = keys()
            if d not in MOVES:
                say("cancelado")
                continue
            r = g.shift(x, y, d)
            if r.kind == Result.SHIFTED:
                x, y = x + MOVES[d][0], y + MOVES[d][1]
                say(f"pieza movida, {g.score} puntos")
            elif r.kind == Result.NO_POINTS:
                say(f"puntos insuficientes, cuesta {g.shift_cost}")
            else:
                say("movimiento inválido")
        elif key == "o":
            say(f"{x}, {y}")
        elif key == "c":
            say("piezas en la columna: " + (", ".join(map(str, g.board.scan_column(x))) or "ninguna"))
        elif key == "r":
            say("piezas en la fila: " + (", ".join(map(str, g.board.scan_row(y))) or "ninguna"))
        elif key == "t":
            say(f"{int(g.elapsed())} segundos")
        elif key == "s":
            say(f"{g.score} puntos")
        elif key == "b":
            say(f"{g.percent_cleared()} por ciento despejado, quedan {g.pieces} piezas")
        elif key == "v":
            announce = not announce
            say("coordenadas al moverse " + ("activadas" if announce else "desactivadas"))
        elif key == "p":
            if g.paused:
                g.resume()
                say("reanudado")
            else:
                g.pause()
                say("pausa")
        elif key == "h":
            say(HELP)
        elif key == "x":
            say(f"seleccionada: {g.selected[0]}, {g.selected[1]}" if g.selected else "nada seleccionado")
        elif key == "g":
            if g.selected:
                x, y = g.selected
                say(f"vuelves a la pieza seleccionada, {x}, {y}")
            else:
                say("nada seleccionado")
        elif key == "escape" and g.selected:
            g.deselect()
            say("selección quitada")
        elif key == "escape":
            say("Saliendo de la partida.")
            return g
        if g.status == Status.WON:
            say(f"Ganaste. Puntuación final {g.final_score}, tiempo {int(g.final_time)} segundos.")
            return g
        if g.status == Status.STUCK:
            say(f"Sin jugadas posibles. Puntuación {g.final_score}, quedaban {g.pieces} piezas.")
            return g


if __name__ == "__main__":
    diff = sys.argv[1] if len(sys.argv) > 1 else "beginner"
    if diff not in DIFFICULTIES:
        sys.exit("Dificultad desconocida. Usa: " + ", ".join(DIFFICULTIES))
    play(diff, int(sys.argv[2]) if len(sys.argv) > 2 else None)

