# Jugar en línea: cómo conectarse

Estado: las reglas y el protocolo (fase 6) y la conexión de red con sus pantallas (fase 7) ya están hechos.

## Idea general
No hace falta montar ningún servidor aparte. **Uno de los dos jugadores aloja la sala desde el propio juego**, y el otro se une escribiendo su dirección. No se planea un modo con servidor en internet (VPS): el juego está pensado para jugar con alguien de casa o por una red privada como Radmin.

En el menú principal, "Jugar en línea" tiene:
- **Crear sala:** eliges el tamaño del tablero, y el juego abre la sala en tu computadora. NVDA te dice las direcciones a las que puede conectarse el otro jugador.
- **Unirse a una sala:** escribes la dirección que te dio quien creó la sala.
- **Permiso de red:** el asistente del cortafuegos (ver abajo).

## Según dónde estén los dos jugadores
- **Dos copias en la misma computadora** (para probar): quien se une escribe 127.0.0.1 (localhost).
- **Misma casa, por wifi o cable:** quien se une escribe la dirección de red local de quien creó la sala, que suele empezar con 192.168. El juego la dice al crear la sala.
- **Radmin VPN:** los dos están en la misma red de Radmin. Quien se une escribe la dirección de Radmin de quien creó la sala, que suele empezar con 26. y que el juego también dice.
- El puerto es el 7777. Si hace falta otro, se escribe después de la dirección, por ejemplo 192.168.1.20:7778.

## El permiso del cortafuegos de Windows
Para que otra computadora pueda conectarse a la tuya, Windows debe permitirlo. La primera vez que creas una sala, el juego te lo explica con un asistente (como hace TeamTalk):
1. Te dice para qué sirve: una regla que permite a Blindblock **recibir conexiones en el puerto 7777**, solo para este programa.
2. Puedes elegir permitirlo solo en redes privadas (lo recomendado), en todas las redes (hace falta si Windows considera pública la red de Radmin), dejarlo para después o no volver a preguntar.
3. Si aceptas, Windows muestra su aviso de permiso de administrador y la regla se crea en segundo plano. No tienes que tocar nada más.
4. Puedes quitar la regla cuando quieras desde "Jugar en línea", "Permiso de red".

Quien solo se une a una sala no necesita este permiso.

## Cómo es una partida
- Quien crea la sala elige el tamaño. Cuando entra el otro jugador aparece el botón de listo.
- Cuando los dos están listos, hay una cuenta regresiva de tres tiempos y una campanita, y los dos reciben exactamente el mismo tablero.
- Gana quien deja una pieza primero. Al ganar uno, el tablero del otro se cierra. Rendirse, perder la conexión o quedarte con un tablero muerto da la victoria al rival.
- Al terminar se puede pedir la revancha sin volver a conectarse.
- En línea no hay pausa, ni guardar, ni cargar.

## Datos prácticos
- La conexión no va cifrada. Solo viajan el nombre elegido y las jugadas.
- Las reglas completas y el detalle técnico están en `docs/ONLINE_PROTOCOLO.md`.