# Fase 4: guardar, cargar y récords

Qué se añadió sobre la fase 3:
- src/blindblock/data/signing.py: firma HMAC de archivos para detectar ediciones a mano.
- src/blindblock/data/saves.py: 5 ranuras de guardado. Cada posición (partida y jugadas hechas) se carga una sola vez y no puede volver a guardarse sin una jugada nueva; una posición no puede estar en dos ranuras a la vez.
- src/blindblock/data/records.py: top 10 local por dificultad.
- src/blindblock/data/history.py: huecos recientes guardados en disco.
- src/blindblock/core/game.py: Game.to_dict() y Game.from_dict() para serializar una partida.
- src/blindblock/engine/textinput.py: pantalla para escribir texto (nombre del jugador).
- src/blindblock/game/play.py: menú de salida (guardar o no), guardado rápido con F5, tecla H con el récord, registro de victorias.
- src/blindblock/game/screens.py: Cargar partida, Ver tablas de récords y Nombre del jugador.
- tests/test_data.py, tests/test_phase4_screens.py y más: pruebas de guardado, carga única, ediciones a mano y récords.

Cómo jugar (desde esta carpeta):

    ..\..\.venv\Scripts\python.exe main.py

Cómo probar:

    ..\..\.venv\Scripts\python.exe -m unittest discover -s tests

Conceptos para estudiar: serialización a JSON, firmas HMAC y su límite (no es seguridad real), escritura atómica de archivos (temporal y reemplazo), validación de datos de entrada, identificadores únicos (UUID) para impedir reutilizar una partida guardada, ordenar con varios criterios, pruebas que no tocan los datos reales del usuario.