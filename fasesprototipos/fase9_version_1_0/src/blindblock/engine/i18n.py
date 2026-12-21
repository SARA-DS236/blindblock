"""Traducciones sencillas tipo diccionario. Un archivo JSON por idioma en la carpeta locales.
Para agregar un idioma: copiar en.json, traducir los valores y cambiar la clave "_name"."""
import glob
import json
import os

DEFAULT = "en"


class I18n:
    def __init__(self, folder, language=DEFAULT):
        self.folder = folder
        self.tables = {}
        for path in glob.glob(os.path.join(folder, "*.json")):
            code = os.path.splitext(os.path.basename(path))[0]
            with open(path, encoding="utf-8") as f:
                self.tables[code] = json.load(f)
        self.language = DEFAULT
        self.set_language(language)

    def languages(self):
        """Lista de (código, nombre) ordenada por código."""
        return [(code, tbl.get("_name", code)) for code, tbl in sorted(self.tables.items())]

    def set_language(self, code):
        self.language = code if code in self.tables else DEFAULT

    def t(self, key, **params):
        text = self.tables.get(self.language, {}).get(key)
        if text is None:
            text = self.tables.get(DEFAULT, {}).get(key, key)
        try:
            return text.format(**params) if params else text
        except (KeyError, IndexError):
            return text
