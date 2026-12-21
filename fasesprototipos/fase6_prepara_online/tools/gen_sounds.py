"""Genera los sonidos procedurales que faltan (sin muestras externas) en assets/sounds.
Uso: python tools/gen_sounds.py
Los archivos que ya existen no se sobrescriben, salvo que se pase --force."""
import os
import sys

import numpy as np
import soundfile as sf

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT = os.path.join(ROOT, "assets", "sounds")
SR = 44100
rng = np.random.default_rng(12345)


def t_axis(seconds):
    return np.arange(int(SR * seconds)) / SR


def wood(freq, seconds=0.12, decay=45.0, noise=0.35, sweep=0.0):
    """Golpe de madera: seno que decae rápido, algo de ruido filtrado y una leve caída de tono."""
    t = t_axis(seconds)
    f = freq * (1 - sweep * t / seconds)
    tone = np.sin(2 * np.pi * np.cumsum(f) / SR) + 0.5 * np.sin(2 * np.pi * np.cumsum(f * 2.4) / SR)
    click = rng.standard_normal(t.size)
    click = np.convolve(click, np.ones(6) / 6, mode="same")  # ruido suavizado
    env = np.exp(-decay * t)
    return (tone * 0.7 + click * noise * np.exp(-decay * 3 * t)) * env


def silence(seconds):
    return np.zeros(int(SR * seconds))


def bell(freq, seconds, attack=0.02, decay=5.0):
    """Tono suave tipo campanilla de aviso: ataque corto y caída lenta."""
    t = t_axis(seconds)
    env = np.minimum(t / attack, 1.0) * np.exp(-decay * t)
    return (np.sin(2 * np.pi * freq * t) + 0.25 * np.sin(2 * np.pi * freq * 2 * t)) * env


def beep(freq, seconds):
    t = t_axis(seconds)
    env = np.minimum(t / 0.005, 1.0) * np.minimum((seconds - t) / 0.01, 1.0)
    return np.sin(2 * np.pi * freq * t) * env


def finish(sig, peak=0.85):
    sig = np.asarray(sig, dtype="float64")
    m = np.max(np.abs(sig)) or 1.0
    return (sig / m * peak).astype("float32")


def finish_level(sig, rms_db, peak_db=-6.0):
    """Normaliza por nivel medio (RMS de la parte activa), no por pico, y limita el pico.
    Los efectos del juego rondan -17 a -25 dB de RMS y la música a mitad de volumen queda
    cerca de -23 dB, así que los avisos suaves apuntan a -24 dB para no saturar ni opacarse."""
    sig = np.asarray(sig, dtype="float64")
    active = sig[np.abs(sig) > 0.003]
    rms = np.sqrt(np.mean(active ** 2)) if active.size else 1.0
    out = sig * (10 ** (rms_db / 20) / rms)
    limit = 10 ** (peak_db / 20)
    peak = np.max(np.abs(out)) or 1.0
    if peak > limit:
        out *= limit / peak
    return out.astype("float32")


def click(freq, seconds=0.045):
    """Clic de reloj: transitorio corto de ruido más un tono seco que se apaga enseguida."""
    t = t_axis(seconds)
    noise = rng.standard_normal(t.size)
    noise = np.convolve(noise, np.ones(3) / 3, mode="same")
    tone = np.sin(2 * np.pi * freq * t)
    return (0.6 * noise * np.exp(-180 * t) + tone * np.exp(-110 * t))


def small_bell(freq, seconds=1.0):
    """Campanita: parciales no armónicos que decaen a distinta velocidad."""
    t = t_axis(seconds)
    env_attack = np.minimum(t / 0.004, 1.0)
    parts = [(1.0, 1.0, 4.0), (2.76, 0.45, 6.5), (5.4, 0.22, 9.0), (8.9, 0.08, 14.0)]
    sig = sum(a * np.sin(2 * np.pi * freq * r * t) * np.exp(-d * t) for r, a, d in parts)
    return sig * env_attack


def soft_note(freq, seconds, decay):
    """Nota pura (solo seno) con ataque suave, para el aviso tipo cabina de avión."""
    t = t_axis(seconds)
    env = np.minimum(t / 0.02, 1.0) * np.exp(-decay * t) * np.minimum((seconds - t) / 0.05, 1.0)
    return np.sin(2 * np.pi * freq * t) * env


SOUNDS = {
    # Menús: madera, fuerte y corta, a juego con el resto de sonidos del juego.
    "menumove": lambda: finish(wood(950, 0.09, decay=55)),
    "menuselect": lambda: finish(np.concatenate([wood(700, 0.07, decay=60), wood(1050, 0.12, decay=45)])),
    "menuback": lambda: finish(wood(520, 0.14, decay=40, sweep=0.25)),
    # Cuenta regresiva: tres golpes de madera iguales y al final una campanita larga.
    # Ayuda rápida: clic de madera discreto al pasar de sección.
    "helpnext": lambda: finish_level(wood(1250, 0.06, decay=75, noise=0.25), -24, -8),
    "countdown": lambda: finish_level(wood(1350, 0.12, decay=34, noise=0.3), -17, -1.5),
    "countdowngo": lambda: finish_level(small_bell(1318.5), -25, -9),
    # Aviso de avance del rival: Do y La (C5 y A4), como el aviso de cabina de un avión.
    "rivalprogress": lambda: finish_level(
        np.concatenate([soft_note(523.25, 0.40, 3.0), soft_note(440.0, 0.80, 2.5)]), -25, -10),
}


def main():
    force = "--force" in sys.argv
    os.makedirs(OUT, exist_ok=True)
    for name, make in SOUNDS.items():
        path = os.path.join(OUT, name + ".ogg")
        if os.path.exists(path) and not force:
            print("ya existe:", name)
            continue
        sf.write(path, make(), SR, format="OGG", subtype="VORBIS")
        print("generado:", name)


if __name__ == "__main__":
    main()
