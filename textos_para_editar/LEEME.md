# Blindblock
By Sara DS
Un audiojuego de puzzle basado en Blankblock (Lighttech Interactive, 2006). Se juega con teclado, mouse y lector de pantalla (NVDA) leyendo todos los menús y avisos. También dispone de un modo con gráficos para usuarios visuales.

## Cómo se juega
El tablero es un cuadrado lleno de piezas con un único hueco. Tu objetivo es dejar **una sola pieza**.

- **Saltar:** selecciona una pieza con Espacio, ve a un hueco que esté a dos casillas en línea recta (horizontal o vertical) con una pieza en medio, y pulsa Espacio. La pieza del medio desaparece. No valen diagonales ni saltos más largos.
- **Desplazar:** con Enter sobre una pieza y una flecha, la mueves una casilla a un hueco adyacente. Cuesta puntos. Escape cancela.
- **Coordenadas:** x,y como en un plano. La casilla 1,1 está abajo a la izquierda; x crece hacia la derecha e y hacia arriba. Al empezar apareces justo sobre el hueco.
- **Tablero muerto:** si no quedan saltos y no te alcanzan los puntos para desplazar, pierdes. Un tablero muerto no genera récord.

## Dificultades
Cada dificultad modifica el tamaño del tablero y los puntos.
Principiante 3 por 3, intermedio 9 por 9, avanzado 12 por 12, experto 20 por 20 y maestro 32 por 32. El hueco aparece en un lugar al azar, y el juego evita repetirlo en partidas seguidas.

## Puntos
- Cada pieza eliminada da 10.
- Dejar vacía una fila o una columna da un bono (el mismo para ambas, una vez por línea): 5 en principiante e intermedio, 6 en avanzado, 10 en experto y 16 en maestro.
- Un desplazamiento cuesta 10 puntos en principiante, 40 en intermedio y avanzado, 50 en experto y 60 en maestro. Cada desplazamiento ya hecho encarece el siguiente: un 100 % del costo base en principiante (10, 20, 30...) y un 25 % en las demás.
- Al ganar sumas 5 puntos por cada pieza con la que empezó el tablero, más un bono de tiempo que empieza en 2 puntos por pieza y baja 1 cada 5 segundos.

## Teclas
- Flechas: moverse. Ctrl y flechas: ir al borde.
- Espacio: seleccionar y soltar. Enter y una flecha: desplazar. Escape: quitar la selección, o salir.
- O: coordenadas. T: tiempo. S: puntos. B: porcentaje despejado. C y R: escanear columna y fila. X: qué pieza está seleccionada. G: ir a ella. V: anunciar coordenadas al moverse. H: récord. P: pausa. F5: guardar.
- F1 a F4 y F6 con F7: volumen de la música. Shift con F6 y F7: volumen de los efectos.
- Ctrl y F1: ayuda rápida. Enter pasa a la siguiente sección, Retroceso vuelve, R repite y Escape sale.

## Guardar y cargar
Hay 5 ranuras. Se guarda con F5 o al salir de la partida con Escape. **Una posición solo se puede cargar una vez**: al cargarla se borra la ranura y no se puede volver a guardar tal cual hasta que hagas una jugada. Guardar una posición que ya está en otra ranura reemplaza esa copia. Esto evita repetir un mismo punto sin límite.

## Récords
Se guardan los 10 mejores de cada dificultad, solo con partidas ganadas y solo en tu computadora. El nombre se escribe en Opciones.

## Opciones
Idioma (inglés o español), voz del lector, anunciar coordenadas, volúmenes, modo visual, avisos del rival (para el modo en línea) y nombre del jugador. En Jugar en línea, Permiso de red, puedes volver a abrir el asistente o quitar la regla de Windows.

## Mouse y juego sin lector de pantalla
El juego se diseñó para teclado y lector de pantalla. En modo visual, también se puede usar el mouse, y nunca interfiere con el teclado: solo actúa al hacer clic, así que moverlo no hace nada. En los menús, haz clic en una opción para elegirla y usa el scroll para subir y bajar. En la partida, haz clic en una casilla para llevar el cursor allí: si tiene una pieza el clic la selecciona, y si ya había una seleccionada el clic salta hacia ese vacío. Hacer clic otra vez sobre la pieza seleccionada, o clic derecho, quita la selección. Los botones a la derecha del tablero hacen lo mismo que las teclas (desplazar, pausa, escanear fila y columna, guardar, salir y ayuda rápida), con la tecla mencionada en cada uno. Todas las pantallas tienen un botón Atrás y uno de ayuda rápida, y la última sección de la ayuda rápida explica todo esto. Para escribir texto, como tu nombre o una dirección, sigues necesitando el teclado. Todo esto requiere el modo visual activado; cuando esté apagado, el mouse no hace nada.

Si no hay ningún lector de pantalla abierto, el juego no habla: nunca usa la voz de Windows. Los sonidos funcionan igual y, con el modo visual activado, todos los mensajes aparecen en una franja en la parte de abajo de la pantalla.

## Jugar en línea
Se dispone de un modo en línea, para 2 jugadores. Uno de los dos crea una sala desde el menú Jugar en línea y el otro se une escribiendo su dirección. Sirve para la misma computadora, la misma casa (localhost) o una red privada como Radmin. La primera vez que creas una sala, un asistente te explica el permiso que Windows necesita y lo pide por ti. Los 2 jugadores reciben el mismo tablero, gana quien lo despeja primero, y al terminar se puede pedir la revancha. En línea no hay pausa, ni guardado, ni récords. Si juegan por Radmin, quien crea la sala debe obtener el permiso en todas las redes. Un antivirus o cortafuegos externo (por ejemplo Norton) puede bloquear la conexión aunque Windows la permita: añade Blindblock a sus excepciones o desactívalo un momento mientras juegan. Si la conexión se cae  con la partida en curso, el juego intenta reconectar solo durante unos 55 segundos y tu rival puede seguir jugando mientras tanto.

## Actualizaciones
Cada vez que el juego se inicia, busca en GitHub si hay una nueva versión. Solo avisa; nunca instala nada por sí solo. Para instalarla, elige Buscar actualizaciones en el menú principal: el juego descarga la versión nueva, comprueba que la descarga esté íntegra, se cierra, reemplaza sus archivos y se abre otra vez, conservando tus configuraciones, partidas y récords. Si algo falla, no se cambia nada o se restaura la versión anterior. La búsqueda solo contacta con GitHub y no envía nada sobre ti, aparte de lo que envía cualquier página web al visitarla. Puedes apagar la búsqueda al iniciar en Opciones. La carpeta del juego debe estar en un lugar donde puedas escribir, como Documentos. Siempre puedes descargar la última versión a mano desde la página del juego en GitHub.

## Trampas
Si se detecta una herramienta como Cheat Engine mientras juegas, el juego avisa y se cierra. También se vigila que el puntaje no sea editado.  En el modo en línea el servidor valida cada jugada.

## Si algo falla
- Si el lector no habla, comprueba que NVDA esté abierto antes de iniciar el juego.
- Si el juego deja de hablar, o dejas de ver la pantalla después de cambiar el modo visual, pulsa Control, shift A. Activa la voz del lector de pantalla y el modo visual, funciona en cualquier momento, incluso en los menús.
- Si hay un error inesperado, el juego lo dice en voz alta y guarda los detalles en `userdata/crash.log`.
- Tus configuraciones, partidas y récords están en la carpeta `userdata`. Si editas esos archivos a mano, el juego los detecta y los ignora.

## Créditos
- Idea original: Blankblock, de Lighttech Interactive (2006), por Robert Osztolykan.
- Esta versión, Blindblock, es una reimplementación nueva.
- Motor de audio: OpenAL Soft (incluido, LGPL).
- Librerías: pygame-ce, accessible_output2, soundfile, numpy y psutil.
- Desarrollado por Sara DS.
- Gracias a Arcadian, Chopin y Dhegwork-adakly por probar el juego y dar su opinión para mejorar este proyecto.
