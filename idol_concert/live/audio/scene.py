"""spatial concert audio (OpenAL): you hear the show from YOUR seat.
- music: L/R channels as two mono sources hung at the PA line arrays -> stereo image + distance depend on the seat
- crowd: looping ambience + one-shot events (cheers, synchronized claps, 'hai!' calls) from a deterministic schedule
- EFX reverb (arena): wetter the farther you sit. EFX functions come through ctypes (PyOpenAL has no wrappers).
the music source's play position is the master clock (Clock follows it).
"""
import bisect, ctypes, wave, numpy as np
from openal import al, oalInit
from live.show import synth
from live.audio import crowd_synth

def _id(fn): x = ctypes.c_uint(); fn(1, ctypes.pointer(x)); return x

def crowd_events(show):
    "-> sorted list of (time, sound, gain, pan). the same list drives realtime OpenAL and the offline video mix"
    ev = []; spb = show.spb
    for i, sec in enumerate(show.sections):
        b0 = sec['bar']; b1 = show.sections[i + 1]['bar'] if i + 1 < len(show.sections) else show.bars; name = sec['name']
        if name.startswith(('chorus', 'drop')) or name == 'intro': ev.append((show.bar_t(b0) + (0.05 if name != 'intro' else 0.3), 'cheer', 0.9, 0.0))
        for bar in range(b0, b1):
            for beat in range(4):
                t = show.bar_t(bar) + beat * spb
                if name in ('A', 'A2') and beat % 2 == 1: ev.append((t - 0.03, 'hai' if bar % 2 else 'hai2', 0.55, 0.0))   # backbeat calls
                if name in ('B', 'B2', 'build', 'build2') and bar - b0 < 6: ev.append((t - 0.04, 'clap' if beat % 2 else 'clap2', 0.45, 0.0))
                if name in ('chorus', 'chorus2', 'outro', 'drop', 'drop2') and beat % 2 == 1: ev.append((t - 0.04, 'clap', 0.25, 0.0))
    for c in show.data['cues']:
        if c.get('confetti') is not None: ev.append((show.bar_t(c['confetti']) + 0.15, 'cheer2', 1.0, 0.0))
    ev.append((show.bar_t(show.bars - 1) + 2 * spb, 'cheer', 1.0, 0.0)); ev.append((show.bar_t(show.bars - 1) + 2.6, 'cheer2', 1.0, 0.0))
    return sorted(ev)

class EFX:
    "minimal EFX reverb through ctypes"
    def __init__(s):
        import openal.al_lib as L
        def fn(name, *args):
            f = getattr(L.lib, name, None)
            if f is None: f = ctypes.CFUNCTYPE(None, *args)(al.alGetProcAddress(name.encode()))
            else: f.argtypes, f.restype = args, None
            return f
        U, I, F, P = ctypes.c_uint, ctypes.c_int, ctypes.c_float, ctypes.POINTER(ctypes.c_uint)
        s.genE, s.effI, s.effF = fn('alGenEffects', I, P), fn('alEffecti', U, I, I), fn('alEffectf', U, I, F)
        s.genS, s.slotI, s.slotF = fn('alGenAuxiliaryEffectSlots', I, P), fn('alAuxiliaryEffectSloti', U, I, I), fn('alAuxiliaryEffectSlotf', U, I, F)
        s.effect = _id(s.genE); s.effI(s.effect, 0x8001, 0x0001)   # AL_EFFECT_TYPE = AL_EFFECT_REVERB
        for k, v in ((1, 1.0), (2, 1.0), (3, 0.32), (4, 0.55), (5, 2.8), (6, 0.7), (7, 0.25), (8, 0.035), (9, 1.4), (10, 0.06)): s.effF(s.effect, k, v)
        s.slot = _id(s.genS); s.slotI(s.slot, 0x0001, s.effect.value)   # AL_EFFECTSLOT_EFFECT
    def send(s, src): al.alSource3i(src, 0x20006, s.slot.value, 0, 0)   # AL_AUXILIARY_SEND_FILTER
    def wet(s, g): s.slotF(s.slot, 0x0002, float(g))                      # AL_EFFECTSLOT_GAIN

class AudioScene:
    def __init__(s, show, venue=None):
        s.show = show; path = synth.ensure(show)
        with wave.open(path) as w: s.sr = w.getframerate(); pcm = np.frombuffer(w.readframes(w.getnframes()), '<i2').reshape(-1, 2)
        s.length = len(pcm) / s.sr
        oalInit(); al.alDistanceModel(al.AL_INVERSE_DISTANCE_CLAMPED)
        s.bufs = []
        def buf(x, rate):
            "float or int16 array (n,) mono | (n,2) stereo -> AL buffer"
            x = np.ascontiguousarray(x if x.dtype == np.int16 else (np.clip(x, -1, 1) * 32767).astype('<i2')); b = _id(al.alGenBuffers)
            al.alBufferData(b, al.AL_FORMAT_STEREO16 if x.ndim == 2 else al.AL_FORMAT_MONO16, x.ctypes.data_as(ctypes.c_void_p), x.nbytes, rate); s.bufs.append((b, x)); return b
        def src(b, rel=False, loop=False, gain=1.0):
            x = _id(al.alGenSources); al.alSourcei(x, al.AL_BUFFER, b.value); al.alSourcei(x, al.AL_SOURCE_RELATIVE, int(rel)); al.alSourcei(x, al.AL_LOOPING, int(loop))
            al.alSourcef(x, al.AL_GAIN, gain); return x
        pa = np.array([[-20, 10, -0.5], [20, 10, -0.5]], np.float32)
        if venue is not None: pa[:, 1] = 10.5
        s.music = [src(buf(pcm[:, ch].copy(), s.sr)) for ch in (0, 1)]
        for m, p in zip(s.music, pa):
            al.alSource3f(m, al.AL_POSITION, *map(float, p)); al.alSourcef(m, al.AL_REFERENCE_DISTANCE, 25.0); al.alSourcef(m, al.AL_ROLLOFF_FACTOR, 0.55)
        s.bank = {k: buf(v.astype(np.float32), crowd_synth.SR) for k, v in crowd_synth.bank().items()}
        s.amb = src(s.bank['ambience'], rel=True, loop=True, gain=0.2)
        s.pool = [src(s.bank['cheer'], rel=True) for _ in range(12)]; s.pi = 0
        s.events = crowd_events(show); s.ev_t = [e[0] for e in s.events]; s.ev_i = 0; s.last_t = 0.0
        try:
            s.efx = EFX()
            for x in s.music + s.pool + [s.amb]: s.efx.send(x)
        except Exception as e: s.efx = None; print('[audio] no EFX reverb:', e)
        print(f'[audio] {path}  {s.length:.1f}s  crowd events {len(s.events)}  reverb {"on" if s.efx else "off"}')

    # ---- transport (same interface as Clock.source expects)
    def play(s): al.alSourcePlayv(2, (ctypes.c_uint * 2)(*[m.value for m in s.music])); al.alSourcePlay(s.amb)
    def pause(s, p=True):
        for m in s.music + [s.amb]: (al.alSourcePause if p else al.alSourcePlay)(m)
    def seek(s, t):
        for m in s.music: al.alSourcef(m, al.AL_SEC_OFFSET, float(min(max(t, 0), s.length - 0.01)))
        s.ev_i = bisect.bisect_left(s.ev_t, t); s.last_t = t
    def playing(s): st = ctypes.c_int(); al.alGetSourcei(s.music[0], al.AL_SOURCE_STATE, ctypes.byref(st)); return st.value == al.AL_PLAYING
    def position(s):
        if not s.playing(): return None
        f = ctypes.c_float(); al.alGetSourcef(s.music[0], al.AL_SEC_OFFSET, ctypes.byref(f)); return f.value

    # ---- per frame
    def update(s, ctx):
        eye, cam = ctx.eye, ctx.cam; fw = cam.forward()
        al.alListener3f(al.AL_POSITION, *map(float, eye)); al.alListenerfv(al.AL_ORIENTATION, (ctypes.c_float * 6)(*map(float, fw), 0.0, 1.0, 0.0))
        dist = float(np.hypot(eye[0], eye[2] + 4))
        if s.efx: s.efx.wet(np.clip(0.25 + dist / 110, 0.25, 0.95))   # far seats: more room, less direct
        al.alSourcef(s.amb, al.AL_GAIN, float(0.12 + 0.3 * ctx.beat[3]))
        t = ctx.t
        if t < s.last_t - 0.05 or t - s.last_t > 1.0: s.ev_i = bisect.bisect_left(s.ev_t, t)   # seek: don't fire the past
        while s.ev_i < len(s.events) and s.ev_t[s.ev_i] <= t:
            _, name, g, pan = s.events[s.ev_i]; s.ev_i += 1; x = s.pool[s.pi]; s.pi = (s.pi + 1) % len(s.pool)
            al.alSourceStop(x); al.alSourcei(x, al.AL_BUFFER, s.bank[name].value); al.alSourcef(x, al.AL_GAIN, float(g))
            r = np.random.default_rng(s.ev_i); al.alSource3f(x, al.AL_POSITION, float(r.uniform(-2, 2)), 0.0, float(r.uniform(-1, 2.5)))   # around you
            al.alSourcePlay(x)
        s.last_t = t
