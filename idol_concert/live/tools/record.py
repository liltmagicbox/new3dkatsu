"""render a clip of the show to mp4 (fixed timestep, deterministic) with an offline audio mix.
  python -m live.tools.record --scene concert --start 37.5 --end 67.5 --cam 1 --size 960x540 --out out/demo.mp4
video frames are piped raw into ffmpeg; audio = song segment + crowd events (same schedule as realtime) + simple reverb.
"""
import argparse, os, subprocess, tempfile, time, wave, numpy as np
from live.core.window import Window
from live.core.camera import Camera
from live import app
from live.audio import crowd_synth
from live.audio.scene import crowd_events
from live.show import synth

def mix_audio(show, t0, t1, path, seat_eye):
    "offline stereo mix of what that seat would hear (rough: no HRTF, distance gain + reverb send)"
    sr = 44100
    with wave.open(synth.ensure(show)) as w: song = np.frombuffer(w.readframes(w.getnframes()), '<i2').reshape(-1, 2).astype(np.float32) / 32768
    a, b = int(t0 * sr), int(t1 * sr); out = np.zeros((b - a, 2), np.float32); seg = song[a:b]; out[:len(seg)] = seg
    dist = float(np.hypot(seat_eye[0], seat_eye[2] + 4)); direct = 25 / (25 + 0.55 * max(dist - 25, 0))
    out *= direct
    bank = crowd_synth.bank(); amb = bank['ambience']; k = np.arange(len(out)) % len(amb); out += amb[k] * 0.12
    rng = np.random.default_rng(0)
    for t, name, g, pan in crowd_events(show):
        if not (t0 - 3 <= t < t1): continue
        x = bank[name]; x = x if x.ndim == 2 else np.stack([x * rng.uniform(0.8, 1), x * rng.uniform(0.8, 1)], -1)
        i = int((t - t0) * sr); s0 = max(0, -i); i = max(i, 0); n = min(len(x) - s0, len(out) - i)
        if n > 0: out[i:i + n] += x[s0:s0 + n] * g * 0.5
    # arena reverb: convolve with a decaying noise tail (FFT), wetter when far
    ir_n = int(2.8 * sr); ir = rng.standard_normal((ir_n, 2)).astype(np.float32) * np.exp(-np.arange(ir_n) / sr * 2.4)[:, None]; ir[: int(0.03 * sr)] = 0
    wet = np.clip(0.25 + dist / 110, 0.25, 0.95) * 0.035
    L = len(out) + ir_n; F = 1 << int(np.ceil(np.log2(L)))
    rev = np.fft.irfft(np.fft.rfft(out, F, axis=0) * np.fft.rfft(ir, F, axis=0), F, axis=0)[:len(out)]
    out = out + rev * wet; out = np.tanh(out * 1.1) / np.tanh(1.1); out /= max(1.0, np.abs(out).max() * 1.05)
    with wave.open(path, 'wb') as w: w.setnchannels(2); w.setsampwidth(2); w.setframerate(sr); w.writeframes((out * 32767).astype('<i2').tobytes())

def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument('--start', type=float, default=37.5); ap.add_argument('--end', type=float, default=67.5)
    ap.add_argument('--cam', type=int, default=0); ap.add_argument('--size', default='960x540'); ap.add_argument('--fps', type=float, default=30)
    ap.add_argument('--eye'); ap.add_argument('--target'); ap.add_argument('--fov', type=float)   # free camera 'x,y,z' (use --eye=... for negatives)
    ap.add_argument('--out', default='out/demo.mp4'); ap.add_argument('--crf', type=int, default=24); ap.add_argument('--scene', default='concert'); ap.add_argument('--show', default=None)
    a = ap.parse_args(argv); W, H = (int(v) for v in a.size.split('x'))
    win = Window((W, H), visible=False, vsync=False)
    r, world, show, clock, _ = app.build((W, H), a.scene, a.show, audio=False)
    cam = Camera(); app.set_cam(cam, world, (a.cam or world.scene.get('camera', 1)) - 1, r)
    if a.eye: cam.look([float(v) for v in a.eye.split(',')], [float(v) for v in (a.target or '0,3,0').split(',')], a.fov)
    os.makedirs(os.path.dirname(a.out) or '.', exist_ok=True); tmp = tempfile.mkdtemp(); wav = os.path.join(tmp, 'mix.wav')
    mix_audio(show, a.start, a.end, wav, cam.eye); print('[record] audio mixed')
    ff = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(a.fps), '-i', '-', '-i', wav,
                           '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', str(a.crf), '-preset', 'medium', '-c:a', 'aac', '-b:a', '160k', '-shortest', a.out], stdin=subprocess.PIPE)
    dt = 1 / a.fps; h = world.history(a.start); clock.seek(max(0.0, min(a.start - 3.0, h if h is not None else a.start))); clock.playing = False
    while clock.t < a.start - 1e-6:   # warm up sims (crowd springs, confetti in flight)
        clock.t = min(a.start, clock.t + dt); ctx = app.step(world, show, clock, dt, cam); world.sim_only(r, ctx)
    n = int(round((a.end - a.start) * a.fps)); t_wall = time.perf_counter()
    for i in range(n):
        clock.t = a.start + i * dt; ctx = app.step(world, show, clock, dt, cam)
        r.render(world, cam, clock.t, ctx.beat); ff.stdin.write(r.read_ldr().tobytes())
        if i % 30 == 0: el = time.perf_counter() - t_wall; print(f'[record] {i}/{n} frames  t={clock.t:.1f}s  {el:.0f}s elapsed, eta {el / max(i, 1) * (n - i):.0f}s', flush=True)
    ff.stdin.close(); ff.wait(); print('[record] ->', a.out, f'{os.path.getsize(a.out) / 1e6:.1f} MB')

if __name__ == '__main__': main()
