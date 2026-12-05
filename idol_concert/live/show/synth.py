"""demo song synthesizer: numpy only, copyright free. structure comes from the show json sections,
so the music and the lighting cue sheet can never drift apart.
  python -m live.show.synth [show]     -> live/data/generated/songs/<show>.wav
ideas used: additive band-limited saw (no aliasing, no IIR loop), sidechain 'pump' envelope, 王道進行 (IV-V-iii-vi).
"""
import os, wave, numpy as np
from live.show.show import Show
from live.core import paths

SR = 44100
SCALE = np.array([0, 2, 4, 5, 7, 9, 11])
def mtof(m): return 440.0 * 2 ** ((np.asarray(m, float) - 69) / 12)

PROG = {   # chord degree per bar (0=I .. 5=vi), looped over the section
    'intro': [3, 4, 2, 5], 'A': [0, 4, 5, 2, 3, 0, 3, 4], 'B': [3, 4, 2, 5, 3, 4, 4, 4], 'chorus': [3, 4, 2, 5, 3, 4, 0, 0],
    'interlude': [3, 4, 2, 5], 'A2': [0, 4, 5, 2, 3, 0, 3, 4], 'B2': [3, 4, 2, 5, 1, 4, 4, 4], 'bridge': [5, 3, 0, 4],
    'chorus2': [3, 4, 2, 5, 3, 4, 0, 0], 'outro': [3, 4, 0, 0], 'end': [0],
    'build': [5, 3, 0, 4], 'build2': [5, 3, 0, 4], 'drop': [5, 3, 0, 4, 5, 3, 1, 4], 'drop2': [5, 3, 0, 4, 5, 3, 1, 4], 'break': [5, 3, 0, 4]}   # EDM-ish vi-IV-I-V
#            kick snare hats bass pad arp lead
ARR = {'intro': (0, 0, 0, 0, 1, 1, 0), 'A': (1, 0, 1, 1, 1, 0, 1), 'B': (1, 1, 1, 1, 1, 1, 0), 'chorus': (2, 1, 2, 1, 1, 1, 1),
       'interlude': (2, 1, 2, 1, 1, 1, 0), 'A2': (1, 0, 1, 1, 1, 0, 1), 'B2': (1, 1, 1, 1, 1, 1, 0), 'bridge': (0, 0, 0, 0, 1, 1, 1),
       'chorus2': (2, 1, 2, 1, 1, 1, 1), 'outro': (2, 1, 1, 1, 1, 1, 0), 'end': (0, 0, 0, 0, 1, 0, 0),
       'build': (1, 1, 2, 1, 1, 1, 0), 'build2': (1, 1, 2, 1, 1, 1, 0), 'drop': (2, 1, 2, 1, 1, 1, 1), 'drop2': (2, 1, 2, 1, 1, 1, 1), 'break': (0, 0, 0, 0, 1, 1, 1)}

def chord(deg, root):
    "triad midi notes for scale degree"
    i = np.array([deg, deg + 2, deg + 4]); return root + SCALE[i % 7] + 12 * (i // 7)

def saw(f, n, harm=16, phase=0.0):
    "band-limited saw by summing sines (numpy over samples, python loop over a few harmonics)"
    t = np.arange(n) / SR; out = np.zeros(n)
    for k in range(1, harm + 1):
        if f * k > SR * 0.45: break
        out += np.sin(2 * np.pi * f * k * t + phase * k) / k
    return out

def env(n, a=0.005, d=0.1, s=0.6, r=0.05):
    t = np.arange(n) / SR; L = n / SR
    e = np.where(t < a, t / a, s + (1 - s) * np.exp(-(t - a) / max(d, 1e-4)))
    return e * np.clip((L - t) / r, 0, 1)

def put(buf, i, x, gain=1.0, pan=0.0):
    "mix mono x into stereo buf at sample i with constant power pan"
    n = min(len(x), len(buf) - i)
    if n <= 0: return
    l, r = np.cos((pan + 1) * np.pi / 4), np.sin((pan + 1) * np.pi / 4)
    buf[i:i + n, 0] += x[:n] * gain * l; buf[i:i + n, 1] += x[:n] * gain * r

def render(show):
    spb = 60 / show.bpm; bar_s = spb * 4; root = 50 + show.data['song'].get('key', 2)   # D3
    N = int((show.bars * bar_s + 3) * SR); mix = np.zeros((N, 2)); ton = np.zeros((N, 2)); rng = np.random.default_rng(7)
    noise = rng.standard_normal(SR * 2)
    kick = np.sin(2 * np.pi * np.cumsum(50 + 110 * np.exp(-np.arange(int(0.35 * SR)) / SR * 30)) / SR) * np.exp(-np.arange(int(0.35 * SR)) / SR * 9)
    snare = (np.diff(noise[:int(0.25 * SR) + 1]) * 0.5 + np.sin(2 * np.pi * 190 * np.arange(int(0.25 * SR)) / SR) * 0.6) * np.exp(-np.arange(int(0.25 * SR)) / SR * 18)
    clap = np.diff(noise[5000:5000 + int(0.2 * SR) + 1]) * np.exp(-np.arange(int(0.2 * SR)) / SR * 25)
    hat = np.diff(np.diff(noise[9000:9000 + int(0.06 * SR) + 2])) * np.exp(-np.arange(int(0.06 * SR)) / SR * 70) * 0.25
    crash = np.diff(np.diff(noise[:int(1.8 * SR) + 2])) * np.exp(-np.arange(int(1.8 * SR)) / SR * 2.2) * 0.12
    pump_t = np.arange(N) / SR % spb; pump = 1 - 0.55 * np.exp(-pump_t * 9)   # sidechain feel
    melody_cache = {}
    secs = show.sections + [{'bar': show.bars, 'name': '_end'}]
    for si, sec in enumerate(secs[:-1]):
        name, b0, b1 = sec['name'], sec['bar'], secs[si + 1]['bar']; prog = PROG.get(name, [0]); kk, sn, hh, bs, pd, ar, ld = ARR.get(name, (0,) * 7)
        put(mix, int(b0 * bar_s * SR), crash, 1.0 if name not in ('intro', 'bridge', 'A', 'A2') else 0.4)
        for bar in range(b0, b1):
            t0 = bar * bar_s; deg = prog[(bar - b0) % len(prog)]; ch = chord(deg, root + 12); last = bar == b1 - 1
            # drums
            for b in range(4):
                tb = int((t0 + b * spb) * SR)
                if kk == 2 or (kk == 1 and b % 2 == 0): put(mix, tb, kick, 0.9)
                if sn and b % 2 == 1: put(mix, tb, snare, 0.35); put(mix, tb, clap, 0.25, 0.2)
                if hh:
                    put(mix, tb + int(spb / 2 * SR), hat, 0.9, 0.35)
                    if hh == 2: put(mix, tb, hat, 0.4, -0.3); put(mix, tb + int(spb / 4 * SR), hat, 0.3, 0.3); put(mix, tb + int(spb * 3 / 4 * SR), hat, 0.3, -0.3)
            if last and name in ('B', 'B2', 'intro', 'build', 'build2') and sn:   # snare roll into the chorus
                for k in range(8): put(mix, int((t0 + 2 * spb + k * spb / 4) * SR), snare, 0.12 + 0.04 * k)
            # bass: 8ths on the root, octave jump on offbeats
            if bs:
                for e in range(8):
                    m = root - 12 + SCALE[deg % 7] + (12 if e % 2 else 0); n = int(spb / 2 * SR)
                    put(ton, int((t0 + e * spb / 2) * SR), saw(mtof(m), n, 10) * env(n, 0.003, 0.08, 0.5, 0.02), 0.22)
            # pad: detuned saws, whole bar
            if pd:
                n = int(bar_s * SR); x = np.zeros(n)
                for m in ch:
                    for dt, ph in ((-0.08, 0.0), (0.0, 1.3), (0.09, 2.1)): x += saw(mtof(m + dt), n, 8, ph)
                put(ton, int(t0 * SR), x * env(n, 0.25 if name in ('intro', 'bridge', 'end') else 0.02, 1.0, 0.8, 0.1), 0.035 if name not in ('intro', 'bridge', 'end') else 0.05, 0.0)
            # arp: 16ths over chord tones, pluck
            if ar:
                for e in range(16):
                    m = ch[[0, 1, 2, 1][e % 4]] + 12 * (e // 8); n = int(spb / 4 * SR)
                    put(ton, int((t0 + e * spb / 4) * SR), saw(mtof(m), n, 6) * env(n, 0.002, 0.05, 0.0, 0.01), 0.07, 0.5 if e % 2 else -0.5)
            # lead melody: phrase per section type, repeated -> catchy
            if ld:
                key = name.rstrip('2'); ph = (bar - b0) % 4
                if (key, ph, deg) not in melody_cache:
                    r = np.random.default_rng(sum(map(ord, key)) * 10 + ph); pat = [1, 0, 1, 1, 0, 1, 1, 0] if key in ('chorus', 'drop') else [1, 0, 0, 1, 0, 1, 0, 0]
                    notes = []; cur = 2   # (stable seed above: python str hash is randomized per process)
                    for e, on in enumerate(pat):
                        if on: cur = int(np.clip(cur + r.integers(-2, 3), 0, 6)); notes.append((e, cur))
                    melody_cache[(key, ph, deg)] = notes
                notes = melody_cache[(key, ph, deg)]
                for j, (e, sd) in enumerate(notes):
                    dur = ((notes[j + 1][0] if j + 1 < len(notes) else 8) - e) * spb / 2; n = int(dur * SR)
                    m = root + 24 + SCALE[(sd + deg) % 7]; t = np.arange(n) / SR; vib = 1 + 0.004 * np.sin(2 * np.pi * 5.5 * t) * np.clip(t * 3, 0, 1)
                    x = np.sin(2 * np.pi * np.cumsum(mtof(m) * vib) / SR) + 0.3 * np.sin(4 * np.pi * np.cumsum(mtof(m) * vib) / SR) + 0.15 * np.sin(6 * np.pi * np.cumsum(mtof(m) * vib) / SR)
                    put(ton, int((t0 + e * spb / 2) * SR), x * env(n, 0.01, 0.3, 0.7, 0.05), 0.11 if key in ('chorus', 'drop') else 0.08, 0.05)
        if name in ('B', 'B2', 'intro', 'build', 'build2'):   # noise riser over the last 2 bars
            n = int(2 * bar_s * SR); x = rng.standard_normal(n); x = np.cumsum(x) * 0.02; x -= np.convolve(x, np.ones(64) / 64, 'same')
            put(mix, int((b1 - 2) * bar_s * SR), x * np.linspace(0, 1, n) ** 2, 0.25)
    # bus: drums + pumped tonal, soft clip
    mix += ton * np.where(np.arange(N)[:, None] / SR > 4 * bar_s, pump[:, None], 1.0)   # sidechain only the tonal bus
    mix = np.tanh(mix * 1.6) / np.tanh(1.6); mix /= np.max(np.abs(mix)) * 1.05
    fade = int(3 * SR); mix[-fade:] *= np.linspace(1, 0, fade)[:, None]
    return mix

def write_wav(path, x):
    pcm = (np.clip(x, -1, 1) * 32767).astype('<i2')
    with wave.open(path, 'wb') as w: w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm.tobytes())

def song_path(show):
    "your own wav in data/music/<song.file> wins; otherwise the synthesized one in data/generated/songs/<show>.wav"
    f = show.data['song'].get('file')
    if f and os.path.exists(os.path.join(paths.MUSIC, f)): return os.path.join(paths.MUSIC, f)
    return os.path.join(paths.ensure_dir(paths.SONGS), f"{show.data['song'].get('generated_as', show.name)}.wav")   # shows can share a song

def ensure(show):
    "generate the song on first run"
    path = song_path(show)
    if not os.path.exists(path):
        print('[synth] rendering demo song (one time) ...'); write_wav(path, render(show)); print('[synth] ->', path)
    return path

if __name__ == '__main__':
    import sys, time
    s = Show(sys.argv[1] if len(sys.argv) > 1 else 'demo'); t = time.perf_counter()
    p = song_path(s); write_wav(p, render(s)); print(p, f'{time.perf_counter() - t:.1f}s')
