"""Envoltorio mínimo de OpenAL Soft con ctypes. Sin dependencias externas."""
import ctypes
import os
import sys
from ctypes import c_int, c_uint, c_float, c_char_p, c_void_p, POINTER, byref

AL_FORMAT_MONO16 = 0x1101
AL_FORMAT_STEREO16 = 0x1103
AL_BUFFER = 0x1009
AL_LOOPING = 0x1007
AL_GAIN = 0x100A
AL_MAX_GAIN = 0x100E
AL_SOURCE_STATE = 0x1010
AL_INITIAL = 0x1011
AL_PLAYING = 0x1012
AL_PAUSED = 0x1013
AL_STOPPED = 0x1014
AL_BUFFERS_QUEUED = 0x1015
AL_BUFFERS_PROCESSED = 0x1016
AL_SOURCE_RELATIVE = 0x202
AL_POSITION = 0x1004


class OpenALError(RuntimeError):
    pass


def _dll_path():
    from .paths import app_root
    bases = [app_root(), getattr(sys, "_MEIPASS", None)]
    for base in bases:
        for sub in ("libs/openal", "."):
            if base:
                p = os.path.join(base, sub, "soft_oal.dll")
                if os.path.exists(p):
                    return p
    raise OpenALError("No se encontró soft_oal.dll")


class OpenAL:
    def __init__(self):
        self.lib = lib = ctypes.CDLL(_dll_path())
        lib.alcOpenDevice.restype = c_void_p
        lib.alcOpenDevice.argtypes = [c_char_p]
        lib.alcCreateContext.restype = c_void_p
        lib.alcCreateContext.argtypes = [c_void_p, c_void_p]
        lib.alcMakeContextCurrent.argtypes = [c_void_p]
        lib.alcDestroyContext.argtypes = [c_void_p]
        lib.alcCloseDevice.argtypes = [c_void_p]
        lib.alGenBuffers.argtypes = [c_int, POINTER(c_uint)]
        lib.alDeleteBuffers.argtypes = [c_int, POINTER(c_uint)]
        lib.alBufferData.argtypes = [c_uint, c_int, c_void_p, c_int, c_int]
        lib.alGenSources.argtypes = [c_int, POINTER(c_uint)]
        lib.alDeleteSources.argtypes = [c_int, POINTER(c_uint)]
        lib.alSourcei.argtypes = [c_uint, c_int, c_int]
        lib.alSourcef.argtypes = [c_uint, c_int, c_float]
        lib.alGetSourcef.argtypes = [c_uint, c_int, POINTER(c_float)]
        lib.alSource3f.argtypes = [c_uint, c_int, c_float, c_float, c_float]
        lib.alGetSourcei.argtypes = [c_uint, c_int, POINTER(c_int)]
        lib.alSourcePlay.argtypes = [c_uint]
        lib.alSourceStop.argtypes = [c_uint]
        lib.alSourcePause.argtypes = [c_uint]
        lib.alSourceQueueBuffers.argtypes = [c_uint, c_int, POINTER(c_uint)]
        lib.alSourceUnqueueBuffers.argtypes = [c_uint, c_int, POINTER(c_uint)]
        self.device = lib.alcOpenDevice(None)
        if not self.device:
            raise OpenALError("No hay dispositivo de audio disponible")
        self.context = lib.alcCreateContext(self.device, None)
        lib.alcMakeContextCurrent(self.context)

    # ----- buffers -----
    def gen_buffer(self) -> int:
        buf = c_uint()
        self.lib.alGenBuffers(1, byref(buf))
        return buf.value

    def buffer_data(self, buf, pcm16: bytes, channels: int, rate: int):
        fmt = AL_FORMAT_MONO16 if channels == 1 else AL_FORMAT_STEREO16
        self.lib.alBufferData(buf, fmt, pcm16, len(pcm16), rate)

    def create_buffer(self, pcm16: bytes, channels: int, rate: int) -> int:
        buf = self.gen_buffer()
        self.buffer_data(buf, pcm16, channels, rate)
        return buf

    def delete_buffer(self, buf):
        self.lib.alDeleteBuffers(1, byref(c_uint(buf)))

    # ----- fuentes -----
    def create_source(self) -> int:
        src = c_uint()
        self.lib.alGenSources(1, byref(src))
        # Sonido sin posición: relativo al oyente y centrado, como el original.
        self.lib.alSourcei(src, AL_SOURCE_RELATIVE, 1)
        self.lib.alSource3f(src, AL_POSITION, 0.0, 0.0, 0.0)
        return src.value

    def delete_source(self, src):
        self.lib.alDeleteSources(1, byref(c_uint(src)))

    def set_buffer(self, src, buf):
        self.lib.alSourcei(src, AL_BUFFER, buf)

    def set_loop(self, src, loop: bool):
        self.lib.alSourcei(src, AL_LOOPING, 1 if loop else 0)

    def set_gain(self, src, gain: float):
        self.lib.alSourcef(src, AL_GAIN, gain)

    def get_gain(self, src) -> float:
        v = c_float()
        self.lib.alGetSourcef(src, AL_GAIN, byref(v))
        return v.value

    def set_max_gain(self, src, gain: float):
        """Por defecto OpenAL limita la ganancia de una fuente a 1.0; esto permite amplificar."""
        self.lib.alSourcef(src, AL_MAX_GAIN, gain)

    def play(self, src):
        self.lib.alSourcePlay(src)

    def stop(self, src):
        self.lib.alSourceStop(src)

    def pause(self, src):
        self.lib.alSourcePause(src)

    def _geti(self, src, param) -> int:
        v = c_int()
        self.lib.alGetSourcei(src, param, byref(v))
        return v.value

    def state(self, src) -> int:
        return self._geti(src, AL_SOURCE_STATE)

    def is_playing(self, src) -> bool:
        return self.state(src) == AL_PLAYING

    # ----- cola de buffers (streaming) -----
    def queue(self, src, buf):
        self.lib.alSourceQueueBuffers(src, 1, byref(c_uint(buf)))

    def unqueue(self, src) -> int:
        buf = c_uint()
        self.lib.alSourceUnqueueBuffers(src, 1, byref(buf))
        return buf.value

    def processed(self, src) -> int:
        return self._geti(src, AL_BUFFERS_PROCESSED)

    def queued(self, src) -> int:
        return self._geti(src, AL_BUFFERS_QUEUED)

    def close(self):
        self.lib.alcMakeContextCurrent(None)
        self.lib.alcDestroyContext(self.context)
        self.lib.alcCloseDevice(self.device)
