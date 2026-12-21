# Fase 2: audio, voz, teclado, menús y traducciones

Qué hay (además de lo de las fases 0 y 1):
- main.py: punto de entrada del juego.
- src/blindblock/engine/openal.py y audio.py: OpenAL con efectos y música por streaming (la música se decodifica por bloques para no cargar archivos enormes en memoria).
- src/blindblock/engine/sounds.py: mapa de eventos del juego a archivos de sonido.
- src/blindblock/engine/speech.py: voz con NVDA, JAWS o SAPI mediante accessible_output2.
- src/blindblock/engine/i18n.py y locales/*.json: traducciones tipo diccionario (inglés y español).
- src/blindblock/engine/menu.py: sistema de menús que no depende de pygame, por eso se prueba sin ventana.
- src/blindblock/engine/visual.py: dibujo procedural del modo visual con colores de alto contraste.
- src/blindblock/engine/app.py: ventana, bucle principal, pila de pantallas y teclas de volumen F1 a F4.
- src/blindblock/game/screens.py: menú principal, dificultad, opciones, prueba de sonidos y confirmación de salida.
- src/blindblock/data/settings.py: opciones guardadas en userdata/settings.json.
- tools/gen_sounds.py: genera los sonidos procedurales (menús, cuenta regresiva y aviso del rival).
- tests/test_engine.py: pruebas del motor, incluida una prueba que arranca la aplicación completa.

Cómo jugar (desde esta carpeta):

    ..\..\.venv\Scripts\python.exe main.py

Cómo probar:

    ..\..\.venv\Scripts\python.exe -m unittest discover -s tests

Conceptos para estudiar: separar la lógica de la interfaz (los menús se prueban con una app falsa), pila de pantallas, bucle de eventos, streaming de audio con cola de buffers, internacionalización con diccionarios, inyección de dependencias en las pruebas.
