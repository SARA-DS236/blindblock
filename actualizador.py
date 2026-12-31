"""Punto de entrada de Actualizador.exe: el programa que reemplaza los archivos del juego cuando este se cierra.
Lo lanza el propio juego (ver blindblock.engine.updater.launch_helper); no se usa a mano."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))

import argparse  # noqa: E402,F401  (se importa aquí para que esté cargado antes del reemplazo)
import json  # noqa: E402,F401
import subprocess  # noqa: E402,F401
import time  # noqa: E402,F401
import traceback  # noqa: E402,F401

import psutil  # noqa: E402,F401

from blindblock.engine.updater_apply import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
