# Jugar en línea: cómo conectarse

Estado: el modo en línea está completo, con reconexión incluida.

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

## Jugar con alguien que está en otra casa
"Como localhost" solo existe dentro de una misma computadora: la dirección 127.0.0.1 siempre apunta a la propia máquina. Dos casas distintas necesitan una dirección por la que se puedan ver. Hay tres caminos:
1. **Radmin VPN (el recomendado).** Los dos instalan Radmin VPN, uno crea una red y el otro entra con su nombre y contraseña. Cada uno recibe una dirección que empieza con 26. y es como estar en la misma red local. No hay que tocar el router. Quien crea la sala en el juego elige, en el asistente, **permitir en todas las redes**, porque Radmin usa a la vez la red privada y la pública; si ya eligió "redes privadas" y no conecta, puede repetirlo desde Jugar en línea, Permiso de red.
2. **Otra VPN de redes virtuales** (por ejemplo ZeroTier o Tailscale): funciona igual, con la dirección que esa VPN asigne. El juego las muestra al crear la sala si reconoce su rango.
3. **Abrir el puerto en el router** (reenvío del puerto TCP 7777 hacia la computadora que crea la sala) y que el otro use la dirección pública. No lo recomiendo: expone el puerto a todo internet, exige entrar al router y muchos proveedores no dan una dirección pública propia.

El permiso del cortafuegos de Windows solo concierne a la computadora que **crea** la sala. Quien se une no necesita nada, porque las conexiones salientes ya están permitidas.

### Cómo comprobar que se ven (para quien sabe de informática)
Con la sala ya creada y abierta, la otra persona puede ejecutar en PowerShell, cambiando la dirección por la que dice el juego:

    Test-NetConnection -ComputerName 26.x.x.x -Port 7777

Si dice `TcpTestSucceeded : True`, la conexión llega y el juego debería poder unirse. Si dice `False`, el problema es de red o de permisos (Radmin no conectado, regla del cortafuegos, red marcada como pública o un antivirus de otra marca), no del juego. Un `ping` puede fallar aunque el juego funcione, porque Windows bloquea ese tipo de mensaje por defecto.

## El permiso del cortafuegos de Windows
Para que otra computadora pueda conectarse a la tuya, Windows debe permitirlo. La primera vez que creas una sala, el juego te lo explica con un asistente (como hace TeamTalk):
1. Te dice para qué sirve: una regla que permite a Blindblock **recibir conexiones en el puerto 7777**, solo para este programa.
2. Puedes elegir permitirlo solo en redes privadas (lo recomendado), en todas las redes (recomendado si juegan por Radmin, que usa ambas), dejarlo para después o no volver a preguntar.
3. Si aceptas, Windows muestra su aviso de permiso de administrador y la regla se crea en segundo plano. No tienes que tocar nada más.
4. Puedes quitar la regla cuando quieras desde "Jugar en línea", "Permiso de red".

Quien solo se une a una sala no necesita este permiso.

## Antivirus o cortafuegos de otra marca
El asistente solo configura el cortafuegos de Windows. Si tienes un antivirus o cortafuegos de otra marca (Norton, McAfee, Kaspersky, Avast, AVG, Bitdefender, ESET y otros), puede bloquear la conexión aunque Windows la permita. Puede pasar tanto a quien **crea** la sala (nadie logra unirse) como a quien **se une** (no logra conectar). Si todo lo demás está bien y aun así no conecta, revisa esto primero.

Qué hacer, de preferencia en este orden:
1. **Añadir excepciones** en ese programa: permitir `Blindblock.exe` y, si juegan por Radmin, tratar la red de Radmin VPN como red de confianza. Es lo mejor, porque el resto de la protección sigue activa.
2. **Desactivarlo temporalmente**, solo mientras juegan, y volver a activarlo al terminar. Hazlo solo si confías en las personas de tu red de Radmin.

El juego avisa por sí mismo: al crear una sala, y cuando falla una conexión, dice si detecta uno de estos programas en marcha. No toca nada de ellos; solo te lo dice.

## Varias salas a la vez
Cada sala vive en la computadora de quien la crea, así que cuatro personas en la misma red de Radmin pueden jugar dos partidas al mismo tiempo: dos de ellas crean una sala cada una, y cada rival se une escribiendo la dirección de su anfitrión. No hace falta ponerle nombre a la sala, porque la dirección ya la identifica. Cada sala es de dos jugadores: una tercera persona que escriba esa dirección recibe "La sala está llena". Una misma computadora no puede abrir dos salas a la vez.

## Cómo es una partida
- Quien crea la sala elige el tamaño. Cuando entra el otro jugador aparece el botón de listo.
- Cuando los dos están listos, hay una cuenta regresiva de tres tiempos y una campanita, y los dos reciben exactamente el mismo tablero.
- Gana quien deja una pieza primero. Al ganar uno, el tablero del otro se cierra. Rendirte, salir o quedarte con un tablero muerto da la victoria al rival.
- Si **se corta la conexión** en plena carrera (por ejemplo, el wifi), no se pierde al instante: el juego lo dice, intenta reconectar solo cada dos segundos y tienes unos 55 segundos para volver. Mientras tanto tu rival sigue jugando y se entera de que perdiste la conexión; tu tiempo no se detiene. Si vuelves, sigues donde estabas. Si el rival termina antes, gana; si no vuelves a tiempo, pierdes. Con Escape dejas de intentarlo y sales. Si quien se cae es quien creó la sala y cierra el juego, no hay a dónde volver.
- Al terminar se puede pedir la revancha sin volver a conectarse.
- En línea no hay pausa, ni guardar, ni cargar.

## Datos prácticos
- La conexión no va cifrada. Solo viajan el nombre elegido y las jugadas.
- Las reglas completas y el detalle técnico están en `docs/ONLINE_PROTOCOLO.md`.