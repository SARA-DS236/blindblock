# Fase 6: preparar el modo en línea (sin red todavía)

Qué se añadió sobre la fase 5:
- src/blindblock/net/protocol.py: formato de los mensajes (JSON por línea sobre TCP), con validación estricta de todo lo que llega de la red.
- src/blindblock/net/match.py: las reglas de una partida 1 contra 1 sin conocer sockets: sala, botón de listo, cuenta regresiva, mismo tablero para los dos, jugadas validadas por el servidor, avisos de avance del rival, victoria, tablero muerto, rendición y desconexión. Deja los mensajes en una cola, así se prueba entera.
- src/blindblock/core/replay.py: reproduce una lista de jugadas con sus tiempos y devuelve el mismo resultado.
- docs/ONLINE_PROTOCOLO.md: el protocolo y las reglas. docs/ONLINE_GUIA.md: cómo conectarse (localhost, red local, Radmin, VPS).
- tests/test_net.py: 38 pruebas del protocolo, la partida y la repetición.
- Ayuda rápida con Ctrl+F1 (solo Enter avanza) y su sonido discreto.

Cómo probar (desde esta carpeta):

    ..\..\.venv\Scripts\python.exe -m unittest discover -s tests

Conceptos para estudiar: un servidor autoritativo (el cliente solo envía jugadas), validar entradas no confiables, diseñar la lógica sin red para poder probarla, máquinas de estados (sala, cuenta regresiva, partida, fin), colas de eventos, protocolos de texto con JSON.