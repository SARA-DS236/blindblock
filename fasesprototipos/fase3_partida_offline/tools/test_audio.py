"""Prueba de audio: genera un tono ogg temporal, lo reproduce con OpenAL y lo anuncia con NVDA."""
import os
import sys
import tempfile
import time

import numpy as np
import soundfile as sf

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "src"))

from blindblock.engine.audio import Audio  # noqa: E402
import accessible_output2.outputs.auto as ao2  # noqa: E402

tmp = tempfile.mkdtemp()
t = np.linspace(0, 0.4, int(44100 * 0.4), endpoint=False)
tone = (0.4 * np.sin(2 * np.pi * 660 * t) * np.linspace(1, 0, t.size)).astype("float32")
sf.write(os.path.join(tmp, "beep.ogg"), tone, 44100, format="OGG", subtype="VORBIS")

audio = Audio(tmp, tmp)
print("OpenAL iniciado")
print("reproduce beep:", audio.play("beep"))
time.sleep(0.6)
print("sonido inexistente (debe ser False):", audio.play("no_existe"))

speaker = ao2.Auto()
print("salida de voz:", type(speaker.get_first_available_output()).__name__)
speaker.speak("Prueba de audio y lector de pantalla correcta")
time.sleep(2)
audio.close()
print("OK")
