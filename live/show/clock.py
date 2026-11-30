"music clock. t (s) -> beat/bar/phase. audio position is the master when playing (see audio/player.py)."
import time, numpy as np

class Clock:
    def __init__(s, bpm=128.0, offset=0.0, beats_per_bar=4):
        s.bpm, s.offset, s.bpb = bpm, offset, beats_per_bar
        s.t, s.playing, s.speed, s._wall, s.source = 0.0, True, 1.0, time.perf_counter(), None
    def tick(s):
        "advance. if an audio source is attached and playing, follow its play position (no drift)."
        now = time.perf_counter(); dt = now - s._wall; s._wall = now
        if s.playing:
            s.t += dt * s.speed
            pos = s.source.position() if s.source else None
            if pos is not None:   # audio offset updates in mixer-sized steps -> follow it softly (PLL), snap if far off
                err = pos - s.t; s.t = pos if abs(err) > 0.15 else s.t + err * 0.1
        return dt
    def seek(s, t): s.t = max(0.0, t); s.source and s.source.seek(s.t)
    def toggle(s): s.playing = not s.playing; s.source and s.source.pause(not s.playing)
    @property
    def beat(s): return (s.t - s.offset) * s.bpm / 60.0
    def beat4(s, energy=0.5):
        "vec4 for the shader: beat, bar, phase, energy"
        b = s.beat; return np.array([b, b / s.bpb, b % 1.0, energy], np.float32)
