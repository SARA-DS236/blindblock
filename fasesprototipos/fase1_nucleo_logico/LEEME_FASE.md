# Fase 1: núcleo lógico

Qué hay:
- src/blindblock/core/board.py: tablero, coordenadas (1,1 abajo a la izquierda), generación por semilla evitando huecos recientes.
- src/blindblock/core/game.py: reglas de salto y desplazamiento, selección que se puede quitar o cambiar, puntuación, reloj con pausa, victoria y bloqueo.
- src/blindblock/core/config.py: valores ajustables. Desplazar cuesta 3, 4, 4, 5 y 6 piezas eliminadas según la dificultad, y cada desplazamiento ya hecho encarece el siguiente un 25 % del costo base.
- tests/test_core.py: 42 pruebas automáticas.
- tools/balance_sim.py: un bot juega miles de partidas para comparar configuraciones de puntos.
- tools/console_game.py: prototipo de consola jugable.

Cómo probar (desde esta carpeta):

    ..\..\.venv\Scripts\python.exe -m unittest discover -s tests
    ..\..\.venv\Scripts\python.exe tools\console_game.py beginner

Teclas del prototipo: flechas para moverse, Espacio para seleccionar o soltar, Enter y una flecha para desplazar, X dice qué pieza está seleccionada, G vuelve a ella, Escape quita la selección (o sale si no hay ninguna), H lee la ayuda completa.

    ..\..\.venv\Scripts\python.exe tools\balance_sim.py 0 25 60

(Los números son porcentajes de escalada del costo de desplazar.)
