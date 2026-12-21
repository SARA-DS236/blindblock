# Protocolo del modo en línea (versión 1)

Este documento describe lo que ya está implementado y probado en `src/blindblock/net/protocol.py` y `src/blindblock/net/match.py`. La red que lo usa está en src/blindblock/net/server.py (servidor) y client.py (cliente), y las pantallas en src/blindblock/game/online.py.

## Quién aloja
El anfitrión es el propio juego: al crear una sala arranca el servidor en un hilo (GameServer, una sola sala) y se conecta a él como cualquier otro jugador, así los dos usan el mismo camino. No hay servidor dedicado ni modo VPS. Si algún día hiciera falta, python -m blindblock.net.server ya lo ejecuta suelto sin cambiar el protocolo.

## Transporte
- TCP. Puerto por defecto: 7777.
- Cada mensaje es un objeto JSON en una sola línea terminada en salto de línea, codificado en UTF-8. Tamaño máximo de una línea: 32 KB.
- Solo biblioteca estándar de Python (asyncio): no hace falta instalar nada más.
- Sin cifrado. Solo viajan el nombre elegido y las jugadas. No se envía ninguna contraseña ni dato personal.

## Principios
- **El servidor manda.** Guarda su propia copia del tablero de cada jugador, aplica cada jugada con las mismas reglas del juego (`core.game`) y mide el tiempo con su reloj. Lo que un cliente diga de su puntaje o su tiempo se ignora: el cliente solo envía jugadas.
- **Mismo tablero para los dos.** Al terminar la cuenta regresiva, el servidor envía el tablero (`rows`) a los dos jugadores a la vez, con el hueco ya sorteado.
- **Nada se da por bueno.** Cada mensaje se valida (tipos, rangos, tamaño) antes de usarse, en el servidor y también en el cliente.

## Mensajes del cliente al servidor
- `hello`: `v` (versión del protocolo), `name` (nombre, máximo 16 caracteres, se limpia). Es lo primero que se envía.
- `create`: `difficulty`. Crea una sala; quien la crea es el anfitrión.
- `join`: `room` (código de sala, hasta 8 letras o números). En una red local se puede dejar vacío.
- `setdiff`: `difficulty`. Solo el anfitrión, solo antes de empezar.
- `ready`: `ready` (verdadero o falso). Solo cuando ya hay dos jugadores.
- `move`: jugada. Salto: `kind: "jump"`, `x`, `y`, `tx`, `ty`. Desplazamiento: `kind: "shift"`, `x`, `y`, `dir` (`left`, `right`, `up` o `down`). Coordenadas de 1 a 32.
- `sync`: pide el estado autoritativo propio.
- `resume`: `token`. Se envía justo después de `hello`, en una conexión nueva, para volver a una carrera tras perder la conexión (ver Reconexión).
- `surrender`, `leave`, `rematch`, `ping` (`n`).

## Mensajes del servidor al cliente
- `welcome`: `v`, `id`.
- `error`: `code`, `msg`.
- `room`: `room`, `difficulty`, `you`, `players` (lista con `id`, `name`, `ready`, `host`). Se envía cada vez que cambia la sala.
- `countdown`: `n` = 3, 2, 1. El valor 0 significa cancelada.
- `go`: `rows` (una cadena por fila, de y=1 a y=tamaño; `#` pieza y `.` hueco), `difficulty`, `seed`. El reloj de la partida arranca en este momento.
- `move_result`: `ok`, `score`, `pieces`. Si ok es verdadero: `kind`, `moves_done`, `points`, `lines` (filas o columnas vaciadas). Si es falso: `reason`; y a continuación llega un `state` para resincronizar.
- `rival`: `pieces`, `percent_remaining`, `alert`. Informa del avance del contrincante. `alert` es el umbral de aviso recién cruzado (75, 50, 25, 10, 5 o 1) o nulo.
- `state`: `rows`, `score`, `shifts_done`, `moves_done`.
- `finish`: `winner`, `reason` (`cleared`, `dead`, `surrender` o `disconnect`), `results` (por jugador: `name`, `time`, `score`, `pieces`).
- `session`: `token`. Se envía una sola vez, solo al jugador que entra, y es su secreto para reconectarse. Nunca va en `room` ni se le dice al rival.
- `resumed`: `id`. La reconexión funcionó; `id` es el mismo jugador de antes.
- `rival_status`: `away` (verdadero si el rival perdió la conexión, falso si ya volvió), `seconds` (cuánto tiempo tiene para volver).
- `pong`: `n`.

## Flujo de una partida
1. El cliente conecta y envía `hello`. El servidor responde `welcome`.
2. El anfitrión envía `create` con el tamaño. Cada cambio llega a todos como `room`.
3. El segundo jugador envía `join`. Solo entonces tiene sentido el botón de listo.
4. Cada jugador envía `ready`. Cuando los dos están listos empieza la cuenta: 3, 2, 1. Quien se arrepiente la cancela.
5. Llega `go` a los dos con el mismo tablero. A partir de ahí se envían `move` y se reciben `move_result` y `rival`.
6. La partida termina con `finish`. El tablero del perdedor se cierra: sus jugadas posteriores se rechazan.

## Reglas de la partida
- Gana quien deja una sola pieza primero, según el reloj del servidor. Si dos jugadas llegan casi a la vez, gana la que el servidor procesa primero.
- **Tablero muerto = derrota.** Si un jugador se queda sin saltos y sin puntos para desplazar, pierde y gana el rival aunque no haya terminado. No se comparan piezas restantes: así nadie gana buscando un tablero muerto a propósito con pocas piezas.
- Rendirse da la victoria al rival. Salir a propósito (`leave`) durante la carrera también. Perder la conexión sin avisar da un margen: ver Reconexión.
- Los avisos de progreso salen cuando al rival le queda el 75, 50, 25, 10, 5 y 1 por ciento de las piezas. Como mucho llega un aviso por jugada (el más bajo cruzado); en tableros pequeños varios umbrales pueden cruzarse a la vez. Cada jugador elige en Opciones si los oye como sonido, voz, ambos o ninguno.
- El tablero se genera evitando los huecos recientes y se envía entero: los clientes no necesitan generar nada ni compartir un algoritmo.

## Reconexión
- Al entrar en la sala cada jugador recibe `session` con un secreto aleatorio de 128 bits. Solo sirve para recuperar su propio asiento.
- Si la conexión se cae **en plena carrera** (no en la sala, ni en la cuenta regresiva, ni a propósito con `leave`), el servidor no da la partida por perdida: marca al jugador como ausente, avisa al rival con `rival_status` y espera 60 segundos. El reloj de la carrera no se detiene y el rival sigue jugando; si termina antes, gana normalmente.
- El jugador abre una conexión nueva, envía `hello` y `resume` con su secreto. El servidor responde `resumed`, vuelve a enviar `room` y `state` (el tablero y el puntaje autoritativos) y, si la partida ya terminó mientras estaba fuera, también `finish`. El rival recibe `rival_status` con `away` falso.
- Si el servidor aún no se había dado cuenta de que la conexión vieja murió (un corte de wifi puede tardar en notarse), `resume` igualmente vale y reemplaza esa conexión, que se cierra.
- Si no vuelve en 60 segundos, el servidor lo da por salido: pierde por desconexión y gana el rival. Un secreto que no corresponde a nadie recibe el error `resume_failed`.
- El cliente del juego reintenta cada 2 segundos durante 55 segundos y avisa por voz. Escape deja de reintentar y sale de la partida.

## Códigos de error de la partida
`bad_difficulty`, `unknown_player`, `in_progress`, `already_in`, `room_full`, `not_host`, `need_opponent`, `not_running`, `not_finished`, `resume_failed`. Un mensaje mal formado es un `ProtocolError`: el servidor responderá `error` con código `bad_message` y cortará la conexión si se repite.

## Verificación de partidas completas
`core/replay.py` reproduce una lista de jugadas con sus tiempos sobre un tablero inicial y devuelve el mismo resultado, incluido el puntaje con bono de tiempo, o la posición de la primera jugada ilegal. Sirve para revisar un registro entero y para repetir partidas.

## Lo que este modelo no puede impedir
Un programa que juegue por el usuario (un solucionador) envía jugadas legales y el servidor no puede distinguirlo de una persona. Lo que sí impide es mentir sobre el puntaje, el tiempo o el tablero, y saltarse las reglas.