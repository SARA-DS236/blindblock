# Fase 9: versión 1.0

Qué cambió sobre la fase 8:
- Reconexión en línea. Si la conexión se cae en plena carrera, el servidor espera 60 segundos en lugar de dar la partida por perdida: el rival sigue jugando y se entera, el reloj no se detiene, y el juego intenta volver solo cada 2 segundos durante 55. Cada jugador recibe al entrar un secreto aleatorio (128 bits) que solo sirve para recuperar su asiento. Si vuelve, recupera su tablero y su puntaje exactos; si el rival terminó mientras tanto, recibe el resultado. Escape deja de intentarlo y sale. Código: net/match.py (disconnect, resume, tick), net/server.py (_resume, _drop), net/client.py (token), game/online.py (OnlineGameScreen, reintentos y avisos).
- Se quitó el modo de desarrollo (--dev): ya no hay pausa al perder el foco de la ventana y el anticheat siempre está activo. Las pruebas automáticas lo apagan por código (App(anticheat=False)), no desde la línea de comandos.
- La rendición en línea (Escape) pregunta sí o no, con No preseleccionado.
- Versión 1.0.0.
- Empaquetado final con tools/build_cxfreeze.py: dist_cx/Blindblock y dist_cx/Blindblock-1.0.zip, con LEEME_PRIMERO.txt dentro.
- Documentación del protocolo, la guía en línea, el diseño y las teclas puesta al día.
- 371 pruebas: reglas de la reconexión con reloj falso, conexiones TCP reales, pantallas con clientes falsos y una prueba de punta a punta con la aplicación real cortando su propia conexión.

Cómo jugar (desde esta carpeta):

    ..\..\.venv\Scripts\python.exe main.py

Cómo probar:

    ..\..\.venv\Scripts\python.exe -m unittest discover -s tests

Conceptos para estudiar: tolerancia a fallos en juegos en red, secretos de sesión (tokens aleatorios con secrets y comparación segura con hmac.compare_digest), estados de ausencia con plazo, reemplazo de una conexión a medias, pruebas con relojes falsos y con redes reales, y por qué un modo de depuración no debe llegar al producto final.
