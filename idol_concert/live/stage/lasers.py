"""lasers: projector groups from the venue json ("lasers"), patterns are vectorized functions -> beam directions.
a laser is collimated (no 1/d^2 along its length) and mm thin: drawn as a min-pixel ribbon whose brightness comes
from haze scattering (HG phase: aimed at you = blinding). where a beam hits the hall it leaves a bright dot.

cue keys
  laser:        "fan"  |  [["liquid_sky", "front_truss"], ["crossfire", "balcony"], ...]  |  null
  laser_color:  "#hex" | ["#a", "#b", ...] | "rainbow" | "members"
  laser_speed:  1.0     laser_pulse: true (flash on the beat)     laser_chase: true (beams blink in sequence)
patterns: fan sheet liquid_sky tunnel cone scan wave starburst crossfire rain
"""
import numpy as np
from OpenGL.GL import glDrawArraysInstanced, GL_TRIANGLES
from live.core import gpu
from live.core.gpu import Program
from live.core.mathx import norm, f32, hexrgb, trs, dir_to_rot
from live.world.materials import ID

LASER = np.dtype([('a', '<f4', 4), ('b', '<f4', 4), ('col', '<f4', 4)])   # a.w: 1 = draw hit dot
B_LASER = 9
UP = np.array([0, 1, 0], f32)

def hsv(h): return np.clip(np.abs((h[..., None] + np.array([0, 2 / 3, 1 / 3])) % 1 * 6 - 3) - 1, 0, 1).astype(f32) ** 2.2

class Rig:
    "emitter frame: fwd = horizontal toward the audience center, right, up"
    def __init__(s, pos):
        s.pos = np.asarray(pos, f32); f = np.array([0, 0, 38], f32) - s.pos; f[:, 1] = 0
        s.fwd = norm(np.where(np.linalg.norm(f, axis=1, keepdims=True) < 1, [0, 0, 1], f)).astype(f32); s.right = norm(np.cross(s.fwd, UP)).astype(f32)
    def dirs(s, az, el):
        "az/el (E,n) relative to the emitter frame -> (E,n,3)"
        ce = np.cos(el)[..., None]
        return (s.fwd[:, None] * (np.cos(az)[..., None] * ce) + s.right[:, None] * (np.sin(az)[..., None] * ce) + UP * np.sin(el)[..., None]).astype(f32)
    def cone(s, axis, r, a):
        "rays on a cone around axis (E,3) with radius r at angles a (E,n)"
        u = norm(np.cross(axis, UP)); v = np.cross(u, axis)
        return norm(axis[:, None] + r * (np.cos(a)[..., None] * u[:, None] + np.sin(a)[..., None] * v[:, None]))

def k_(n): return np.linspace(-1, 1, n, dtype=f32)

# ---------------------------------------------------------------- patterns: (rig, t, b, sp) -> (E,n,3)
def p_fan(R, t, b, sp):
    k = k_(9); e = np.arange(len(R.pos))[:, None]
    az = k[None] * 0.75 + 0.15 * np.sin(t * 0.8 * sp + e); hi = R.pos[:, 1:2] > 5
    el = np.where(hi, -0.12, 0.35) + np.where(hi, 0.1, 0.12) * np.sin(b * np.pi / 2) * np.ones_like(az)
    return R.dirs(az, el)
def p_sheet(R, t, b, sp):
    k = k_(28); az = np.broadcast_to(k[None] * 0.85, (len(R.pos), 28)); el = (-0.06 + 0.16 * np.sin(t * 0.55 * sp))[..., None] * np.ones_like(az)
    return R.dirs(az, el)
def p_liquid_sky(R, t, b, sp):
    k = k_(34); az = np.broadcast_to(k[None] * 1.15, (len(R.pos), 34))
    el = np.arctan2(7.5 - R.pos[:, 1:2], 42.0) + 0.022 * np.sin(k[None] * 9 + t * 2.4 * sp) + 0.012 * np.sin(k[None] * 23 - t * 3.1 * sp)
    return R.dirs(az, el)
def p_tunnel(R, t, b, sp):
    a = np.linspace(0, 2 * np.pi, 16, endpoint=False, dtype=f32)[None] + t * 1.2 * sp + np.arange(len(R.pos))[:, None]
    return R.cone(norm(np.array([0, 9, 72], f32) - R.pos), 0.16 + 0.05 * np.sin(b * np.pi / 2), a)
def p_cone(R, t, b, sp):
    a = np.linspace(0, 2 * np.pi, 24, endpoint=False, dtype=f32)[None] + t * 0.25 * sp
    return R.cone(norm(np.array([0, 3.5, 40], f32) - R.pos), 0.10 + 0.07 * np.abs(np.sin(b * np.pi / 2)), np.broadcast_to(a, (len(R.pos), 24)))
def p_scan(R, t, b, sp):
    j = np.arange(3, dtype=f32)[None]; e = np.arange(len(R.pos))[:, None]
    az = 0.95 * np.sin(t * 2.2 * sp + e * 1.7 + j * 0.45); el = (-0.06 + 0.09 * (np.floor(b) % 4))[..., None] * np.ones_like(az) + np.where(R.pos[:, 1:2] < 5, 0.25, 0)
    return R.dirs(az, el)
def p_wave(R, t, b, sp):
    k = k_(14); az = np.broadcast_to(k[None] * 0.8, (len(R.pos), 14)); el = np.where(R.pos[:, 1:2] < 5, 0.3, -0.05) + 0.17 * np.sin(k[None] * np.pi * 1.5 - t * 3.0 * sp)
    return R.dirs(az, el)
def p_starburst(R, t, b, sp):
    a = np.linspace(0, 2 * np.pi, 18, endpoint=False, dtype=f32)[None] + t * 0.45 * sp + np.arange(len(R.pos))[:, None] * 0.3
    sp_ = (np.cos(a)[..., None] * R.right[:, None] + np.sin(a)[..., None] * UP); return norm(R.fwd[:, None] * 0.65 + sp_)
def p_crossfire(R, t, b, sp):
    j = np.arange(4, dtype=f32)[None]; e = np.arange(len(R.pos))[:, None]
    tgt = np.stack([-np.sign(R.pos[:, 0:1] + 1e-3) * (18 + 6 * np.sin(t * 0.3 * sp + e)) * np.ones_like(j), 5.5 + 2.5 * np.sin(t * 0.9 * sp + j + e) ,
                    32 + 22 * np.sin(t * 0.35 * sp + j * 0.9 + e * 1.3)], -1)
    return norm(tgt - R.pos[:, None])
def p_rain(R, t, b, sp):
    j = np.arange(10, dtype=f32)[None]; e = np.arange(len(R.pos))[:, None]
    return norm(np.stack([0.16 * np.sin(j * 1.7 + e + t * 0.7 * sp), -np.ones_like(j * e), 0.16 * np.cos(j * 2.3 + e * 0.6 + t * 0.5 * sp)], -1))
PATTERNS = {k[2:]: v for k, v in globals().items() if k.startswith('p_')}

class Lasers:
    def __init__(s, show, rig=None):
        s.show, s.rig_names = show, rig
    def init(s, world, r):
        groups = {k: v for k, v in world.venue.cfg.get('lasers', {}).items() if not k.startswith('_')}
        if s.rig_names: groups = {k: v for k, v in groups.items() if k in s.rig_names}
        s.groups = {k: Rig(v) for k, v in groups.items()}
        c = world.venue.cfg['hall']; s.box = (np.array([c['x'][0], 0.0, c['z'][0]], f32), np.array([c['x'][1], c['height'] - 1.0, c['z'][1]], f32))
        st = world.venue.cfg['stage']; s.deck = (st['h'], st['w'] / 2, -st['d'])
        s.prog, s.dot = Program('stage/laser.vert', 'stage/laser.frag'), Program('stage/laserdot.vert', 'stage/laserdot.frag'); s.beams = None; s.lens = {}
        print(f'[lasers] {sum(len(g.pos) for g in s.groups.values())} projectors in {list(s.groups)}')
    def programs(s): return [s.prog, s.dot]

    def hit(s, p, d):
        "distance to the hall box / stage deck along each ray (vectorized slab test, from inside)"
        lo, hi = s.box; inv = 1 / np.where(np.abs(d) < 1e-6, 1e-6, d)
        t = np.minimum.reduce([np.where(d[..., i] > 0, (hi[i] - p[..., i]) * inv[..., i], (lo[i] - p[..., i]) * inv[..., i]) for i in range(3)])
        h, hw, dz = s.deck; td = (h - p[..., 1]) * inv[..., 1]; q = p + d * td[..., None]
        on = (td > 0.05) & (np.abs(q[..., 0]) < hw) & (q[..., 2] > dz) & (q[..., 2] < 28) & (p[..., 1] > h)
        return np.where(on, np.minimum(t, td), t)

    def colors(s, spec, n_e, n, t):
        e, j = np.meshgrid(np.arange(n_e), np.arange(n), indexing='ij')
        if spec == 'rainbow': return hsv((j / max(n, 1) + e * 0.13 + t * 0.18) % 1)
        if spec == 'members': pal = s.show.member_rgb
        else: pal = np.array([hexrgb(c) for c in (spec if isinstance(spec, list) else [spec])], f32)
        return pal[(e + j) % len(pal)]

    def update(s, ctx):
        cue = ctx.cue; spec = cue.get('laser'); s.beams = None; s.lens = {}
        if not spec: return
        pairs = [[spec, g] for g in s.groups] if isinstance(spec, str) else [p for p in spec if p[1] in s.groups]
        t, b, en, ph = ctx.t, ctx.beat[0], ctx.beat[3], ctx.beat[2]; sp = cue.get('laser_speed', 1.0); out = []
        for pat, g in pairs:
            R = s.groups[g]; d = PATTERNS[pat](R, t, b, sp); E, n = d.shape[:2]
            col = s.colors(cue.get('laser_color', '#00ff60'), E, n, t) * (0.5 * (0.6 + 0.4 * en))
            if cue.get('laser_pulse'): col = col * (0.35 + 0.9 * np.exp(-ph * 5))
            if cue.get('laser_chase'): col = col * (((np.arange(n)[None] + np.arange(E)[:, None] * 2 + int(b * 2)) % 4) == 0)[..., None]
            a = np.broadcast_to(R.pos[:, None], d.shape); L = s.hit(a, d)
            lz = np.zeros(E * n, LASER); lz['a'][:, :3] = a.reshape(-1, 3); lz['a'][:, 3] = 1; lz['b'][:, :3] = (a + d * L[..., None]).reshape(-1, 3)
            lz['col'][:, :3] = col.reshape(-1, 3); out.append(lz); s.lens[g] = col.mean(1)
        s.beams = np.concatenate(out) if out else None

    def opaque(s, r):
        "projector bodies; aperture glows with the beam color"
        P, F, T = [], [], []
        for g, R in s.groups.items():
            P.append(R.pos); F.append(R.fwd); T.append(np.c_[s.lens.get(g, np.zeros((len(R.pos), 3), f32)), np.full(len(R.pos), 3.0)])
        P, F, T = np.concatenate(P), np.concatenate(F), np.concatenate(T).astype(f32)
        Rm = dir_to_rot(-F); body = trs(P, Rm, [0.32, 0.36, 0.22]); ap = trs(P + F * 0.185, Rm, [0.12, 0.012, 0.06])
        r.draw_dynamic([('box', body, ID['fixture_body'], None), ('box', ap, ID['lens'], T)])

    def additive(s, r):
        if s.beams is None: return
        o, n = r.ring.push(s.beams); r.ring.buf.ssbo(B_LASER, o, n); gpu.empty_vao()
        s.prog.use(); glDrawArraysInstanced(GL_TRIANGLES, 0, 6, len(s.beams))
        s.dot.use(); glDrawArraysInstanced(GL_TRIANGLES, 0, 6, len(s.beams))
