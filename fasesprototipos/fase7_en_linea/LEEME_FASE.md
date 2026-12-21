# Fase 7: jugar en línea

Qué se añadió sobre la fase 6:
- src/blindblock/net/server.py: servidor de una sala (asyncio, biblioteca estándar) que corre en un hilo del propio juego. Corta a quien envía basura, líneas gigantes o no dice nada en 60 segundos.
- src/blindblock/net/client.py: cliente con su propio hilo y una cola de mensajes; nunca bloquea el bucle del juego.
- src/blindblock/net/addresses.py: lista las direcciones de esta computadora (red local, Radmin, VPN) para decírselas a quien se une.
- src/blindblock/net/firewall.py: la regla del cortafuegos de Windows, estrecha (solo TCP entrante, solo el puerto de la sala, solo este programa) y que solo se crea si la persona acepta.
- src/blindblock/game/online.py: menú Jugar en línea, asistente de permisos (estilo TeamTalk), sala, cuenta regresiva, carrera, rendición, resultado y revancha.
- La revancha en las reglas de la partida (net/match.py) y en el protocolo.
- tests/test_server.py (conexiones TCP reales), tests/test_online_screens.py (pantallas con un cliente falso) y tests/test_online_e2e.py (el juego real alojando una sala y otro cliente real uniéndose).
- Sin modo VPS: decisión de la autora.

Cómo jugar (desde esta carpeta):

    ..\..\.venv\Scripts\python.exe main.py

Cómo probar:

    ..\..\.venv\Scripts\python.exe -m unittest discover -s tests

Conceptos para estudiar: sockets TCP y asyncio, hilos y colas para no bloquear la interfaz, protocolos de línea, servidor autoritativo, principio de mínimo privilegio (una regla de cortafuegos lo más estrecha posible), pruebas de integración con conexiones reales en localhost, dobles de prueba (cliente falso).