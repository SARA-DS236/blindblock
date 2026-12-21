"""Audio de alto nivel: carga .ogg/.wav, efectos con pool de fuentes y música."""
import os
import numpy as np
import soundfile as sf

from .openal import OpenAL


class Audio:
    def __init__(self, sounds_dir, music_dir, pool_size=24):
        self.al = OpenAL()
        self.sounds_dir = sounds_dir
        self.music_dir = music_dir
        self.buffers = {}
        self.pool = [self.al.create_source() for _ in range(pool_size)]
        self.music_src = self.al.create_source()
        self.music_volume = 0.5
        self.al.set_gain(self.music_src, self.music_volume)

    def _load(self, path):
        data, rate = sf.read(path, dtype="int16", always_2d=True)
        channels = data.shape[1]
        if channels > 2:
            data = data[:, :2]
            channels = 2
        return self.al.create_buffer(np.ascontiguousarray(data).tobytes(), channels, rate)

    def _find(self, folder, name):
        for ext in (".ogg", ".wav"):
            p = os.path.join(folder, name + ext)
            if os.path.exists(p):
                return p
        return None

    def play(self, name, volume=1.0):
        """Reproduce un efecto. Si el archivo no existe, no hace nada."""
        if name not in self.buffers:
            path = self._find(self.sounds_dir, name)
            self.buffers[name] = self._load(path) if path else None
        buf = self.buffers[name]
        if buf is None:
            return False
        for src in self.pool:
            if not self.al.is_playing(src):
                self.al.set_buffer(src, buf)
                self.al.set_gain(src, volume)
                self.al.play(src)
                return True
        return False

    def play_music(self, name="bg_music"):
        path = self._find(self.music_dir, name)
        if not path:
            return False
        key = "music:" + name
        if key not in self.buffers:
            self.buffers[key] = self._load(path)
        self.al.stop(self.music_src)
        self.al.set_buffer(self.music_src, self.buffers[key])
        self.al.set_loop(self.music_src, True)
        self.al.play(self.music_src)
        return True

    def stop_music(self):
        self.al.stop(self.music_src)

    def set_music_volume(self, v):
        self.music_volume = max(0.0, min(1.0, v))
        self.al.set_gain(self.music_src, self.music_volume)

    def close(self):
        self.al.close()
