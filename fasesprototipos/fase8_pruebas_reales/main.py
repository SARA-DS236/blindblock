"""Punto de entrada de Blindblock. Ejecutar con: python main.py"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))

from blindblock.engine.app import App  # noqa: E402
from blindblock.game.screens import ConfirmQuit, MainMenu  # noqa: E402


def main():
    if "--selftest" in sys.argv:
        from blindblock.engine.selftest import main as selftest
        sys.exit(selftest())
    # --dev: modo de desarrollo (sin anticheat, para usar depuradores, y con pausa al perder el foco
    # de la ventana). Se quitará en la última fase.
    App(dev="--dev" in sys.argv).run(MainMenu(), quit_screen=ConfirmQuit)


if __name__ == "__main__":
    main()
