# Catálogo de sonidos

El mapa evento a archivo está en src/blindblock/engine/sounds.py. Para cambiar un sonido basta con reemplazar el archivo .ogg o editar ese mapa. Todos los efectos están en assets/sounds. La música está en assets/music; pausemusic.ogg se busca en las dos carpetas.

## Tablero
- tile: tile.ogg, casilla con pieza.
- empty: emptysquare.ogg, casilla vacía.
- border: boardborder.ogg, borde del tablero.
- select: selecttile.ogg, pieza seleccionada.
- selected_step: selectedtilestep.ogg, al pasar sobre la pieza seleccionada.
- deselect: cancelselection.ogg, selección cancelada.
- clear: deletetile.ogg, pieza eliminada.
- invalid: invalidmove.ogg, movimiento inválido.
- shift_warn: simplemovewarn.ogg, aviso de desplazar.
- shift: simplemove.ogg, pieza desplazada.
- shift_cancel: cancelmove.ogg, desplazamiento cancelado.

## Partida
- win: win1.ogg. lose: loose1.ogg. finish: finish1.ogg, suena cuando alguien termina, antes de la victoria o derrota en online.
- no_moves: nomoves.ogg. save_ok: savegame.ogg. pause: gamepaused.ogg. resume: gameresumed.ogg. loading: loadingboard.ogg, sincronizado con el lector diciendo "cargando".

## Menús (procedurales, generados por tools/gen_sounds.py)
- menu_move: menumove.ogg. menu_select: menuselect.ogg. menu_back: menuback.ogg.
- Sonido de madera fuerte y corto, a juego con el resto de efectos.

## Online
- join_lobby: joinlobby.ogg. leave_lobby: leavelobby.ogg. player_ready: playerready.ogg.
- countdown: countdown.ogg, un clic de reloj que se repite tres veces (se subió al nivel de los sonidos de menú).
- countdown_go: countdowngo.ogg (procedural, campanita larga al final).
- rival_progress: rivalprogress.ogg (procedural, notas Do y La suaves, tipo aviso de cabina de avión).

## Ajustes de volumen por evento
En src/blindblock/engine/sounds.py, el diccionario GAIN sube o baja un evento sin tocar el archivo .ogg. Ahora: tile (casilla con pieza) x1.6 y shift (pieza desplazada) x0.55. Un valor mayor que 1 amplifica; cuidado con saturar.

## Niveles de volumen
Los efectos del original rondan -17 a -25 dB de nivel medio (RMS). Los sonidos procedurales de aviso y de cuenta regresiva apuntan a unos -25 dB con el pico limitado, para que no saturen ni se opaquen con la música al 50 %. tools/gen_sounds.py los normaliza por nivel medio y no por pico.

## Música
- menu: menumusic.ogg. game: gamemusic.ogg. pause: pausemusic.ogg, suena mientras la partida está en pausa hasta reanudar.
