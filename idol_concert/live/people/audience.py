"""audience + penlights. CPU: initial traits (numpy RNG). GPU: everything per frame (crowd_sim.comp).
bodies/arms: MDI from the mesh pool with crowd.vert. penlights: instanced ribbons (pen.vert), additive.
"""
import numpy as np
from OpenGL.GL import glMemoryBarrier, glDrawArraysInstanced, GL_SHADER_STORAGE_BARRIER_BIT, GL_TRIANGLES
from live.core import gpu, geom
from live.core.gpu import Buffer, Program, draw_indirect
from live.core.mathx import hexrgb, f32

FAN = np.dtype([(k, '<f4', 4) for k in ('pos', 'face', 'traits', 'oshi', 'st', 'st2', 'col', 'look')])
POSE = np.dtype([(k, '<f4', 4) for k in ('h0', 't0', 'h1', 't1', 'col', 'body')])
B_FAN, B_POSE = 6, 8
STYLE = {'sway': 0, 'beat': 1, 'beat2': 2, 'hold': 3}
SHIRTS = np.array([hexrgb(c) for c in ('#15151a', '#1c1f2a', '#2a2a2e', '#8a8a8e', '#202a40', '#3a1a28', '#b05078', '#40609a', '#141414', '#a08a30')], f32)
SHIRT_P = np.array([18, 14, 12, 8, 10, 6, 6, 5, 16, 3], f32)

class Audience:
    def __init__(s, show, density=1.0, seed=1):
        s.show, s.density, s.seed = show, density, seed
    def init(s, world, r):
        rng = np.random.default_rng(s.seed); seats = world.venue.seats
        if s.density < 1: seats = seats[rng.random(len(seats)) < s.density]
        for c in world.venue.cameras:   # that's where *you* stand
            e = np.array(c['eye'], f32); seats = seats[(np.hypot(seats[:, 0] - e[0], seats[:, 2] - e[2]) > 1.1) | (np.abs(seats[:, 1] - e[1]) > 2.5)]
        n = s.n = len(seats); f = np.zeros(n, FAN)
        jit = rng.normal(0, 0.06, (n, 3)) * [1, 0, 1]
        f['pos'][:, :3] = seats + jit; f['pos'][:, 3] = np.clip(rng.normal(1.62, 0.075, n), 1.45, 1.85)
        look_at = np.where(seats[:, 2:3] > 37, [0, 0, -4], [0, 0, -2]) + rng.normal(0, 2.5, (n, 3)) * [1, 0, 0.3]
        fw = look_at - seats; fw[:, 1] = 0; fw /= np.linalg.norm(fw, axis=1, keepdims=True)
        f['face'][:, 0], f['face'][:, 2], f['face'][:, 3] = fw[:, 0], fw[:, 2], rng.random(n)
        ent = rng.beta(2.2, 1.6, n)   # enthusiasm: most are into it, some are just watching
        f['traits'] = np.stack([rng.normal(0.08, 0.05, n) - 0.03 * ent, np.clip(rng.normal(1.0, 0.25, n), 0.4, 1.6), ent, rng.random(n)], -1)
        w = np.array([1.25, 1.0, 1.1, 0.8, 0.85][:len(s.show.members)]); oshi = rng.choice(len(w), n, p=w / w.sum())
        f['oshi'][:, :3] = s.show.member_rgb[oshi]
        f['look'][:, :3] = SHIRTS[rng.choice(len(SHIRTS), n, p=SHIRT_P / SHIRT_P.sum())] * rng.uniform(0.7, 1.1, (n, 1))
        f['look'][:, 3] = rng.random(n) < 0.3   # two penlights
        f['st2'][:, 0] = 0.6
        s.fans, s.poses = Buffer(f, dynamic=False), Buffer(n * POSE.itemsize, dynamic=False)
        s.sim, s.body, s.pen = Program('crowd/crowd_sim.comp'), Program('crowd/crowd.vert', 'crowd/crowd.frag'), Program('crowd/pen.vert', 'crowd/pen.frag')
        r.pool.add('person', geom.orient(geom.merge([geom.transform(geom.capsule(8, 2, 0.24, 0.17), _T(0, 0.45, 0, 1.0, 1.0, 0.75)),
                                                     geom.transform(geom.sphere(8, 6), _T(0, 0.92, 0, 0.1, 0.12, 0.11))])))
        r.pool.add('arm', geom.orient(geom.cylinder(6, True, 1.0, 0.8)))   # y in [0,1], tapers to the hand
        s.prev, s.cur, s.change_t = (0, np.ones(3, f32)), (0, np.ones(3, f32)), -99.0
        s.bright = 14.0
        print(f'[audience] {n} fans, {int(f["look"][:, 3].sum()) + n} penlights')
    def programs(s): return [s.sim, s.body, s.pen]

    def update(s, ctx):
        cue = ctx.cue; p = cue.get('penlight', 'oshi')
        mode, col = (0, np.ones(3, f32)) if p == 'oshi' else (2, np.ones(3, f32)) if p == 'rainbow' else (1, hexrgb(p))
        if mode != s.cur[0] or not np.allclose(col, s.cur[1]): s.prev, s.cur, s.change_t = s.cur, (mode, col), ctx.t
        if ctx.t < s.change_t: s.change_t = ctx.t - 10   # seek backwards: no stale delay
        s.ctx = ctx

    def simulate(s, r, ctx=None):
        ctx = ctx or s.ctx; cue = ctx.cue; sp = s.sim
        s.fans.ssbo(B_FAN); s.poses.ssbo(B_POSE); sp.use()
        sp.set('u_time', float(ctx.t)).set('u_dt', float(min(ctx.dt, 0.05))).set('u_beat', float(ctx.beat[0])).set('u_bps', s.show.bpm / 60).set('u_energy', float(ctx.beat[3]))
        sp.set('u_cue_time', float(ctx.t - s.change_t)).set('u_style', STYLE.get(cue.get('penstyle', 'beat'), 1)).set('u_mode', s.cur[0]).set('u_prev_mode', s.prev[0])
        sp.set('u_color', s.cur[1]).set('u_prev_color', s.prev[1]).set('u_count', s.n).set('u_nmembers', len(s.show.members))
        for i, c in enumerate(s.show.member_rgb[:8]): sp.set(f'u_members[{i}]', c)
        sp.dispatch(s.n); glMemoryBarrier(GL_SHADER_STORAGE_BARRIER_BIT)
    def prepass(s, r): s.simulate(r)

    def opaque(s, r):
        if r.view != 'main': return   # IMAG camera sits above the crowd
        s.fans.ssbo(B_FAN); s.poses.ssbo(B_POSE); s.body.use()
        cmd = r.pool.cmds([('person', s.n)]); o, _ = r.ring.push(cmd); s.body.set('u_part', 0); draw_indirect(r.pool, r.ring.buf, 1, o)
        cmd = r.pool.cmds([('arm', s.n * 2)]); o, _ = r.ring.push(cmd); s.body.set('u_part', 1); draw_indirect(r.pool, r.ring.buf, 1, o)
    def additive(s, r):
        if r.view != 'main': return
        s.poses.ssbo(B_POSE); s.pen.use().set('u_bright', s.bright); gpu.empty_vao(); glDrawArraysInstanced(GL_TRIANGLES, 0, 6, s.n * 2)
    def glow(s):
        "rough average penlight color for room ambient"
        return s.cur[1] if s.cur[0] == 1 else s.show.member_rgb.mean(0)

def _T(x, y, z, sx, sy, sz):
    m = np.eye(4, dtype=f32); m[:3, :3] = np.diag([sx, sy, sz]); m[:3, 3] = (x, y, z); return m
