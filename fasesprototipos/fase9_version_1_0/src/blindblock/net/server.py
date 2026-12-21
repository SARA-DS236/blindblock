"""Servidor de una sala 1 contra 1 sobre TCP (asyncio, solo biblioteca estándar).

Lo usa el propio juego cuando alguien crea una sala: arranca el servidor en un hilo aparte y se
conecta a él como cualquier otro jugador, así el anfitrión y el invitado usan el mismo camino.
También se puede ejecutar suelto: python -m blindblock.net.server --port 7777 --difficulty beginner"""
import asyncio
import threading
import time
import uuid

from . import protocol
from .match import ALL, Match, MatchError
from .protocol import ProtocolError

IDLE_TIMEOUT = 60.0         # sin recibir nada (ni los pings del cliente) durante este tiempo, se corta
MAX_CONNECTIONS = 4         # dos jugadores y un par de intentos de más: el resto se rechaza
MAX_BAD_MESSAGES = 3
TICK = 0.05


class Connection:
    def __init__(self, writer):
        self.id = uuid.uuid4().hex[:8]
        self.writer = writer
        self.name = None
        self.in_match = False
        self.bad = 0


class GameServer:
    def __init__(self, difficulty="beginner", port=protocol.DEFAULT_PORT, bind="0.0.0.0",
                 clock=time.monotonic, avoid=(), board_rows=None, idle_timeout=IDLE_TIMEOUT):
        self.bind = bind
        self.port = port
        self.idle_timeout = idle_timeout
        self.match = Match(difficulty, clock=clock, avoid=avoid, board_rows=board_rows)
        self.connections = {}
        self.error = None
        self._thread = None
        self._loop = None
        self._stop = None
        self._started = threading.Event()

    # ---------- ciclo de vida (se llama desde otro hilo) ----------
    def start(self, timeout=5.0):
        """Arranca el servidor en un hilo. Lanza OSError si el puerto no se puede abrir."""
        self._thread = threading.Thread(target=self._run, name="blindblock-server", daemon=True)
        self._thread.start()
        if not self._started.wait(timeout):
            raise OSError("el servidor no arrancó a tiempo")
        if self.error:
            raise self.error

    def stop(self):
        loop, stop = self._loop, self._stop
        if loop and stop and not loop.is_closed():
            loop.call_soon_threadsafe(stop.set)
        if self._thread:
            self._thread.join(timeout=3.0)

    def _run(self):
        try:
            asyncio.run(self._serve())
        except Exception as e:                  # noqa: BLE001 - se devuelve a quien llamó a start()
            self.error = self.error or e
        finally:
            self._started.set()

    async def _serve(self):
        self._loop = asyncio.get_running_loop()
        self._stop = asyncio.Event()
        try:
            server = await asyncio.start_server(self._handle, self.bind, self.port, limit=protocol.MAX_LINE)
        except OSError as e:
            self.error = e
            return
        self.port = server.sockets[0].getsockname()[1]      # útil si se pidió el puerto 0
        ticker = asyncio.create_task(self._ticker())
        self._started.set()
        await self._stop.wait()
        ticker.cancel()
        server.close()
        for conn in list(self.connections.values()):
            conn.writer.close()
        await server.wait_closed()

    async def _ticker(self):
        while True:
            await asyncio.sleep(TICK)
            self.match.tick()
            self._flush()

    # ---------- conexiones ----------
    async def _handle(self, reader, writer):
        conn = Connection(writer)
        if len(self.connections) >= MAX_CONNECTIONS:
            self._send(conn, {"t": "error", "code": "busy", "msg": "demasiadas conexiones"})
            writer.close()
            return
        self.connections[conn.id] = conn
        try:
            while True:
                line = await asyncio.wait_for(reader.readline(), timeout=self.idle_timeout)
                if not line:
                    break
                try:
                    message = protocol.decode_client(line)
                except ProtocolError as e:
                    conn.bad += 1
                    self._send(conn, {"t": "error", "code": "bad_message", "msg": str(e)})
                    if conn.bad >= MAX_BAD_MESSAGES:
                        break
                    continue
                self._dispatch(conn, message)
                self._flush()
        except (asyncio.TimeoutError, ConnectionError, asyncio.IncompleteReadError, ValueError):
            pass
        finally:
            self._drop(conn)

    def _drop(self, conn):
        current = self.connections.get(conn.id) is conn      # una conexión reemplazada al reconectar ya no cuenta
        if current:
            del self.connections[conn.id]
        if conn.in_match and current:
            conn.in_match = False
            self.match.disconnect(conn.id)                   # en plena carrera se espera a que vuelva
            self._flush()
        try:
            conn.writer.close()
        except Exception:                      # noqa: BLE001
            pass

    # ---------- mensajes ----------
    def _send(self, conn, message):
        try:
            conn.writer.write(protocol.encode(message))
        except (ProtocolError, ConnectionError, RuntimeError):
            pass

    def _flush(self):
        for target, message in self.match.drain():
            recipients = ([c for c in self.connections.values() if c.in_match] if target == ALL
                          else [c for c in [self.connections.get(target)] if c])
            for conn in recipients:
                self._send(conn, message)

    def _dispatch(self, conn, m):
        kind = m["t"]
        try:
            if kind == "hello":
                if conn.name is not None:
                    raise MatchError("already_hello")
                conn.name = m["name"]
                self._send(conn, {"t": "welcome", "v": protocol.PROTOCOL_VERSION, "id": conn.id})
            elif kind == "ping":
                self._send(conn, {"t": "pong", "n": m["n"]})
            elif conn.name is None:
                raise MatchError("no_hello", "primero hay que enviar hello")
            elif kind in ("create", "join"):
                self._enter(conn, m)
            elif kind == "resume":
                self._resume(conn, m)
            elif not conn.in_match:
                raise MatchError("not_in_room")
            elif kind == "setdiff":
                self.match.set_difficulty(conn.id, m["difficulty"])
            elif kind == "ready":
                self.match.set_ready(conn.id, m["ready"])
            elif kind == "move":
                self.match.move(conn.id, m)
            elif kind == "sync":
                self.match.sync(conn.id)
            elif kind == "surrender":
                self.match.surrender(conn.id)
            elif kind == "rematch":
                self.match.rematch(conn.id)
            elif kind == "leave":
                self.match.leave(conn.id)
                conn.in_match = False
        except MatchError as e:
            self._send(conn, {"t": "error", "code": e.code, "msg": e.msg})

    def _resume(self, conn, m):
        if conn.in_match:
            raise MatchError("already_in")
        pid = self.match.resume(m["token"])                  # lanza resume_failed si no corresponde
        old = self.connections.pop(pid, None)                # la conexión vieja puede seguir "viva" a medias
        if old is not None and old is not conn:
            old.in_match = False
            try:
                old.writer.close()
            except Exception:                                # noqa: BLE001
                pass
        self.connections.pop(conn.id, None)
        conn.id = pid
        self.connections[pid] = conn
        conn.in_match = True

    def _enter(self, conn, m):
        if conn.in_match:
            raise MatchError("already_in")
        if m["t"] == "create":
            if self.match.players:
                raise MatchError("room_exists")
            self.match.difficulty = m["difficulty"]
        self.match.join(conn.id, conn.name)
        conn.in_match = True


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Servidor de una sala de Blindblock")
    parser.add_argument("--port", type=int, default=protocol.DEFAULT_PORT)
    parser.add_argument("--difficulty", default="beginner", choices=protocol.DIFFICULTIES)
    parser.add_argument("--bind", default="0.0.0.0")
    args = parser.parse_args()
    server = GameServer(args.difficulty, args.port, args.bind)
    server.start()
    print(f"Sala de Blindblock escuchando en {args.bind}:{server.port}. Ctrl+C para cerrar.")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        server.stop()


if __name__ == "__main__":
    main()
