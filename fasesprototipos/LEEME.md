# Prototipos por fase

Cada carpeta es una copia autónoma y funcional del proyecto al terminar una fase. Sirven para estudiar cómo evolucionó el programa, por ejemplo en clase de algoritmos y programación. Las copias no cambian después de cerradas: el proyecto vivo está en la carpeta principal.

Todas se ejecutan con el Python del entorno virtual del proyecto principal. Ejecuta los comandos desde dentro de la carpeta de la fase.

- fase0_preparacion: motor de audio con OpenAL y lector de pantalla. Demuestra cómo hablarle a una DLL con ctypes.
- fase1_nucleo_logico: reglas del juego, puntuación, tablero, pruebas automáticas y un prototipo de consola.
- fase2_audio_y_menus: motor de audio, voz, traducciones, menús navegables por teclado y modo visual básico. Es el primer prototipo con ventana y sonidos reales.
- fase3_partida_offline: el juego completo sin red: tablero, teclas del original, pausa, escaneo, fin de partida y modo visual del tablero.
- fase4_guardado_y_records: guardar y cargar partidas (una sola vez), récords locales firmados y nombre del jugador.
- fase5_pulido: anticheat local, puntaje protegido, registro de errores, pausa al perder el foco y README.
- fase6_prepara_online: protocolo y reglas de la partida en línea, probados sin abrir un puerto.
- fase7_en_linea: el modo en línea con red real, sala, carrera y revancha, probado con conexiones TCP de verdad.
- fase8_pruebas_reales: lo aprendido al probar en computadoras reales: avisos de antivirus de otra marca, ajustes del asistente de red, salida con Enter, sonido de victoria que se corta, empaquetado con cx_Freeze y textos editables.
- fase9_version_1_0: la versión 1.0: reconexión en línea, sin modo de desarrollo y con el empaquetado final.

## Ideas para estudiar en cada fase
- Fase 0: ctypes (llamar código de otra librería), carga de audio, manejo de recursos.
- Fase 1: representación de un tablero con listas, validación de movimientos, máquina de estados (jugando, ganó, bloqueado), semillas y números aleatorios, pruebas unitarias.
- Fase 2: arquitectura por capas, pila de pantallas, bucle de eventos, streaming de audio, traducciones.
- Fase 3: máquina de estados, separación reglas y presentación, temporizadores en un bucle, dibujo procedural.
- Fase 4: serialización, firmas HMAC, escritura atómica, validación de datos, UUID.
- Fase 5: propiedades, ofuscación (y su límite), expresiones regulares, manejo de errores.
- Fase 6: servidor autoritativo, validación de entradas no confiables, máquinas de estados, protocolos con JSON.
- Fase 7: sockets y asyncio, hilos y colas, servidor autoritativo, mínimo privilegio, pruebas de integración.
- Fase 8: pruebas con usuarios reales, congelar una aplicación (cx_Freeze), detectar procesos con psutil, avisar sin tocar lo ajeno.
- Fase 9: tolerancia a fallos en red, secretos de sesión (secrets, hmac.compare_digest), por qué un modo de depuración no debe llegar al producto final.
