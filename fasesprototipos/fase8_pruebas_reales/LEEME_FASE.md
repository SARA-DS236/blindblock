# Fase 8: pruebas reales y paquete portable

Qué cambió sobre la fase 7, a raíz de probar el juego en computadoras de verdad:
- Aviso de antivirus o cortafuegos de otra marca (src/blindblock/net/addresses.py, función security_software): mira los nombres de los procesos en marcha (Norton, McAfee, Kaspersky...) y el juego avisa al crear una sala y cuando falla una conexión. Solo avisa; no toca nada. Nació de un caso real: el cortafuegos de Norton bloqueaba la conexión aunque Windows la permitía.
- Asistente del cortafuegos: ahora recomienda "todas las redes" para Radmin (usa a la vez red privada y pública) y explica que solo configura el cortafuegos de Windows.
- Confirmar la salida con Enter si se eligió "Salir" a propósito (con Escape o al cerrar la ventana sigue preseleccionado "No"). Escape siempre cancela.
- El sonido de victoria o derrota (puede durar 36 segundos) se corta con la primera tecla en el menú de resultado, en local y en línea.
- Empaquetado portable con cx_Freeze (tools/build_cxfreeze.py), en lugar de PyInstaller, por recomendación de un beta tester y por los falsos positivos de antivirus. Conserva la carpeta userdata al reconstruir y no la mete en el zip. Arranca en 1 segundo.
- tools/ayuda_texto.py y la carpeta textos_para_editar: exportar la ayuda rápida a texto para editarla y volver a importarla.
- Documentación revisada por la autora (README, LEEME, ayuda rápida) y guía en línea con las secciones de antivirus de otra marca y de varias salas a la vez.
- Pruebas nuevas: 350 en total (avisos, confirmación de salida, corte del sonido, dos salas independientes a la vez).

Cómo jugar (desde esta carpeta):

    ..\..\.venv\Scripts\python.exe main.py

Cómo probar:

    ..\..\.venv\Scripts\python.exe -m unittest discover -s tests

Conceptos para estudiar: probar con usuarios reales y convertir lo que falla en pruebas; congelar una aplicación Python en un ejecutable (cx_Freeze) y por qué los antivirus desconfían; detectar procesos con psutil; no tocar lo que no es tuyo (avisar en vez de modificar); salas independientes por anfitrión (cada servidor es una sala).
