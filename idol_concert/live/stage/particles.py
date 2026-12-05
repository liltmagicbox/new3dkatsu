"""confetti / silver tape (銀テ) / sparks / flames / CO2 jets: one GPU particle buffer (fx/particles.comp).
cue keys: "confetti": <bar> fires the cannons once at that bar, "sparks": true runs the fountains,
          "flames": true (every beat) | "half" (beats 1,3) | "bar" (bar starts),  "co2": true (bar starts) | "beat"
flame units also emit warm flickering point lights (they light the stage and the front rows)."""
import numpy as np
from OpenGL.GL import glDrawArraysInstanced, glMemoryBarrier, GL_TRIANGLES, GL_TRIANGLE_STRIP, GL_SHADER_STORAGE_BARRIER_BIT, glEnable, glDisable, GL_CULL_FACE
from live.core import gpu
from live.core.gpu import Buffer, Program
from live.core.mathx import norm, f32, hexrgb, trs
from live.render.structs import LIGHT
from live.world.materials import ID

PART = np.dtype([('pos', '<f4', 4), ('vel', '<f4', 4), ('rot', '<f4', 4), ('info', '<f4', 4)])
B_PART = 10
NT, NC, NS, NF, NO = 2400, 7000, 6000, 5000, 3000   # tapes, confetti, sparks, flames, co2
RANGES = {0: (0, NT), 1: (NT, NC), 2: (NT + NC, NS), 3: (NT + NC + NS, NF), 4: (NT + NC + NS + NF, NO)}

class Particles:
    def __init__(s, show): s.show = show
    def init(s, world, r):
        s.n = NT + NC + NS + NF + NO; p = np.zeros(s.n, PART); p['pos'][:, 3] = -1
        s.buf = Buffer(p); s.head = {k: 0 for k in RANGES}; s.fired = set(); s.t_last = -1
        s.sim, s.paper, s.spark = Program('fx/particles.comp'), Program('fx/confetti.vert', 'fx/confetti.frag'), Program('fx/spark.vert', 'fx/spark.frag')
        s.sprite = Program('fx/sprite.vert', 'fx/sprite.frag')
        py = world.venue.cfg.get('pyro', {}); s.flames = np.array(py.get('flames', []), f32).reshape(-1, 3); s.co2 = np.array(py.get('co2', []), f32).reshape(-1, 3)
        s.flame_level = 0.0
        s.rng = np.random.default_rng(5); s.spark_src = np.array([[-13, 1.5, 0.2], [-7, 1.5, 0.2], [7, 1.5, 0.2], [13, 1.5, 0.2]], f32)
        s.cannons = np.array([[-14, 1.6, 0.6], [-8, 1.6, 0.6], [8, 1.6, 0.6], [14, 1.6, 0.6], [0, 1.6, 33], [-3, 13.5, -1.5], [3, 13.5, -1.5]], f32)
    def programs(s): return [s.sim, s.paper, s.spark, s.sprite]
    def history(s, t):
        "earliest time the sim must start from to look right at t (confetti stays in the air ~15 s)"
        bars = [c.get('confetti') for c in s.show.cues if c.get('confetti') is not None]
        ts = [s.show.bar_t(b) for b in bars if 0 <= t - s.show.bar_t(b) < 18]
        return min(ts) - 0.1 if ts else None
    def spawn(s, kind, P):
        base, cap = RANGES[kind]; k = len(P)
        if k > cap: P = P[:cap]; k = cap
        i0 = s.head[kind]; idx = (i0 + np.arange(k)) % cap; s.head[kind] = (i0 + k) % cap
        # contiguous runs -> 1-2 SubData calls
        cut = cap - i0
        if k <= cut: s.buf.write(P, (base + i0) * PART.itemsize)
        else: s.buf.write(P[:cut], (base + i0) * PART.itemsize); s.buf.write(P[cut:], base * PART.itemsize)
    def make(s, kind, n, src, vel, spread, life, colors):
        rng = s.rng; P = np.zeros(n, PART); i = rng.integers(0, len(src), n)
        P['pos'][:, :3] = src[i] + rng.normal(0, 0.15, (n, 3)); P['pos'][:, 3] = life * rng.uniform(0.7, 1.0, n)
        P['vel'][:, :3] = vel[i] + rng.normal(0, 1, (n, 3)) * spread; P['vel'][:, 3] = kind
        P['rot'][:, :3] = rng.uniform(0, 6.28, (n, 3)); P['rot'][:, 3] = 0; P['info'][:, :3] = colors[rng.integers(0, len(colors), n)]; P['info'][:, 3] = rng.random(n)
        return P
    def update(s, ctx):
        cue, t = ctx.cue, ctx.t
        if t < s.t_last - 0.5: s.fired = {b for b in s.fired if s.show.bar_t(b) < t}   # seek back: re-arm
        s.t_last = t; b = cue.get('confetti')
        if b is not None and b not in s.fired and 0 <= t - s.show.bar_t(b) < 1.0:
            s.fired.add(b)
            tgt = np.where(s.cannons[:, 2:3] > 20, [0, 16, 40], [0, 18, 24]); v = norm(tgt - s.cannons) * 21
            v[s.cannons[:, 1] > 10] = norm(np.array([[-1, 0.3, 1.0], [1, 0.3, 1.0]], f32)) * 10   # truss droppers
            silver, gold = np.array([0.92, 0.93, 0.96], f32), np.array([1.0, 0.78, 0.35], f32)
            s.spawn(0, s.make(0, NT, s.cannons, v, 2.2, 22.0, np.array([silver, silver, gold])))
            s.spawn(1, s.make(1, NC, s.cannons, v, 3.0, 20.0, np.concatenate([s.show.member_rgb, [silver]])))
        if cue.get('sparks') or (cue.get('confetti') is not None and 0 <= t - s.show.bar_t(cue['confetti']) < 3.5):
            n = int(min(ctx.dt, 0.05) * 1800)
            if n: s.spawn(2, s.make(2, n, s.spark_src, np.tile([0, 9.5, 0.8], (4, 1)).astype(f32), 1.2, 1.4, np.ones((1, 3), f32)))
        b, dt = ctx.beat[0], min(ctx.dt, 0.05)
        fl = cue.get('flames'); every = {True: 1, 'half': 2, 'bar': 4}.get(fl, 0)
        since = (b % every) * s.show.spb if every else 99   # seconds since the last firing beat
        s.flame_level = float(np.exp(-since * 3.0)) if since < 1.2 else 0.0
        if since < 0.35 and len(s.flames):   # a fire column: fast, buoyant, short lived
            n = int(dt * 2600); s.spawn(3, s.make(3, n, s.flames, np.tile([0, 12.0, 0], (len(s.flames), 1)).astype(f32), 0.9, 0.9, np.ones((1, 3), f32)))
        co = cue.get('co2'); every = {True: 4, 'beat': 1, 'bar': 4}.get(co, 0); since = (b % every) * s.show.spb if every else 99
        if since < 0.8 and len(s.co2):       # CO2 jet: white plume, heavy drag
            n = int(dt * 1500); s.spawn(4, s.make(4, n, s.co2, np.tile([0, 17.0, 0], (len(s.co2), 1)).astype(f32), 1.4, 2.6, np.ones((1, 3), f32)))
        s.ctx = ctx
    def simulate(s, r, ctx=None):
        ctx = ctx or s.ctx; s.buf.ssbo(B_PART)
        s.sim.use().set('u_dt', float(ctx.dt)).set('u_time', float(ctx.t)).set('u_count', s.n); s.sim.dispatch(s.n); glMemoryBarrier(GL_SHADER_STORAGE_BARRIER_BIT)
    def prepass(s, r): s.simulate(r)
    def opaque(s, r):
        s.buf.ssbo(B_PART); gpu.empty_vao(); glDisable(GL_CULL_FACE); p = s.paper.use()
        p.set('u_base', 0).set('u_segs', 8).set('u_len', 1.1).set('u_wid', 0.035).set('u_metal', 1.0).set('u_rough', 0.22); glDrawArraysInstanced(GL_TRIANGLE_STRIP, 0, 18, NT)
        p.set('u_base', NT).set('u_segs', 1).set('u_len', 0.06).set('u_wid', 0.06).set('u_metal', 0.0).set('u_rough', 0.6); glDrawArraysInstanced(GL_TRIANGLE_STRIP, 0, 4, NC)
        glEnable(GL_CULL_FACE)
    def additive(s, r):
        s.buf.ssbo(B_PART); gpu.empty_vao(); s.spark.use().set('u_base', NT + NC); glDrawArraysInstanced(GL_TRIANGLES, 0, 6, NS)
        s.sprite.use().set('u_base', RANGES[3][0]); glDrawArraysInstanced(GL_TRIANGLES, 0, 6, NF + NO)   # flames + co2 are contiguous
    def lights(s):
        if s.flame_level < 0.02 or not len(s.flames): return None
        L = np.zeros(len(s.flames), LIGHT); L['pos'][:, :3] = s.flames + [0, 2.5, 0.4]; L['pos'][:, 3] = 45
        flick = 0.8 + 0.2 * np.sin(s.ctx.t * 37 + np.arange(len(s.flames)) * 2.1)
        L['col'][:, :3] = np.array([1.0, 0.55, 0.18], f32) * 1500 * s.flame_level * flick[:, None]; L['cone'][:, 2] = 0.6
        return L

