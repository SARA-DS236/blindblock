"""Exporta la ayuda rápida a archivos de texto para editarla, y la vuelve a meter en el juego.

  python tools/ayuda_texto.py exportar    crea textos_para_editar/AYUDA_RAPIDA_es.txt y _en.txt, y copias en texto
                                          del README (README_en.txt) y del LEEME (LEEME_es.txt)
  python tools/ayuda_texto.py importar    lee esas ayudas y actualiza locales/es.json y locales/en.json; y devuelve
                                          README_en.txt y LEEME_es.txt a README.md y LEEME.md

Para no pisar tu trabajo: exportar no sobrescribe un archivo que tú editaste después de la última exportación
(lo avisa), e importar solo devuelve el README o el LEEME si la copia en texto es más nueva que el original.

Formato del archivo: una línea con la etiqueta entre corchetes y debajo el texto (puede ocupar varias líneas;
se unen en una sola). Las etiquetas no se cambian: [titulo] [1] ... [9] [fin] [salir].
Antes de importar se comprueba que estén todas y que ninguna esté vacía; si algo falla no se cambia nada."""
import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
FOLDER = os.path.join(ROOT, "textos_para_editar")
LABELS = [("titulo", "help.title")] + [(str(n), f"help.{n}") for n in range(1, 10)] + \
         [("fin", "help.end"), ("salir", "help.exit")]
HINT = {"titulo": "Se lee al abrir la ayuda.", "fin": "Se lee al terminar la última sección.",
        "salir": "Se lee al cerrar la ayuda con Escape."}


def _paths(lang):
    return os.path.join(ROOT, "locales", f"{lang}.json"), os.path.join(FOLDER, f"AYUDA_RAPIDA_{lang}.txt")


# Documentos completos: (original en la raíz, copia en texto para editar). El .md se ve como código, el .txt no.
DOCS = [("README.md", "README_en.txt"), ("LEEME.md", "LEEME_es.txt")]


def _copiar_docs_para_editar():
    for original, copia in DOCS:
        src, dst = os.path.join(ROOT, original), os.path.join(FOLDER, copia)
        if os.path.exists(dst) and os.path.getmtime(dst) > os.path.getmtime(src):
            print(f"Sin tocar: {copia} (lo editaste después de la última exportación; usa importar para devolverlo).")
            continue
        with open(src, encoding="utf-8", newline="") as f:
            text = f.read().replace("\r\n", "\n")
        with open(dst, "w", encoding="utf-8", newline="\r\n") as f:
            f.write(text)
        print("Creado:", dst)


def _devolver_docs():
    for original, copia in DOCS:
        src, dst = os.path.join(FOLDER, copia), os.path.join(ROOT, original)
        if not os.path.exists(src):
            continue
        if os.path.getmtime(src) <= os.path.getmtime(dst):
            print(f"{original}: sin cambios que devolver (el original es igual o más nuevo que {copia}).")
            continue
        with open(src, encoding="utf-8-sig", newline="") as f:
            text = f.read().replace("\r\n", "\n")
        with open(dst, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        print(f"{original}: actualizado desde {copia}")


def exportar():
    os.makedirs(FOLDER, exist_ok=True)
    _copiar_docs_para_editar()
    for lang in ("es", "en"):
        json_path, txt_path = _paths(lang)
        if os.path.exists(txt_path) and os.path.getmtime(txt_path) > os.path.getmtime(json_path):
            print(f"Sin tocar: {os.path.basename(txt_path)} (lo editaste después de la última importación; usa importar).")
            continue
        with open(json_path, encoding="utf-8") as f:
            data = json.load(f)
        lines = ["AYUDA RAPIDA (" + lang + "). Edita solo el texto de debajo de cada etiqueta. No cambies las etiquetas.",
                 "Cada texto lo lee el lector de pantalla tal cual: evita simbolos raros y abreviaturas.", ""]
        for label, key in LABELS:
            lines.append(f"[{label}]")
            lines.append(data[key])
            lines.append("")
        with open(txt_path, "w", encoding="utf-8", newline="\r\n") as f:
            f.write("\n".join(lines))
        print("Creado:", txt_path)


def _leer(txt_path):
    found, current = {}, None
    with open(txt_path, encoding="utf-8-sig") as f:
        for raw in f:
            line = raw.strip()
            if line.startswith("[") and line.endswith("]") and line[1:-1] in dict(LABELS):
                current = line[1:-1]
                found[current] = []
            elif current is not None and line:
                found[current].append(line)
    return {label: " ".join(parts) for label, parts in found.items()}


def importar():
    pending = {}
    for lang in ("es", "en"):
        json_path, txt_path = _paths(lang)
        if not os.path.exists(txt_path):
            sys.exit(f"Falta {txt_path}. Ejecuta primero: python tools/ayuda_texto.py exportar")
        texts = _leer(txt_path)
        problems = [f"[{label}]" for label, _ in LABELS if not texts.get(label)]
        if problems:
            sys.exit(f"{os.path.basename(txt_path)}: faltan o estan vacias estas etiquetas: {', '.join(problems)}. No se cambio nada.")
        pending[lang] = texts
    for lang, texts in pending.items():
        json_path, _ = _paths(lang)
        with open(json_path, encoding="utf-8") as f:
            data = json.load(f)
        changed = 0
        for label, key in LABELS:
            if data[key] != texts[label]:
                data[key] = texts[label]
                changed += 1
        with open(json_path, "w", encoding="utf-8", newline="\n") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write("\n")
        print(f"{lang}: {changed} texto(s) actualizado(s)")
    _devolver_docs()


if __name__ == "__main__":
    action = sys.argv[1] if len(sys.argv) > 1 else ""
    if action == "exportar":
        exportar()
    elif action == "importar":
        importar()
    else:
        sys.exit(__doc__)
