# Fase 3: la partida offline

Qué se añadió sobre la fase 2:
- src/blindblock/game/play.py: pantalla de la partida. Traduce teclas a jugadas del núcleo y jugadas a sonidos. Incluye carga, pausa con música de pausa, escaneo de fila y columna, selección que se conserva, aviso de desplazar y pantalla de resultado.
- src/blindblock/engine/visual.py: dibujo del tablero con cursor, piezas, selección y coordenadas. Los tableros grandes muestran una porción que sigue al cursor.
- docs/TECLAS.md: todas las teclas del juego.
- tests/test_game_screen.py y tests/test_app_game_smoke.py: pruebas de la partida con una app falsa y con la aplicación real.

Cómo jugar (desde esta carpeta):

    ..\..\.venv\Scripts\python.exe main.py

Cómo probar:

    ..\..\.venv\Scripts\python.exe -m unittest discover -s tests

Conceptos para estudiar: máquina de estados de la pantalla (cargando, jugando, pausa, terminada), separación entre reglas y presentación, cola de eventos con temporizador (el escaneo), pruebas con dobles de prueba (app falsa) y con la aplicación completa, coordenadas con el eje Y hacia arriba.