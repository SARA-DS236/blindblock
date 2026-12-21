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
- Sin jugadas: ningún salto posible y puntos insuficientes para desplazar. El sistema lo detecta solo.

## Puntuación (valores en config, ajustables tras las pruebas)
- Pieza eliminada: 10.
- Desplazamiento: cuesta lo que valen 3, 4, 4, 5 y 6 piezas eliminadas (30, 40, 40, 50 y 60 puntos) en principiante, intermedio, avanzado, experto y maestro. Sin puntos suficientes, el movimiento es inválido.
- Victoria: 5 por cada pieza inicial.
- Bonus de tiempo: empieza en 2 por cada pieza inicial, baja 1 cada 5 segundos, se suma solo al ganar.

## Audio
- Diseño idéntico al original: solo sonidos, sin paneo ni tono. OpenAL Soft como motor.
- Música de fondo con F1 a F4.
- Todo texto, menú y aviso lo lee el lector de pantalla (NVDA) con accessible_output2, que incluye nvdaControllerClient.
- Anunciar la coordenada al moverse es opcional y viene apagado. La tecla O la dice a demanda.

## Datos
- Guardado portable en la carpeta userdata junto al juego.
- 5 ranuras. Una partida guardada solo se carga una vez.
- Récords locales por dificultad. Opciones dentro del juego.
- Partidas y récords firmados para detectar edición manual.

## Traducciones
- Diccionario por idioma en la carpeta locales. Inglés por defecto, español para los testers.

## Online 1 contra 1 (fases 6 a 8)
- El host elige el tamaño. El botón de listo aparece cuando entra el segundo jugador.
- Mismo tablero para los dos. Gana quien termina primero. Al ganar uno, el tablero del otro se cierra.
- Se puede rendir. Reconexión queda para después.
- Avisos del rival al 75, 50, 25, 10, 5 y 1 por ciento. Configurables: sonido, lector, ambos o nada.
- Sin jugadas posibles: pierde ese jugador. Si ambos, gana quien tenga menos piezas, y si empatan, quien llegó antes.
- El servidor valida cada jugada y mide el tiempo. Un cliente cuyos datos no coincidan es expulsado.
- Anticheat offline: detectar Cheat Engine y cerrar el juego, ofuscar valores en memoria y firmar archivos.
- Los récords son solo locales. El servidor solo sirve para jugar.

## Fases
0 preparación, 1 núcleo lógico, 2 audio y entrada, 3 juego offline, 4 persistencia, 5 pulido y zip portable, 6 preparar online, 7 servidor y 1v1, 8 extras.

## Modo visual (para personas que ven)
El juego se podrá usar con o sin gráficos. Con lector de pantalla y sonidos funciona igual que sin ventana visible. Los gráficos son un extra, nunca la única forma de saber algo.
- Procedurales: todo se dibuja por código con pygame-ce (cuadrícula, piezas, cursor, selección). No hacen falta imágenes.
- Opción "Modo visual" activable en el menú de opciones.
- Menús y mensajes del juego también se muestran como texto en pantalla, con las mismas frases que lee el lector, tomadas del sistema de traducciones.
- Accesibilidad visual (WCAG): contraste de texto de al menos 4.5 a 1, contraste de elementos gráficos de al menos 3 a 1, la información nunca depende solo del color (la pieza seleccionada y el cursor se distinguen por forma y contorno, no solo por color), tamaño de texto y de casillas ajustable, y ninguna animación parpadeante.
- Tableros grandes (20 y 32): el modo visual muestra una porción con desplazamiento que sigue al cursor.
- Se construye sobre la ventana que ya necesitamos para leer el teclado: fase 2 crea la ventana y el texto de menús, fase 3 dibuja el tablero.