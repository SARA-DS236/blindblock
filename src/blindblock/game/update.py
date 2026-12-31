"""Pantalla "Buscar actualizaciones": busca, pregunta, descarga con avisos de progreso, verifica y relanza con
Actualizador.exe. Todo lo lento se hace en un hilo; la pantalla solo lee el resultado en cada cuadro."""
import threading

from .. import __version__
from ..engine import paths, updater
from ..engine.menu import Item, Menu
from ..engine.updater import UpdateError


class UpdateScreen(Menu):
    music = "menu"
    show_back = False                       # los botones ya incluyen Volver o Cancelar según el momento

    def __init__(self, current=__version__, check=None, download=None, extract=None, launch=None,
                 install_root=None, frozen=None, writable=None):
        super().__init__(lambda: self.tr("update.title"), [])
        self.version = current
        self.check = check or updater.check_latest
        self.download = download or updater.download
        self.extract = extract or updater.extract
        self.launch = launch or updater.launch_helper
        self.install_root = install_root
        self.frozen = updater.can_update() if frozen is None else frozen
        self.writable = writable or updater.can_write
        self.state = "checking"
        self.info = None
        self.progress = (0, 1)
        self.last_percent = 0
        self.cancel = threading.Event()
        self._result = None                 # lo que dejó el hilo: ("info", UpdateInfo|None) ("error", código) ("zip", ruta)...
        self._thread = None
        self._set_items()

    # ---------- estado y botones ----------
    def _set_items(self):
        t = self.tr
        if self.state in ("checking", "downloading"):
            items = [Item(lambda: self.tr("update.cancel"), lambda app: self._cancel(app))]
        elif self.state == "installing":
            items = [Item(lambda: self.tr("update.installing_item"))]
        elif self.state == "found":
            items = [Item(lambda: self.tr("update.install"), self._install),
                     Item(lambda: self.tr("update.not_now"), lambda app: self._leave(app))]
        elif self.state == "error":
            items = [Item(lambda: self.tr("update.retry"), self._retry),
                     Item(lambda: self.tr("common.back"), lambda app: self._leave(app))]
        else:                                # uptodate, manual
            items = [Item(lambda: self.tr("common.back"), lambda app: self._leave(app))]
        self.items, self.index = items, 0

    def _enter_state(self, app, state, message=None, **params):
        self.state = state
        self._set_items()
        if message:
            app.say(app.t(message, **params))

    def mouse_buttons(self, app):
        return [(app.t("btn.help"), lambda: app.press("f1", ctrl=True))]

    # ---------- ciclo de vida ----------
    def on_enter(self, app):
        self.app = app
        self._start_check(app)

    def on_resume(self, app):
        pass                                # al volver de la ayuda no se repite todo

    def _run_thread(self, work):
        def runner():
            try:
                self._result = work()
            except UpdateError as e:
                self._result = ("error", e.code)
            except Exception as e:           # noqa: BLE001  cualquier fallo inesperado se dice, no cierra el juego
                self._result = ("error", "other:" + str(e))
        self._thread = threading.Thread(target=runner, daemon=True)
        self._thread.start()

    def _start_check(self, app):
        self.state = "checking"
        self._set_items()
        app.say(app.t("update.checking"))
        self._run_thread(lambda: ("info", self.check(self.version)))

    def _retry(self, app):
        self._start_check(app)

    def _leave(self, app):
        app.play("menu_back")
        app.pop()

    def _cancel(self, app):
        if self.state == "downloading":
            self.cancel.set()
            app.say(app.t("update.cancelling"))
        else:                                # buscando: se abandona; el hilo termina solo y nadie lee su resultado
            self._leave(app)

    def on_escape(self, app):
        if self.state == "installing":
            app.play("invalid")              # a estas alturas ya no se puede cancelar
        elif self.state == "downloading":
            self._cancel(app)
        else:
            self._leave(app)

    # ---------- instalar ----------
    def _install(self, app):
        root = self.install_root or paths.app_root()
        if not self.writable(root):
            self._enter_state(app, "error", "update.err.write")
            return
        self.cancel.clear()
        self.progress, self.last_percent = (0, self.info.size), 0
        self._enter_state(app, "downloading", "update.download_started", v=updater.short_version(self.info.version))

        def work():
            zip_path = self.download(self.info, updater.download_dir(root), progress=self._on_progress,
                                     cancel=self.cancel.is_set)
            return ("downloaded", zip_path)
        self._run_thread(work)

    def _on_progress(self, done, total):
        self.progress = (done, total)

    # ---------- cada cuadro ----------
    def update(self, app):
        if self.state == "downloading":
            done, total = self.progress
            percent = int(done * 100 / total) if total else 0
            bucket = percent // 10 * 10
            if bucket > self.last_percent and percent < 100:
                self.last_percent = bucket
                app.say(app.t("update.downloading", p=bucket), interrupt=False)
        result, self._result = self._result, None
        if result is None:
            return
        kind = result[0]
        if kind == "info":
            self._on_info(app, result[1])
        elif kind == "downloaded":
            self._on_downloaded(app, result[1])
        elif kind == "extracted":
            self._on_extracted(app)
        elif kind == "error":
            self._on_error(app, result[1])

    def _on_info(self, app, info):
        if info is None:
            self._enter_state(app, "uptodate", "update.uptodate", v=updater.short_version(self.version))
            return
        self.info = info
        if not self.frozen:
            self._enter_state(app, "manual", "update.found_manual", v=updater.short_version(info.version))
        else:
            self._enter_state(app, "found", "update.found", v=updater.short_version(info.version),
                              mb=max(1, round(info.size / 1048576)))

    def _on_downloaded(self, app, zip_path):
        app.play("save_ok")
        self.state = "installing"
        self._set_items()
        app.say(app.t("update.verified"))
        root = self.install_root or paths.app_root()
        self._run_thread(lambda: ("extracted", self.extract(zip_path, updater.staging_dir(root))))

    def _on_extracted(self, app):
        root = self.install_root or paths.app_root()
        try:
            self.launch(root, self.info.version)
        except UpdateError as e:
            self._on_error(app, e.code)
            return
        app.say(app.t("update.installing"))
        app.shutdown_in(2.5)                 # se alcanza a oír el aviso y el juego se cierra para que lo reemplacen

    def _on_error(self, app, code):
        if code == "cancelled":
            app.say(app.t("update.cancelled"))
            self._leave(app)
            return
        app.play("invalid")
        key = code.split(":", 1)[0]
        text_key = f"update.err.{key}"
        if app.t(text_key) == text_key:
            text_key = "update.err.other"
        self._enter_state(app, "error", text_key)
