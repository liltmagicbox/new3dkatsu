"""strobes: white xenon-style flashes on the trusses / towers / stage edge.
cue keys: "strobe": Hz (0 or null = off), "strobe_mode": "sync" (whole room) | "random" (sparkle)
deterministic in t: the same time always gives the same flash pattern (stills, video)."""
import numpy as np
from live.core.mathx import norm, f32, trs, dir_to_rot
from live.render.structs import LIGHT
from live.world.materials import ID

class Strobes:
    def __init__(s, show): s.show = show
    def init(s, world, r):
        s.pos = np.array(world.venue.cfg.get('strobes', {}).get('pos', []), f32); n = len(s.pos)
        aim = np.where(s.pos[:, 1:2] > 3, [0, 1.5, 22], [0, 9, 30]) if n else np.zeros((0, 3))
        s.dir = norm(aim - s.pos).astype(f32); s.level = np.zeros(n, f32)
    def update(s, ctx):
        hz = ctx.cue.get('strobe') or 0; n = len(s.pos)
        if not hz or not n: s.level[:] = 0; return
        k = np.floor(ctx.t * hz)
        if ctx.cue.get('strobe_mode', 'sync') == 'random':
            h = np.sin((k * 12.9898 + np.arange(n) * 78.233)) * 43758.5453; s.level = ((h - np.floor(h)) < 0.3).astype(f32)
        else: s.level = np.full(n, float((ctx.t * hz) % 1 < 0.28), f32)
    def lights(s):
        on = s.level > 0
        if not on.any(): return None
        L = np.zeros(int(on.sum()), LIGHT); L['pos'][:, :3] = s.pos[on]; L['pos'][:, 3] = 90; L['dir'][:, :3] = s.dir[on]; L['dir'][:, 3] = 1
        L['col'][:, :3] = np.array([1.0, 0.97, 0.93], f32) * 14000; L['col'][:, 3] = 0.05; L['cone'] = (np.cos(0.95), np.cos(0.5), 0.25, 0)
        return L
    def opaque(s, r):
        if not len(s.pos): return
        R = dir_to_rot(-s.dir); body = trs(s.pos, R, [0.55, 0.2, 0.18]); lens = trs(s.pos + s.dir * 0.1, R, [0.46, 0.012, 0.12])
        t = np.c_[np.ones((len(s.pos), 3), f32), 0.05 + 120 * s.level].astype(f32)
        r.draw_dynamic([('box', body, ID['fixture_body'], None), ('box', lens, ID['lens'], t)])
