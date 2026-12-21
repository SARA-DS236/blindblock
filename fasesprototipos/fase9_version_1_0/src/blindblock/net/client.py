"""Cliente de red: corre en un hilo con su propio bucle asyncio y deja los mensajes en una cola
que la pantalla lee desde el hilo principal con poll(). Nunca bloquea el bucle del juego.

Mensajes sintéticos que genera el propio cliente (además de los del servidor):
  {"t": "connected"}                       la conexión TCP se estableció
  {"t": "closed", "reason": "..."}         la conexión terminó: connect_failed, lost, protocol o closed"""
import asyncio
import queue
import threading

from . import protocol
from .protocol import ProtocolError

CONNECT_TIMEOUT = 5.0
PING_EVERY = 15.0


def parse_address(text, default_port=protocol.DEFAULT_PORT):
    """'192.168.1.5' o '192.168.1.5:7778' -> (host, puerto). Lanza ValueError si no es válida."""
    text = text.strip()
    if not text:
        raise ValueError("dirección vacía")
    host, port = text, default_port
    if text.count(":") == 1:
        host, _, port_text = text.partition(":")
        if not port_text.isdigit() or not 1 <= int(port_text) <= 65535:
            raise ValueError("puerto no válido")
        port = int(port_text)
    elif text.count(":") > 1:
        raise ValueError("dirección no válida")
    if not host or any(c.isspace() for c in host):
        raise ValueError("dirección no válida")
    return host, port


class GameClient:
    def __init__(self):
        self.inbox = queue.Queue()
        self.connected = False
        self.closed = False
        self._loop = None
        self._writer = None
        self._thread = None
        self._stop = None

    # ---------- hilo principal ----------
    def start(self, host, port, name, token=None):
        """Empieza a conectar sin bloquear. El resultado llega por poll() como connected o closed.
        Con 'token' (el secreto que dio el servidor) pide volver a la partida en marcha en vez de entrar a la sala."""
        self._thread = threading.Thread(target=self._run, args=(host, port, name, token),
                                        name="blindblock-client", daemon=True)
        self._thread.start()

    def poll(self):
        out = []
        while True:
            try:
                out.append(self.inbox.get_nowait())
            except queue.Empty:
                return out

    def send(self, message):
        """Envía un mensaje (se puede llamar desde cualquier hilo)."""
        loop = self._loop
        if loop is None or loop.is_closed() or self.closed:
            return False
        try:
            data = protocol.encode(message)
        except ProtocolError:
            return False
        loop.call_soon_threadsafe(self._write, data)
        return True

    def close(self):
        self.closed = True
        loop, stop = self._loop, self._stop
        if loop and stop and not loop.is_closed():
            loop.call_soon_threadsafe(stop.set)
        if self._thread and self._thread is not threading.current_thread():
            self._thread.join(timeout=3.0)

    # ---------- hilo de red ----------
    def _write(self, data):
        if self._writer and not self._writer.is_closing():
            self._writer.write(data)

    def _run(self, host, port, name, token=None):
        try:
            asyncio.run(self._main(host, port, name, token))
        except Exception:                      # noqa: BLE001 - nunca debe matar el juego
            self.inbox.put({"t": "closed", "reason": "lost"})

    async def _main(self, host, port, name, token=None):
        self._loop = asyncio.get_running_loop()
        self._stop = asyncio.Event()
        try:
            reader, self._writer = await asyncio.wait_for(
                asyncio.open_connection(host, port, limit=protocol.MAX_LINE), CONNECT_TIMEOUT)
        except (OSError, asyncio.TimeoutError):
            self.inbox.put({"t": "closed", "reason": "connect_failed"})
            return
        if self.closed:                         # se canceló mientras se conectaba
            self._writer.close()
            self.inbox.put({"t": "closed", "reason": "closed"})
            return
        self.connected = True
        self.inbox.put({"t": "connected"})
        self._write(protocol.encode(protocol.hello(name)))
        if token:
            self._write(protocol.encode(protocol.resume(token)))
        pinger = asyncio.create_task(self._pinger())
        reader_task = asyncio.create_task(self._read(reader))
        stopper = asyncio.create_task(self._stop.wait())
        done, _ = await asyncio.wait({reader_task, stopper}, return_when=asyncio.FIRST_COMPLETED)
        reason = reader_task.result() if reader_task in done else "closed"
        pinger.cancel()
        reader_task.cancel()
        stopper.cancel()
        try:
            self._writer.close()
        except Exception:                      # noqa: BLE001
            pass
        self.connected = False
        self.inbox.put({"t": "closed", "reason": reason})

    async def _read(self, reader):
        try:
            while True:
                line = await reader.readline()
                if not line:
                    return "lost"
                try:
                    self.inbox.put(protocol.decode_server(line))
                except ProtocolError:
                    return "protocol"
        except (ConnectionError, ValueError, asyncio.IncompleteReadError):
            return "lost"

    async def _pinger(self):
        n = 0
        while True:
            await asyncio.sleep(PING_EVERY)
            n += 1
            self._write(protocol.encode({"t": "ping", "n": n}))
