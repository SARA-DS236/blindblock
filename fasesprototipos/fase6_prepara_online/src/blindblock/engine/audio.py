"""Audio de alto nivel: efectos con pool de fuentes y música por streaming."""
import os

import numpy as np
import soundfile as sf

from .openal import OpenAL, AL_PAUSED
from .sounds import EVENTS, GAIN, MUSIC

BLOCK_FRAMES = 32768
STREAM_BUFFERS = 4


def _find(folders, name):
    for folder in folders:
        for ext in (".ogg", ".wav"):
            p = os.path.join(folder, name + ext)
            if os.path.exists(p):
                return p
    return None


class MusicStream:
    """Una pista de música decodificada por bloques y puesta en cola en OpenAL."""

    def __init__(self, al: OpenAL, path, volume, loop=True):
        self.al = al
        self.file = sf.SoundFile(path)
        self.rate = self.file.samplerate
        self.channels = 1 if self.file.channels == 1 else 2
        self.loop = loop
        self.src = al.create_source()
        al.set_gain(self.src, volume)
        self.buffers = [al.gen_buffer() for _ in range(STREAM_BUFFERS)]
        self.paused = False
        self.started = False
        self.finished = False

    def _next_block(self):
        data = self.file.read(BLOCK_FRAMES, dtype="int16", always_2d=True)
        if len(data) == 0 and self.loop:
            self.file.seek(0)
            data = self.file.read(BLOCK_FRAMES, dtype="int16", always_2d=True)
        if len(data) == 0:
            return None
        return np.ascontiguousarray(data[:, : self.channels]).tobytes()

    def _fill(self, buf):
        pcm = self._next_block()
        if pcm is None:
            return False
        self.al.buffer_data(buf, pcm, self.channels, self.rate)
        self.al.queue(self.src, buf)
        return True

    def start(self):
        self.file.seek(0)
        self.finished = False
        for buf in self.buffers:
            if not self._fill(buf):
                break
        self.al.play(self.src)
        self.started, self.paused = True, False

    def update(self):
        if not self.started or self.paused:
            return
        for _ in range(self.al.processed(self.src)):
            buf = self.al.unqueue(self.src)
            if not self._fill(buf):
                self.finished = True
        if self.al.queued(self.src) > 0 and not self.al.is_playing(self.src):
            self.al.play(self.src)  # recuperarse de un corte de audio
        if self.finished and self.al.queued(self.src) == 0:
            self.started = False

    def pause(self):
        if self.started and not self.paused:
            self.al.pause(self.src)
            self.paused = True

    def resume(self):
        if self.started and self.paused:
            self.al.play(self.src)
            self.paused = False

    def stop(self):
        self.al.stop(self.src)
        while self.al.queued(self.src) > 0:
            self.al.unqueue(self.src)
        self.started, self.paused = False, False

    def set_volume(self, v):
        self.al.set_gain(self.src, v)

    def close(self):
        self.stop()
        self.al.delete_source(self.src)
        for b in self.buffers:
            self.al.delete_buffer(b)
        self.file.close()


class Audio:
    def __init__(self, sounds_dir, music_dir=None, effects_volume=1.0, music_volume=0.5, pool_size=24):
        self.al = OpenAL()
        self.sound_dirs = [sounds_dir]
        music_dirs = music_dir if isinstance(music_dir, (list, tuple)) else [music_dir or sounds_dir]
        self.music_dirs = list(music_dirs) + [sounds_dir]
        self.effects_volume = effects_volume
        self.music_volume = music_volume
        self.buffers = {}
        self.pool = [self.al.create_source() for _ in range(pool_size)]
        for src in self.pool:
            self.al.set_max_gain(src, 4.0)
        self.last_source = {}
        self.streams = {}

    # ---------- efectos ----------
    def _load(self, path):
        data, rate = sf.read(path, dtype="int16", always_2d=True)
        channels = 1 if data.shape[1] == 1 else 2
        return self.al.create_buffer(np.ascontiguousarray(data[:, :channels]).tobytes(), channels, rate)

    def play(self, name, volume=1.0):
        """Reproduce un efecto por nombre de archivo. Devuelve False si no existe o no hay fuente libre."""
        if name not in self.buffers:
            path = _find(self.sound_dirs, name)
            self.buffers[name] = self._load(path) if path else None
        buf = self.buffers[name]
        if buf is None:
            return False
        for src in self.pool:
            if not self.al.is_playing(src):
                self.al.set_buffer(src, buf)
                self.al.set_loop(src, False)
                self.al.set_gain(src, volume * self.effects_volume)
                self.al.play(src)
                self.last_source[name] = src
                return True
        return False

    def play_event(self, event, volume=1.0):
        name = EVENTS.get(event)
        return self.play(name, volume * GAIN.get(event, 1.0)) if name else False

    def stop_event(self, event):
        name = EVENTS.get(event)
        src = self.last_source.get(name)
        if src is not None and self.al.is_playing(src) and self.al.queued(src) == 0:
            self.al.stop(src)

    def stop_effects(self):
        for src in self.pool:
            self.al.stop(src)

    def duration(self, event):
        """Duración en segundos del sonido de un evento, o 0.0 si no existe."""
        name = EVENTS.get(event, event)
        path = _find(self.sound_dirs, name)
        return sf.info(path).duration if path else 0.0

    def event_exists(self, event):
        name = EVENTS.get(event)
        return bool(name and _find(self.sound_dirs, name))

    def set_effects_volume(self, v):
        self.effects_volume = max(0.0, min(1.0, v))

    # ---------- música ----------
    def play_music(self, track, restart=True):
        """track: clave de sounds.MUSIC. Con restart=False no reinicia si ya está sonando."""
        stream = self.streams.get(track)
        if stream and not restart and stream.started and not stream.paused:
            return True
        if stream:
            stream.close()
        path = _find(self.music_dirs, MUSIC.get(track, track))
        if not path:
            self.streams.pop(track, None)
            return False
        stream = MusicStream(self.al, path, self.music_volume)
        self.streams[track] = stream
        stream.start()
        return True

    def pause_music(self, track):
        if track in self.streams:
            self.streams[track].pause()

    def resume_music(self, track):
        if track in self.streams:
            self.streams[track].resume()

    def stop_music(self, track=None):
        for name in ([track] if track else list(self.streams)):
            if name in self.streams:
                self.streams.pop(name).close()

    def set_music_volume(self, v):
        self.music_volume = max(0.0, min(1.0, v))
        for s in self.streams.values():
            s.set_volume(self.music_volume)

    def update(self):
        """Llamar en cada cuadro para alimentar los streams de música."""
        for s in list(self.streams.values()):
            s.update()

    def close(self):
        self.stop_music()
        self.al.close()
