# Jugar en línea: cómo conectarse

Estado: las reglas y el protocolo del modo en línea ya están hechos y probados (fase 6). Las pantallas y la conexión de red llegan en la fase 7. Esta guía fija cómo se va a usar, para que todo se construya pensando en pruebas sencillas.

## Idea general
No hace falta montar un servidor aparte para jugar. Hay dos formas, y las dos usan exactamente el mismo protocolo:

1. **Anfitrión desde el propio juego** (lo más simple, para jugar con alguien de casa o por Radmin). En el menú Jugar en línea eliges "Crear sala". El juego abre una sala en tu computadora y NVDA te dice las direcciones a las que se puede conectar el otro jugador. Quien se une elige "Unirse" y escribe esa dirección.
2. **Servidor dedicado** (para un VPS). Un programa aparte, que se ejecuta en el VPS y atiende salas con código. Los jugadores eligen "Unirse" y escriben la dirección del VPS y el código de sala.

## Según dónde estén los dos jugadores
- **Dos copias en la misma computadora** (para probar): el anfitrión crea la sala y el otro se une a la dirección 127.0.0.1 (también llamada localhost).
- **Misma casa, por wifi o cable** (dos computadoras en la misma red): se une a la dirección de red local del anfitrión, que suele empezar con 192.168. El juego la dice al crear la sala. La primera vez, Windows preguntará si permite que el juego reciba conexiones: hay que permitirlo en redes privadas.
- **Radmin VPN**: los dos se conectan a la misma red de Radmin. El anfitrión comparte la dirección de Radmin (suele empezar con 26.), que el juego también muestra. Se usa igual que en la red local. No hace falta abrir puertos.
- **VPS**: se ejecuta el servidor dedicado en el VPS, se abre el puerto TCP 7777 en el cortafuegos del VPS y los jugadores se unen con su dirección y el código de sala.

## Datos prácticos
- Puerto por defecto: 7777 (TCP). Se podrá cambiar.
- La conexión no va cifrada. Solo viajan el nombre elegido y las jugadas.
- El tablero lo elige el anfitrión (el tamaño) y el servidor sortea el hueco; los dos juegan exactamente el mismo tablero y gana quien lo termina primero.
- Las reglas completas y el detalle técnico están en `docs/ONLINE_PROTOCOLO.md`.

## Pendiente para la fase 7
El servidor dedicado y su guía paso a paso para un VPS, la pantalla de crear y unirse, la lista de direcciones del anfitrión, la reconexión y las pruebas con dos instancias reales.