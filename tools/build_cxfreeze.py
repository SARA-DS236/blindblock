"""Empaquetado de Blindblock con cx_Freeze (un beta tester lo recomendó por los antivirus).
Uso: python tools/build_cxfreeze.py
Resultado: dist_cx/Blindblock/ (carpeta portable) y dist_cx/Blindblock.zip
Copia junto al .exe assets, locales, libs, README, LEEME y los registros de cambios (sin docs). Conserva userdata al reconstruir
y no la mete en el zip. Es el único empaquetado del proyecto."""
import os
import shutil
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT = os.path.join(ROOT, "dist_cx")
APP = os.path.join(OUT, "Blindblock")
# docs/ no se entrega: es información para quien programa y puede confundir a quien solo juega.
NEXT_TO_EXE = ["assets", "locales", "libs", "README.md", "LEEME.md", "CHANGELOG.txt", "CAMBIOS.txt"]

INSTRUCCIONES = """Blindblock 1.3, cómo empezar

1. Descomprime TODA la carpeta (no ejecutes el programa desde dentro del zip).
2. Abre Blindblock.exe. Si usas NVDA, ábrelo antes.
3. Si algo no funciona, ejecuta  Blindblock.exe --selftest  (por ejemplo desde una terminal dentro de esta
   carpeta). Crea un archivo selftest.txt con un informe de lo que funciona y lo que no en este equipo.
4. Para jugar en línea: una persona elige Jugar en línea, Crear una sala; la otra, Unirse a una sala, y
   escribe la dirección que dice el juego. La primera vez, el juego explica y pide un permiso de Windows.
   Si juegan desde casas distintas, usen Radmin VPN (los dos en la misma red; direcciones que empiezan con 26.)
   y quien crea la sala debe elegir "Permitir en todas las redes". Si tienes un antivirus o cortafuegos de otra
   marca (por ejemplo Norton), puede bloquear la conexión: añade Blindblock a sus excepciones o desactívalo un
   momento mientras juegan.
5. Windows puede avisar "Windows protegió su PC" porque el programa no está firmado: Más información, Ejecutar
   de todas formas. Si el zip viene de internet, conviene desbloquearlo antes de descomprimir (clic derecho,
   Propiedades, Desbloquear). Algunos antivirus desconfían de los programas empaquetados sin firmar.
6. Tus opciones, partidas y récords se guardan en la carpeta userdata, junto al programa.
7. Si el juego se cierra por un error, mira userdata/crash.log.
"""

SETUP = """
import sys
from cx_Freeze import Executable, setup

setup(
    name="Blindblock",
    version="1.3.0",
    description="Blindblock, a Blankblock-based audiogame",
    options={"build_exe": {
        "build_exe": r"%(app)s",
        "packages": ["blindblock", "accessible_output2", "soundfile", "numpy", "pygame", "psutil"],
        "excludes": ["tkinter", "unittest", "test", "pydoc_data", "distutils", "setuptools", "pip",
                     "pygame.docs", "pygame.examples", "pygame.tests"],   # material de la librería que el juego no usa
        "include_msvcr": True,
        "silent": True,
    }},
    executables=[Executable(r"%(main)s", base="gui", target_name="Blindblock.exe"),
                 # El que reemplaza los archivos del juego al actualizar (ver blindblock/engine/updater_apply.py).
                 Executable(r"%(helper)s", base="gui", target_name="Actualizador.exe")],
)
"""


def main():
    os.makedirs(OUT, exist_ok=True)
    stash = os.path.join(OUT, "_userdata_guardado")
    shutil.rmtree(stash, ignore_errors=True)
    if os.path.isdir(os.path.join(APP, "userdata")):
        shutil.move(os.path.join(APP, "userdata"), stash)      # no se pierde nada al reconstruir
    shutil.rmtree(APP, ignore_errors=True)
    setup_path = os.path.join(OUT, "_setup_cx.py")
    with open(setup_path, "w", encoding="utf-8") as f:
        f.write(SETUP % {"app": APP, "main": os.path.join(ROOT, "main.py"),
                         "helper": os.path.join(ROOT, "actualizador.py")})
    env = dict(os.environ, PYTHONPATH=os.path.join(ROOT, "src"))
    subprocess.run([sys.executable, setup_path, "build_exe"], check=True, cwd=ROOT, env=env)
    os.remove(setup_path)
    for name in NEXT_TO_EXE:
        src, dst = os.path.join(ROOT, name), os.path.join(APP, name)
        if os.path.isdir(src):
            shutil.rmtree(dst, ignore_errors=True)
            shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__"))
        else:
            shutil.copy2(src, dst)
    with open(os.path.join(APP, "LEEME_PRIMERO.txt"), "w", encoding="utf-8") as f:
        f.write(INSTRUCCIONES)
    zip_path = shutil.make_archive(os.path.join(OUT, "Blindblock"), "zip", OUT, "Blindblock")
    if os.path.isdir(stash):                                    # se devuelve DESPUÉS de crear el zip
        shutil.move(stash, os.path.join(APP, "userdata"))
    print("Carpeta:", APP)
    print("Zip:", zip_path, f"({os.path.getsize(zip_path) / 1024 / 1024:.0f} MB)")


if __name__ == "__main__":
    main()
