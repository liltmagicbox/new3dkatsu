"""lasers (CPU patterns -> SSBO ribbons), confetti / silver tape / sparks (GPU particles), audience blinders.
particles are spawned by cues: "confetti": <bar> fires cannons once at that bar; "sparks": true runs fountains.
"""
import numpy as np
from OpenGL.GL import glDrawArraysInstanced, glMemoryBarrier, GL_TRIANGLES, GL_TRIANGLE_STRIP, GL_SHADER_STORAGE_BARRIER_BIT, glEnable, glDisable, GL_CULL_FACE
from live import gpu
from live.gpu import Buffer, Program
from live.mathx import norm, f32, hexrgb
from live.render.structs import LIGHT

LASER = np.dtype([('a', '<f4', 4), ('b', '<f4', 4), ('col', '<f4', 4)])
PART = np.dtype([('pos', '<f4', 4), ('vel', '<f4', 4), ('rot', '<f4', 4), ('info', '<f4', 4)])
B_LASER, B_PART = 9, 10
NT, NC, NS = 2400, 7000, 6000   # tapes, confetti, sparks

class Lasers:
    def __init__(s, show): s.show = show
    def init(s, world, r):
        s.src = np.array([[-12, 12.2, -1.3], [-5, 12.2, -1.3], [5, 12.2, -1.3], [12, 12.2, -1.3], [-9, 1.75, -0.4], [9, 1.75, -0.4]], f32)
        s.prog = Program('laser.vert', 'laser.frag'); s.beams = None
    def programs(s): return [s.prog]
    def update(s, ctx):
        cue = ctx.cue; pat = cue.get('laser'); s.beams = None
        if not pat: return
        t, b, e = ctx.t, ctx.beat[0], ctx.beat[3]; col = hexrgb(cue.get('laser_color', '#00ff60'))
        if pat == 'fan':
            n = 7; k = np.linspace(-1, 1, n, dtype=f32)
            az = k[None, :] * 0.75 + 0.15 * np.sin(t * 0.8 + np.arange(len(s.src))[:, None])
            el = np.where(s.src[:, 1:2] > 5, -0.12 + 0.1 * np.sin(b * np.pi / 2), 0.35 + 0.12 * np.sin(b * np.pi / 2))   # truss: just over heads, floor: upward
            d = np.stack([np.sin(az) * np.cos(el), np.sin(el) * np.ones_like(az), np.cos(az) * np.cos(el)], -1)
        else:   # tunnel: a rotating cone of beams toward the back of the hall
            n = 14; a = np.linspace(0, 2 * np.pi, n, endpoint=False, dtype=f32)[None, :] + t * 1.2 + np.arange(len(s.src))[:, None]
            axis = norm(np.array([0, 9, 70], f32) - s.src)[:, None, :]; up = np.array([0, 1, 0], f32); u = norm(np.cross(axis, up)); v = np.cross(u, axis)
            r = 0.16 + 0.05 * np.sin(b * np.pi / 2); d = norm(axis + r * (np.cos(a)[..., None] * u + np.sin(a)[..., None] * v))
        d = d.reshape(-1, 3); a0 = np.repeat(s.src, n, 0); L = 95.0
        lz = np.zeros(len(d), LASER); lz['a'][:, :3] = a0; lz['b'][:, :3] = a0 + d * L; lz['col'][:, :3] = col * 0.75 * (0.6 + 0.4 * e)
        s.beams = lz
    def additive(s, r):
        if s.beams is None: return
        o, n = r.ring.push(s.beams); r.ring.buf.ssbo(B_LASER, o, n); s.prog.use(); gpu.empty_vao(); glDrawArraysInstanced(GL_TRIANGLES, 0, 6, len(s.beams))

class Particles:
    def __init__(s, show): s.show = show
    def init(s, world, r):
        s.n = NT + NC + NS; p = np.zeros(s.n, PART); p['pos'][:, 3] = -1
        s.buf = Buffer(p); s.head = {0: 0, 1: 0, 2: 0}; s.fired = set(); s.t_last = -1
        s.sim, s.paper, s.spark = Program('particles.comp'), Program('confetti.vert', 'confetti.frag'), Program('spark.vert', 'spark.frag')
        s.rng = np.random.default_rng(5); s.spark_src = np.array([[-13, 1.5, 0.2], [-7, 1.5, 0.2], [7, 1.5, 0.2], [13, 1.5, 0.2]], f32)
        s.cannons = np.array([[-14, 1.6, 0.6], [-8, 1.6, 0.6], [8, 1.6, 0.6], [14, 1.6, 0.6], [0, 1.6, 33], [-3, 13.5, -1.5], [3, 13.5, -1.5]], f32)
    def programs(s): return [s.sim, s.paper, s.spark]
    def history(s, t):
        "earliest time the sim must start from to look right at t (confetti stays in the air ~15 s)"
        bars = [c.get('confetti') for c in s.show.cues if c.get('confetti') is not None]
        ts = [s.show.bar_t(b) for b in bars if 0 <= t - s.show.bar_t(b) < 18]
        return min(ts) - 0.1 if ts else None
    def spawn(s, kind, P):
        base, cap = {0: (0, NT), 1: (NT, NC), 2: (NT + NC, NS)}[kind]; k = len(P)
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
        s.buf.ssbo(B_PART); s.spark.use().set('u_base', NT + NC); gpu.empty_vao(); glDrawArraysInstanced(GL_TRIANGLES, 0, 6, NS)

class Blinders:
    "warm 2-lite blinders on the front truss, facing the audience: flash on hits"
    def __init__(s, show): s.show = show
    def init(s, world, r):
        x = np.array([-15, -10.5, -6, 6, 10.5, 15], f32); s.pos = np.stack([x, np.full(6, 11.6), np.full(6, -0.9)], -1); s.level = 0.0
    def update(s, ctx):
        b, cue = ctx.beat[0], ctx.cue; hit = 0.0
        if ctx.cue.section.startswith('chorus') and ctx.cue.sec_bar < 0.5: hit = np.exp(-(b % 4) * 4)   # the drop into the chorus
        if cue.get('blinder') and (b % 4) < 1.0: hit = np.exp(-(b % 4) * 5)
        if cue.get('confetti') is not None and 0 <= ctx.t - s.show.bar_t(cue['confetti']) < 0.6: hit = 1.0
        s.level = hit
    def opaque(s, r):
        from live.mathx import trs; from live.scene.materials import ID
        M = trs(s.pos, None, [0.75, 0.38, 0.22]); lens = trs(s.pos + [0, 0, 0.115], None, [0.62, 0.26, 0.01])
        warm = np.array([[1.0, 0.62, 0.3, 0.02 + 60 * s.level]] * 6, f32)
        r.draw_dynamic([('box', M, ID['fixture_body'], None), ('box', lens, ID['lens'], warm)])
    def lights(s):
        if s.level < 0.02: return None
        L = np.zeros(6, LIGHT); L['pos'][:, :3] = s.pos; L['pos'][:, 3] = 80; L['dir'][:, :3] = norm(np.array([0, -0.45, 1], f32)); L['dir'][:, 3] = 1
        L['col'][:, :3] = np.array([1.0, 0.62, 0.3], f32) * 9000 * s.level; L['col'][:, 3] = 0.15; L['cone'] = (np.cos(0.75), np.cos(0.45), 0.3, 0)
        return L
