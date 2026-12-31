"""Salida de voz mediante el lector de pantalla (NVDA, JAWS y similares) con accessible_output2.
Nunca se usa la voz de Windows (SAPI): sin lector de pantalla el juego no habla y los mensajes se muestran
como subtítulos en pantalla (ver visual.draw_subtitles)."""


def screen_reader_outputs(outputs):
    """Se queda solo con los lectores de pantalla; descarta las voces del sistema como SAPI."""
    return [o for o in outputs if not o.is_system_output()]


class Speech:
    def __init__(self, enabled=True):
        self.enabled = enabled
        self.backend = None
        self.backend_name = "none"
        self.log = []                      # últimos mensajes, útil para pruebas y depuración
        try:
            import accessible_output2.outputs.auto as auto
            self.backend = auto.Auto()
            self.backend.outputs = screen_reader_outputs(self.backend.outputs)
            first = self.backend.get_first_available_output()
            self.backend_name = type(first).__name__ if first else "none"
        except Exception:
            self.backend = None

    @property
    def reader_active(self):
        """True si hay un lector de pantalla funcionando ahora mismo (puede abrirse después del juego)."""
        try:
            return bool(self.backend and self.backend.get_first_available_output())
        except Exception:
            return False

    def speak(self, text, interrupt=True, force=False):
        """force=True habla aunque la voz esté desactivada en Opciones: solo para el aviso de cómo reactivarla."""
        if not text:
            return
        self.log.append(text)
        del self.log[:-50]
        if (not self.enabled and not force) or not self.backend:
            return
        try:
            self.backend.speak(text, interrupt=interrupt)
        except Exception:
            pass

    def silence(self):
        if self.backend and self.enabled:
            try:
                self.backend.silence()
            except Exception:
                pass
