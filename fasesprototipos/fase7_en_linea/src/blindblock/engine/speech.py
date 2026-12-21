"""Salida de voz mediante el lector de pantalla (NVDA, JAWS o SAPI) con accessible_output2."""


class Speech:
    def __init__(self, enabled=True):
        self.enabled = enabled
        self.backend = None
        self.backend_name = "none"
        self.log = []                      # últimos mensajes, útil para pruebas y depuración
        try:
            import accessible_output2.outputs.auto as auto
            self.backend = auto.Auto()
            first = self.backend.get_first_available_output()
            self.backend_name = type(first).__name__ if first else "none"
        except Exception:
            self.backend = None

    def speak(self, text, interrupt=True):
        if not text:
            return
        self.log.append(text)
        del self.log[:-50]
        if not self.enabled or not self.backend:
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
