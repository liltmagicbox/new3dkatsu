"""OpenAL playback of the show song. the song position is the master clock (Clock follows it).
uses the low level openal.al API with numpy buffers (M9 adds mono PA sources + EFX reverb on top of this).
"""
import ctypes, wave, numpy as np
from openal import al, oalInit
from live.show import synth

def _id(fn): x = ctypes.c_uint(); fn(1, ctypes.pointer(x)); return x

class Player:
    def __init__(s, show):
        path = synth.ensure(show)
        with wave.open(path) as w: s.sr, ch = w.getframerate(), w.getnchannels(); s.pcm = np.frombuffer(w.readframes(w.getnframes()), '<i2').copy()
        oalInit()
        s.buf = _id(al.alGenBuffers)
        al.alBufferData(s.buf, al.AL_FORMAT_STEREO16 if ch == 2 else al.AL_FORMAT_MONO16, s.pcm.ctypes.data_as(ctypes.c_void_p), s.pcm.nbytes, s.sr)
        s.src = _id(al.alGenSources); al.alSourcei(s.src, al.AL_BUFFER, s.buf.value)
        s.length = len(s.pcm) / ch / s.sr
        print(f'[audio] {path}  {s.length:.1f}s')
    def play(s): al.alSourcePlay(s.src)
    def pause(s, p=True): (al.alSourcePause if p else al.alSourcePlay)(s.src)
    def seek(s, t): al.alSourcef(s.src, al.AL_SEC_OFFSET, float(min(max(t, 0), s.length - 0.01)))
    def playing(s): st = ctypes.c_int(); al.alGetSourcei(s.src, al.AL_SOURCE_STATE, ctypes.byref(st)); return st.value == al.AL_PLAYING
    def position(s):
        "seconds, or None when not playing (clock then runs on its own)"
        if not s.playing(): return None
        f = ctypes.c_float(); al.alGetSourcef(s.src, al.AL_SEC_OFFSET, ctypes.byref(f)); return f.value
