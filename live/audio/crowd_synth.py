"""crowd sounds from numpy (no samples, no copyright): ambience roar, cheer swell, synchronized clap, 'hai!' call.
trick: a crowd = many slightly different copies. we synthesize N voices with random pitch/onset and sum them.
vowels = noise or buzz shaped by formant bumps in the frequency domain (FFT filter, no IIR loops).
"""
import numpy as np
SR = 44100
VOWEL = {'a': ((800, 1.0, 90), (1200, 0.6, 110), (2600, 0.25, 180)), 'i': ((300, 1.0, 60), (2300, 0.7, 150), (3000, 0.4, 200)),
         'u': ((350, 1.0, 70), (900, 0.5, 100), (2300, 0.15, 180)), 'o': ((500, 1.0, 80), (850, 0.7, 100), (2500, 0.2, 180))}

def formant(x, vowel, tilt=0.6):
    "shape a signal with vowel formants (gaussian bumps on |f|) + gentle spectral tilt"
    X = np.fft.rfft(x); f = np.fft.rfftfreq(len(x), 1 / SR)
    g = sum(a * np.exp(-0.5 * ((f - c) / w) ** 2) for c, a, w in VOWEL[vowel]) + 0.02
    g *= 1 / (1 + (f / 4000) ** 2) ** tilt
    return np.fft.irfft(X * g, len(x))

def buzz(f0, n, rng):
    "glottal-ish pulse train with jitter (a voice before the mouth)"
    t = np.arange(n) / SR; ph = np.cumsum(f0 * (1 + 0.01 * rng.standard_normal(n).cumsum() / np.sqrt(n))) / SR
    return (2 * (ph % 1) - 1) ** 3

def norm(x, peak=0.9): return x / (np.max(np.abs(x)) + 1e-9) * peak

def ambience(seconds=8.0, seed=0):
    "stereo looping crowd murmur/roar"
    rng = np.random.default_rng(seed); n = int(seconds * SR); out = np.zeros((n, 2))
    for ch in range(2):
        x = rng.standard_normal(n); x = formant(x, 'a', 0.8) * 0.6 + formant(rng.standard_normal(n), 'o', 0.8) * 0.4
        sw = np.interp(np.arange(n), np.linspace(0, n, 12), rng.uniform(0.6, 1.0, 12))   # slow swells
        out[:, ch] = x * sw
    k = int(0.5 * SR); w = np.linspace(0, 1, k)[:, None]; out[:k] = out[:k] * w + out[-k:] * (1 - w)   # seamless loop
    return norm(out[:-k], 0.5)

def cheer(seconds=3.2, voices=60, seed=1):
    "'waaa!' swell: many voices + noise, formant a, fast attack, long decay"
    rng = np.random.default_rng(seed); n = int(seconds * SR); x = np.zeros(n)
    for v in range(voices):
        f0 = rng.uniform(170, 420) if rng.random() < 0.5 else rng.uniform(100, 180); on = int(rng.uniform(0, 0.25) * SR)
        x[on:] += buzz(f0 * np.linspace(1.0, rng.uniform(0.92, 1.12), n - on), n - on, rng) * rng.uniform(0.3, 1.0)
    x = formant(x, 'a') + formant(rng.standard_normal(n), 'a', 0.9) * 3
    t = np.arange(n) / SR; env = np.minimum(t / 0.25, 1) * np.exp(-np.maximum(t - 0.4, 0) / 1.1)
    return norm(x * env, 0.9)

def clap(people=70, seed=2):
    "one synchronized crowd clap (people slightly out of sync)"
    rng = np.random.default_rng(seed); n = int(0.45 * SR); x = np.zeros(n)
    for p in range(people):
        on = int(np.clip(rng.normal(0.06, 0.018), 0, 0.3) * SR); L = int(rng.uniform(0.008, 0.03) * SR)
        b = rng.standard_normal(L) * np.exp(-np.arange(L) / SR * rng.uniform(150, 400)); x[on:on + L] += b[:n - on] * rng.uniform(0.4, 1)
    X = np.fft.rfft(x); f = np.fft.rfftfreq(n, 1 / SR); X *= np.exp(-0.5 * ((f - 1500) / 1400) ** 2) + 0.15
    return norm(np.fft.irfft(X, n), 0.8)

def call(word='hai', voices=45, seed=3):
    "'hai!' shouted by a block of fans: h (noise) -> a -> i"
    rng = np.random.default_rng(seed); n = int(0.42 * SR); out = np.zeros(n); t = np.arange(n) / SR
    for v in range(voices):
        on = int(np.clip(rng.normal(0.035, 0.015), 0, 0.1) * SR); m = n - on; f0 = rng.uniform(110, 190) if rng.random() < 0.6 else rng.uniform(200, 330)
        src = buzz(f0 * np.linspace(1.08, 0.95, m), m, rng) * 0.8 + rng.standard_normal(m) * 0.25
        a, i = formant(src, 'a'), formant(src, 'i'); k = np.clip((np.arange(m) / SR - 0.09) / 0.06, 0, 1)
        env = np.minimum(np.arange(m) / SR / 0.012, 1) * np.exp(-np.maximum(np.arange(m) / SR - 0.12, 0) / 0.08)
        out[on:] += (a * (1 - k) + i * k) * env * rng.uniform(0.5, 1)
    h = formant(rng.standard_normal(n), 'a') * np.exp(-t / 0.03) * 2.0
    return norm(out + h, 0.9)

def bank():
    "everything the audio scene needs, as float32 arrays"
    return {'ambience': ambience(), 'cheer': cheer(), 'cheer2': cheer(seed=11), 'clap': clap(), 'clap2': clap(seed=12), 'hai': call(), 'hai2': call(seed=13)}

if __name__ == '__main__':
    import wave, time, os
    t = time.perf_counter(); b = bank(); print(f'{time.perf_counter() - t:.1f}s', {k: v.shape for k, v in b.items()})
    os.makedirs('out', exist_ok=True)
    for k, v in b.items():
        v = v if v.ndim == 2 else v[:, None]
        with wave.open(f'out/crowd_{k}.wav', 'wb') as w: w.setnchannels(v.shape[1]); w.setsampwidth(2); w.setframerate(SR); w.writeframes((v * 32767).astype('<i2').tobytes())
