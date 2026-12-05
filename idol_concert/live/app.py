"""entry. `uv run live [--scene laser]` (window)  |  `uv run live --scene laser --shot 42.0 --out out/a.png` (headless still)
scenes: data/scenes/*.json (concert, laser, vrm)

keys: 1-9 seats (RMB drag = look around, wheel = opera glasses zoom), 0 free cam (RMB look + WASDQE, shift fast),
      SPACE pause, LEFT/RIGHT seek 5s, [ ] exposure, B head sway, H haze, F5 reload shaders, P screenshot, ESC quit
"""
import argparse, os, time, numpy as np
from live.core.window import Window
from live.core.camera import Camera
from live.render.pipeline import Renderer
from live.world.world import World
from live.show.clock import Clock
from live.core.imgio import save_png

class Ctx:
    "per-frame context passed to every module"
    def __init__(s, **k): s.__dict__.update(k)

def build(size, scene='concert', show_name=None, audio=True):
    from live.show.show import Show
    from live import scenes
    cfg = scenes.load(scene); r = Renderer(*size)
    show = Show(show_name or cfg['show'])
    mods = scenes.create(r, show, cfg)
    world = World(r, mods, cfg['venue']); world.scene = cfg
    world.venue.cameras = cfg.get('cameras', []) + world.venue.cameras   # scene seats first (keys 1..)
    print(f'[scene] {scene}: {cfg.get("title", "")}  show={show.name}  modules={len(mods)}')
    for m in mods: getattr(m, 'init', lambda *a: None)(world, r)
    world.finalize(); r.build()
    clock = Clock(show.bpm, show.offset)
    player = None
    if audio:
        try:
            from live.audio.scene import AudioScene
            player = AudioScene(show, world.venue); clock.source = player
        except Exception as e: print('[audio] off:', e)
    return r, world, show, clock, player

def step(world, show, clock, dt, cam):
    cue = show.at(clock.t); beat = clock.beat4(cue.energy)
    ctx = Ctx(t=clock.t, dt=dt, beat=beat, cue=cue, show=show, eye=cam.eye, cam=cam); world.update(ctx); return ctx

def set_cam(cam, world, i, r=None):
    c = world.venue.cameras[i % len(world.venue.cameras)]; cam.look(c['eye'], c['target'], c['fov']); print('[cam]', i + 1, c['name'])
    if r is not None: r.exposure = c.get('exposure', 1.0)

def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument('--shot', type=float, nargs='*'); ap.add_argument('--cam', type=int, default=0); ap.add_argument('--scene', default='concert')
    ap.add_argument('--out', default='out/shot.png'); ap.add_argument('--size', default='1280x720'); ap.add_argument('--show', default=None, help='override the scene\'s show')
    ap.add_argument('--eye'); ap.add_argument('--target'); ap.add_argument('--fov', type=float)   # free camera override 'x,y,z'
    ap.add_argument('--warmup', type=float, default=3.0); ap.add_argument('--no-audio', action='store_true'); ap.add_argument('--fps', type=float, default=30)
    ap.add_argument('--frames', type=int, default=0, help='quit after N frames (smoke test)'); ap.add_argument('--start', type=float, default=0.0)
    a = ap.parse_args(argv); size = tuple(int(v) for v in a.size.split('x'))
    headless = a.shot is not None
    win = Window(size, 'live', visible=not headless, vsync=not headless)
    r, world, show, clock, player = build(size, a.scene, a.show, audio=not (headless or a.no_audio))
    cam = Camera(); set_cam(cam, world, (a.cam or world.scene.get('camera', 1)) - 1, r)
    if a.eye: cam.look([float(v) for v in a.eye.split(',')], [float(v) for v in (a.target or '0,3,0').split(',')], a.fov)
    if headless: return shots(a, r, world, show, clock, cam)

    free = [False]
    def seat(i): free[0] = False; set_cam(cam, world, i, r)
    km = win.keymap
    km['ESCAPE'] = win.close; km['SPACE'] = clock.toggle; km['F5'] = lambda: [p.check() or p.reload() for p in r.programs() + world_programs(world)]
    km['LEFT'] = lambda: clock.seek(clock.t - 5); km['RIGHT'] = lambda: clock.seek(clock.t + 5)
    km['LEFT_BRACKET'] = lambda: setattr(r, 'exposure', r.exposure / 1.2); km['RIGHT_BRACKET'] = lambda: setattr(r, 'exposure', r.exposure * 1.2)
    km['H'] = lambda: r.haze.__setitem__(0, 0.0 if r.haze[0] else 1.0); km['0'] = lambda: free.__setitem__(0, True)
    km['R'] = lambda: setattr(r, 'ssr_on', not r.ssr_on)
    km['B'] = lambda: setattr(cam, 'sway', 0.0 if cam.sway else 0.025)
    km['P'] = lambda: (os.makedirs('out', exist_ok=True), save_png(f'out/live_{int(time.time())}.png', r.read_ldr()), print('[shot] saved'))
    for i in range(9): km[str(i + 1)] = (lambda i=i: seat(i))
    player and player.play(); a.start and clock.seek(a.start)
    fps_t, fps_n, frame, cpu = time.perf_counter(), 0, 0, 0.0
    while win.alive() and not (a.frames and frame >= a.frames):
        frame += 1; c0 = time.perf_counter()
        dt = clock.tick(); w, h = win.size
        if free[0]: cam.fly(dt, win.held, win.take_mouse() if 'MOUSE_R' in win.held else (0, 0))
        elif 'MOUSE_R' in win.held: cam.fly(dt, set(), win.take_mouse())   # seat: turn your head, don't walk
        else: win.take_mouse()
        if win.scroll: cam.fov = float(np.clip(cam.fov * 0.9 ** win.scroll, 4, 80)); win.scroll = 0   # opera glasses
        ctx = step(world, show, clock, dt, cam); player and player.update(ctx)
        r.render(world, cam, clock.t, clock.beat4(show.at(clock.t).energy)); cpu += time.perf_counter() - c0; r.present(w, h); win.swap()
        fps_n += 1
        if time.perf_counter() - fps_t > 1.0:
            msg = f'live  t={clock.t:6.1f}s  bar={clock.beat / 4:5.1f}  {show.at(clock.t).section}  {fps_n / (time.perf_counter() - fps_t):.0f} fps  cpu {cpu / fps_n * 1000:.1f} ms  lights={r.nlights}'
            win.title(msg); a.frames and print(msg)
            fps_t, fps_n, cpu = time.perf_counter(), 0, 0.0
            for p in r.programs() + world_programs(world): p.check()   # hot reload when a .glsl changed

def world_programs(world): return [p for m in world.modules for p in getattr(m, 'programs', lambda: [])()]

def shots(a, r, world, show, clock, cam):
    "deterministic stills: simulate from t-warmup at fixed dt, then render. same t -> same picture."
    os.makedirs(os.path.dirname(a.out) or '.', exist_ok=True)
    times = a.shot or [30.0]
    for k, t in enumerate(times):
        dt = 1 / a.fps; h = world.history(t); clock.seek(max(0.0, min(t - a.warmup, h if h is not None else t))); clock.playing = False
        t0 = time.perf_counter()
        while clock.t < t - 1e-6:
            clock.t = min(t, clock.t + dt); ctx = step(world, show, clock, dt, cam)
            if hasattr(world, 'sim_only'): world.sim_only(r, ctx)
        step(world, show, clock, dt, cam); r.render(world, cam, clock.t, clock.beat4(show.at(clock.t).energy))
        out = a.out if len(times) == 1 else a.out.replace('.png', f'_{k:02d}.png')
        save_png(out, r.read_ldr()); print(f'[shot] t={t:.2f} -> {out}  ({time.perf_counter() - t0:.1f}s)')

if __name__ == '__main__': main()
