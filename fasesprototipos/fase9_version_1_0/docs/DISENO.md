# Blindblock: documento de diseño

Blindblock, un audiojuego basado en Blankblock (Lighttech Interactive, 2006; idea original de Robert Osztolykan).

## Reglas
- Tablero cuadrado lleno de piezas con un único hueco al azar. Tableros y hueco aleatorios, generados desde una semilla.
- Tamaños: principiante 3, intermedio 9, avanzado 12, experto 20, maestro 32.
- Coordenadas x,y como plano cartesiano: 1,1 es abajo a la izquierda. X crece a la derecha, Y crece hacia arriba. Sin letras ni colores.
- Saltar: seleccionar una pieza (Espacio), ir a un hueco a 2 casillas en línea recta, soltar (Espacio). La pieza del medio se elimina.
- Desplazar: Enter sobre una pieza, flecha hacia un hueco vecino. Cuesta puntos. Escape cancela.
- Selección: persiste mientras el jugador se mueve por el tablero. Se quita con Escape o con Espacio sobre la misma pieza. Espacio sobre otra pieza cambia la selección. La tecla X dice qué pieza está seleccionada y G lleva el cursor hasta ella. Desplazar otra pieza no quita la selección.
- Se gana con una sola pieza restante.
- Tablero muerto: ningún salto posible y puntos insuficientes para desplazar. El sistema lo detecta solo. Es una derrota, sin récord. Mientras queden piezas y huecos siempre existe algún desplazamiento físico, así que el único motivo posible es la falta de puntos.

## Puntuación (valores en config, ajustables tras las pruebas)
- Pieza eliminada: 10.
- Desplazamiento: cuesta lo que valen 1, 4, 4, 5 y 6 piezas eliminadas (10, 40, 40, 50 y 60 puntos) en principiante, intermedio, avanzado, experto y maestro. Cada desplazamiento ya hecho encarece el siguiente un 25 % del costo base (un 100 % en principiante: 10, 20, 30). Sin puntos suficientes, el movimiento es inválido.
- Bono por línea: dejar completamente vacía una fila o una columna da un bono, el mismo para filas y columnas, una sola vez por línea. Se calcula repartiendo entre todas las líneas el 10 % de los puntos de limpiar el tablero, con un mínimo de 5: 5 en principiante e intermedio, 6 en avanzado, 10 en experto y 16 en maestro. NVDA anuncia "Fila 2 despejada, más 5 puntos".
- Por qué el primer desplazamiento de principiante cuesta una sola pieza y los siguientes se encarecen rápido: con un costo base de 12 o más, los 4 inicios con el hueco en un borde son imposibles de ganar (tras la primera jugada solo hay 10 puntos y ahí ya hace falta desplazar), sin importar el bono. Con base 10 y escalada del 100 %, los 8 inicios son ganables pero un desplazamiento desperdiciado sí cuesta caro: tras 3 acciones cualesquiera quedan arruinadas el 21 % de las partidas con el hueco en una esquina y el 56 % con el hueco en un borde (con escalada del 25 % eran 12 % y 56 %). Las jugadas de salto por sí solas nunca arruinan un 3x3. Explicación completa: en 3x3 hacen falta 2 desplazamientos (hueco en una esquina) o 3 (hueco en un borde) para ganar, y solo hay 7 jugadas que dan puntos. Con costo de 3 piezas ningún inicio era ganable, y el bono por línea solo no lo arregla (hay que desplazar antes de vaciar ninguna línea). tools/solver.py y tests/test_economy.py comprueban que los 8 inicios son ganables y que las tres primeras jugadas nunca arruinan la partida.- Victoria: 5 por cada pieza inicial.
- Bonus de tiempo: empieza en 2 por cada pieza inicial, baja 1 cada 5 segundos, se suma solo al ganar.

## Audio
- Diseño idéntico al original: solo sonidos, sin paneo ni tono. OpenAL Soft como motor.
- Música de fondo con F1 a F4.
- Todo texto, menú y aviso lo lee el lector de pantalla (NVDA) con accessible_output2, que incluye nvdaControllerClient.
- Anunciar la coordenada al moverse es opcional y viene apagado. La tecla O la dice a demanda.

## Datos (fase 4)
- Todo se guarda en la carpeta userdata, junto al juego, para que sea portable.
- 5 ranuras de guardado (userdata/saves). Se guarda con F5 o al salir de la partida. El guardado incluye el tablero, los puntos, el tiempo transcurrido, los desplazamientos hechos, las líneas ya cobradas, la selección, la posición del cursor y el registro de jugadas.
- Una posición solo se carga una vez. Al cargarla se borra la ranura y quedan anotados en un registro firmado (consumed.json) tanto el identificador del guardado como la posición (la partida y cuántas jugadas lleva). Consecuencias: restaurar una copia del archivo no sirve, y una posición ya cargada no se puede volver a guardar hasta hacer una jugada nueva. Así no se puede cargar, guardar de inmediato y repetir sin límite. Además, guardar una posición que ya está en otra ranura reemplaza esa copia, para que nadie acumule reintentos guardando lo mismo en varias ranuras. Límite: quien restaure todos los archivos de userdata a un momento anterior engaña a un juego local; en línea lo impide el servidor.
- Récords locales (userdata/records.json): top 10 por dificultad, solo con partidas ganadas. Orden: más puntos, luego menos tiempo, luego el más antiguo. Un tablero muerto no genera récord.
- Archivos firmados con HMAC: partidas, registro de cargas y récords. Si se editan a mano, se detectan: una ranura aparece como dañada y los récords se ignoran con un aviso. Es un freno, no seguridad real, porque la clave viaja dentro del programa; la defensa de verdad en línea es que el servidor valida las jugadas.
- Opciones (userdata/settings.json) y huecos recientes (userdata/history.json) sin firma.
- El nombre del jugador se escribe en Opciones y aparece en los récords.
## Traducciones
- Diccionario por idioma en la carpeta locales. Inglés por defecto, español para los testers.

## Online 1 contra 1 (fases 6 a 8)
- El host elige el tamaño. El botón de listo aparece cuando entra el segundo jugador.
- Mismo tablero para los dos. Gana quien termina primero. Al ganar uno, el tablero del otro se cierra.
- Se puede rendir. Si se cae la conexión en plena carrera hay 60 segundos para reconectar con un secreto que el servidor da a cada jugador (ver docs/ONLINE_PROTOCOLO.md); el rival sigue jugando y el reloj no se detiene.
- Avisos del rival al 75, 50, 25, 10, 5 y 1 por ciento. Configurables: sonido, lector, ambos o nada.
- Tablero muerto (sin saltos y sin puntos para desplazar): es una derrota para ese jugador, y gana el rival, que no necesita haber terminado. No se comparan piezas restantes, porque quien quisiera hacer trampa podría buscar a propósito un tablero muerto con pocas piezas. La partida termina en el primer tablero muerto, así que no hay caso de empate.
- Arquitectura de red: TCP con mensajes JSON por línea, solo biblioteca estándar. El anfitrión es el propio juego (para localhost, red local y Radmin). No habrá servidor dedicado ni modo VPS: decisión de la autora, nadie jugaría esto en un VPS. Si algún día hiciera falta, el mismo módulo de servidor se podría ejecutar aparte sin cambiar el protocolo. Ver docs/ONLINE_PROTOCOLO.md y docs/ONLINE_GUIA.md.
- El servidor valida cada jugada y mide el tiempo. Un cliente cuyos datos no coincidan es expulsado.
- Anticheat offline (fase 5): cada 5 segundos durante la partida se buscan procesos y ventanas de herramientas como Cheat Engine, ArtMoney o WeMod; si aparece una, el juego avisa y se cierra a los 5 segundos. El puntaje no se guarda tal cual en memoria: se ofusca con claves aleatorias y se verifica con una segunda copia; si se edita una, la partida queda marcada como manipulada, se cierra el juego y no se registra récord. Las partidas y los récords van firmados. No hay pausa automática al perder el foco de la ventana: cambiar de ventana en plena partida es trampa y en línea sería contraproducente, para eso está la tecla P. Durante las fases 5 a 8 existió un modo de desarrollo (--dev) para probar sin anticheat; se quitó en la fase 9 y el anticheat siempre está activo (solo las pruebas automáticas lo apagan por código). Es un freno local, no seguridad real; la defensa de verdad en línea es el servidor. No se vigila el tiempo (speedhack) porque los falsos positivos al suspender el equipo cerrarían partidas legítimas.
- Los récords son solo locales. El servidor solo sirve para jugar.

## Fases
Estado: versión 1.0, fases 0 a 9 hechas (la 7 es el modo en línea con red real, sala, carrera, revancha y asistente del cortafuegos; la 8, las pruebas con personas reales: avisos de antivirus de otra marca, empaquetado con cx_Freeze y documentación). 0 preparación, 1 núcleo lógico, 2 audio y entrada, 3 juego offline, 4 persistencia, 5 pulido (anticheat offline, registro de errores, pausa al perder el foco, README), 6 preparar online, 7 servidor y 1v1, 8 pruebas reales (decisión de la autora: no habrá estadísticas, mejor de 3 ni espectadores), 9 reconexión, quitar el modo --dev y empaquetado en un zip portable con la documentación. Hay ayuda rápida con Ctrl+F1, sin tutorial. Decisión de la autora: sin tutorial (las mecánicas son sencillas y basta el README) y el zip se hace al final, cuando el modo en línea y su documentación estén listos.

## Modo visual (para personas que ven)
El juego se podrá usar con o sin gráficos. Con lector de pantalla y sonidos funciona igual que sin ventana visible. Los gráficos son un extra, nunca la única forma de saber algo.
- Procedurales: todo se dibuja por código con pygame-ce (cuadrícula, piezas, cursor, selección). No hacen falta imágenes.
- Opción "Modo visual" activable en el menú de opciones.
- Menús y mensajes del juego también se muestran como texto en pantalla, con las mismas frases que lee el lector, tomadas del sistema de traducciones.
- Accesibilidad visual (WCAG): contraste de texto de al menos 4.5 a 1, contraste de elementos gráficos de al menos 3 a 1, la información nunca depende solo del color (la pieza seleccionada y el cursor se distinguen por forma y contorno, no solo por color), tamaño de texto y de casillas ajustable, y ninguna animación parpadeante.
- Tableros grandes (20 y 32): el modo visual muestra una porción con desplazamiento que sigue al cursor.
- Se construye sobre la ventana que ya necesitamos para leer el teclado: fase 2 crea la ventana y el texto de menús, fase 3 dibuja el tablero.