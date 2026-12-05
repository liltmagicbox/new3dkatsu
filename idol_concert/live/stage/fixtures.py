"""moving heads. one SoA table, presets are vectorized functions of (t, beat, table) -> target directions.
  table  -> lights SSBO (surface lighting)  +  beams SSBO (volumetric)  +  fixture body instances (dynamic MDI)
heads move with finite speed toward the preset target (exponential approach) -> cue changes look like real heads swinging.
"""
import numpy as np
from live.core.gpu import Buffer, Program, draw_indirect
from live.core.mathx import norm, trs, dir_to_rot, ry, f32, hexrgb, gpu_mat
from live.render.structs import LIGHT
from live.world.materials import ID

BEAM = np.dtype([('M', '<f4', (4, 4)), ('apex', '<f4', 4), ('dir', '<f4', 4), ('col', '<f4', 4), ('cone', '<f4', 4)])
B_BEAM = 5
#        half angle out/in (rad),  intensity, beam visibility, lens radius
KIND = {'beam': (0.030, 0.012, 1400.0, 1.0, 0.09), 'spot': (0.11, 0.06, 2200.0, 0.55, 0.12), 'wash': (0.36, 0.18, 2600.0, 0.10, 0.16),
        'follow': (0.055, 0.045, 5200.0, 0.35, 0.10)}

class Fixtures:
    def __init__(s, show, venue=None):
        s.show = show; s.rows = []
    def init(s, world, r):
        v = world.venue; c = v.cfg; h = c['stage']['h']; rows = []
        def line(p0, p1, n, kind, hang=-1, rig=0): t = np.linspace(0, 1, n); rows.append((np.asarray(p0, f32) + (np.asarray(p1, f32) - p0) * t[:, None], kind, hang, rig))
        for k, (name, pts) in enumerate(v.fixture_mounts):
            if name == 'ring': rows.append((pts, 'beam', -1, 3))
            elif k == 0: line(pts[0] + [0.8, 0, 0], pts[1] - [0.8, 0, 0], 12, 'beam', -1, 0)
            elif k == 1: line(pts[0] + [0.8, 0, 0], pts[1] - [0.8, 0, 0], 10, 'spot', -1, 1)
            elif k == 2: line(pts[0] + [0.8, 0, 0], pts[1] - [0.8, 0, 0], 10, 'beam', -1, 2)
        line([-11, h + 0.25, -12.3], [11, h + 0.25, -12.3], 10, 'beam', 1, 4)          # floor row behind the riser, shooting up
        line([-14.3, h + 0.25, -0.6], [-9.5, h + 0.25, -0.6], 3, 'beam', 1, 5); line([9.5, h + 0.25, -0.6], [14.3, h + 0.25, -0.6], 3, 'beam', 1, 5)
        line([-14, 12.1, -1.2], [14, 12.1, -1.2], 6, 'wash', -1, 6)                     # front wash on the front truss
        rows.append((np.array([[-14, 13.2, 40], [0, 15.0, 52.5], [14, 13.2, 40]], f32), 'follow', -1, 7))   # follow spots (FOH)
        P = np.concatenate([r[0] for r in rows]); n = s.n = len(P)
        s.pos = P.astype(f32); s.kind = np.concatenate([[r[1]] * len(r[0]) for r in rows]); s.hang = np.concatenate([np.full(len(r[0]), r[2], f32) for r in rows])
        s.rig = np.concatenate([np.full(len(r[0]), r[3]) for r in rows]); s.k = np.concatenate([np.arange(len(r[0])) for r in rows])
        s.u = np.concatenate([np.linspace(-1, 1, len(r[0])) for r in rows]).astype(f32)   # -1..1 along its rig
        kk = np.array([KIND[k] for k in s.kind], f32); s.half_out, s.half_in, s.power, s.vis, s.lens = kk.T
        s.pivot = s.pos + s.hang[:, None] * [0, 0.38, 0]
        s.dir = np.tile([0, 0, 1], (n, 1)).astype(f32) * 0.3 + [0, -1, 0] * -s.hang[:, None]; s.dir = norm(s.dir)
        s.col = np.ones((n, 3), f32); s.inten = np.zeros(n, f32); s.zoom = np.ones(n, f32)
        s.is_beam = s.kind != 'wash'; s.is_follow = s.kind == 'follow'; s.targets_follow = None
        s.beam_prog = Program('stage/beam.vert', 'stage/beam.frag')
        from live.core.geom import cylinder, orient; r.pool.add('beamcone', orient(cylinder(32, True, 0.0, 1.0)))   # apex at 0, opens along +y
        s.cam_eye = np.zeros(3, f32)
        print(f'[fixtures] {n} heads (beams {int((s.kind == "beam").sum())}, spots {int((s.kind == "spot").sum())}, wash {int((s.kind == "wash").sum())}, follow {int(s.is_follow.sum())})')
    def programs(s): return [s.beam_prog]

    # ------------------------------------------------------------ presets: (t, beat, ctx) -> target dirs (n,3)
    def preset(s, name, t, beat, sp):
        u, k, hang, rig = s.u, s.k.astype(f32), s.hang, s.rig.astype(f32); n = s.n; T = t * sp; B = beat * sp
        def pt(pan, tilt): st = np.sin(tilt); return np.stack([st * np.sin(pan), hang * np.cos(tilt), st * np.cos(pan)], -1)   # tilt 0 = down (hung) / up (floor)
        if name == 'searching':
            return pt(0.9 * np.sin(0.21 * T + k * 1.7 + rig) , 0.55 + 0.4 * np.sin(0.17 * T + k * 2.3 + rig * 0.7))
        if name == 'fan':
            w = 0.55 + 0.25 * np.sin(B * np.pi / 8); return norm(np.stack([u * w * 1.6, hang * (1.0 - 0.25 * (rig == 4)), 0.55 + 0.2 * np.cos(B * np.pi / 4 + u)], -1))
        if name == 'fan_up':
            w = 0.7 + 0.2 * np.sin(B * np.pi / 8); return norm(np.stack([u * w, np.where(hang > 0, 1.0, 0.25), 0.25 + 0.15 * np.sin(B * np.pi / 2 + k)], -1))
        if name == 'sweep':
            return norm(np.stack([np.sin(T * 1.2 + k * 0.22 + rig * 0.5) * 0.9, hang * 1.0, 0.55 + 0.25 * np.sin(T * 0.7 + rig)], -1))
        if name == 'ballyhoo':
            return pt(T * 2.2 + k * 2 * np.pi / 6 + rig, 0.42 + 0.2 * np.sin(T * 1.3 + k))
        if name == 'crossfan':
            sw = 0.35 + 0.35 * np.sin(B * np.pi / 4); return norm(np.stack([-np.sign(u + 1e-3) * (0.2 + sw) * (0.5 + 0.5 * np.abs(u)), hang * 1.0, 0.45 + 0.1 * u * u], -1))
        if name == 'flower':   # rotating petals per rig
            th = T * 1.5 + k * 2 * np.pi / 6 + rig; return pt(th, 0.38 + 0.26 * np.sin(3 * th))
        if name == 'focus_center':
            tgt = np.where(rig[:, None] == 3, [0, 1.5, 32], [0, 1.5, -4]); return norm(tgt + np.stack([np.sin(k * 2.1), np.zeros(n), np.cos(k * 1.3)], -1) * 1.2 - s.pivot)
        return np.tile([0, -1, 0], (n, 1)).astype(f32)

    def update(s, ctx):
        cue, show = ctx.cue, ctx.show; t, beat, dt = ctx.t, ctx.beat[0], max(ctx.dt, 1e-3)
        sp = cue.get('speed', 0.5); target = s.preset(cue.get('light', 'searching'), t, beat, sp)
        target = np.where((s.kind == 'wash')[:, None], norm([0, 1.5, -4] + np.stack([s.u * 9, np.zeros(s.n), np.zeros(s.n)], -1) - s.pivot), target)
        if s.targets_follow is not None and len(s.targets_follow):   # follow spots track performers (set by performers module)
            tf = s.targets_follow; fi = np.where(s.is_follow)[0]; tg = tf[[0, len(tf) // 2, len(tf) - 1]] if len(tf) >= 3 else np.resize(tf, (3, 3))
            target[fi] = norm(tg + [0, 1.0, 0] - s.pivot[fi])
        elif s.is_follow.any(): target[s.is_follow] = norm(np.array([[-4, 2, -3], [0, 2, -2], [4, 2, -3]], f32) - s.pivot[s.is_follow])
        rate = np.where(s.is_follow, 8.0, 2.5 + 3.0 * sp)[:, None]
        s.dir = norm(s.dir + (target - s.dir) * (1 - np.exp(-dt * rate)))
        # colors: palette by fixture index (+ bar shift on energetic parts)
        pal = show.palette(cue); bar = int(ctx.beat[1]); K = len(pal)
        shift = bar if ctx.cue.get('strobe_on_bar') else 0
        s.col = pal[(s.k + s.rig + shift) % K]
        wash = show.palette(cue, 'wash')[0]; s.col[s.kind == 'wash'] = wash; s.col[s.is_follow] = [1.0, 0.95, 0.88]
        # intensity: dim * energy, beat pulse for beams on energetic sections, strobe hit on bar
        e = ctx.beat[3]; ph = ctx.beat[2]
        dim = cue.get('dim', 0.8); pulse = 1.0 + 0.6 * e * np.exp(-ph * 6) * (np.arange(s.n) % 2 == int(ctx.beat[0]) % 2)
        s.inten = s.power * dim * (0.45 + 0.55 * e) * pulse
        s.inten[s.kind == 'wash'] = s.power[s.kind == 'wash'] * cue.get('wash_dim', 0.5)
        s.inten[s.is_follow] = s.power[s.is_follow] * cue.get('follow', 1.0)
        if cue.get('strobe_on_bar') and (ctx.beat[0] % 4) < 0.12: s.inten = s.inten * 2.2
        if hasattr(ctx, 'eye'): s.cam_eye = ctx.eye

    def lights(s):
        L = np.zeros(s.n, LIGHT); L['pos'][:, :3] = s.pivot + s.dir * 0.3; L['pos'][:, 3] = 90
        L['dir'][:, :3] = s.dir; L['dir'][:, 3] = 1; L['col'][:, :3] = s.col * s.inten[:, None]; L['col'][:, 3] = s.vis
        L['cone'][:, 0], L['cone'][:, 1], L['cone'][:, 2] = np.cos(s.half_out), np.cos(s.half_in), s.lens
        if getattr(s, 'shadow_layers', None) is not None: L['cone'][s.shadow_idx, 3] = s.shadow_layers + 1   # follow spots cast shadows
        return L[s.inten > 1e-3]

    def opaque(s, r):
        "fixture bodies: base + yoke + head + glowing lens. all dynamic -> ring buffer, one MDI"
        n = s.n; hang = s.hang[:, None]; pan = np.arctan2(s.dir[:, 0], s.dir[:, 2])
        R = dir_to_rot(s.dir); Ry = ry(pan)
        base = trs(s.pos + hang * [0, 0.06, 0], Ry, [0.42, 0.12, 0.3])
        side = (Ry @ np.array([0.21, 0, 0], f32))
        yoke = np.concatenate([trs(s.pos + side + hang * [0, 0.22, 0], Ry, [0.05, 0.36, 0.14]), trs(s.pos - side + hang * [0, 0.22, 0], Ry, [0.05, 0.36, 0.14])])
        sz = np.where(s.kind == 'wash', 0.22, np.where(s.kind == 'follow', 0.16, 0.13))[:, None]
        head = trs(s.pivot + s.dir * 0.22, R, np.concatenate([sz, np.full((n, 1), 0.5), sz], 1))
        lens = trs(s.pivot + s.dir * 0.225, R, np.concatenate([sz * 0.8, np.full((n, 1), 0.012), sz * 0.8], 1))
        # lens brightness: blinding when the head points at you
        to_cam = norm(s.cam_eye - s.pivot); facing = np.clip((s.dir * to_cam).sum(-1), 0, 1)
        lobe = np.maximum(facing ** 60 * 200, facing ** 6 * 6) + 0.6
        tint = np.concatenate([s.col, (s.inten / 1000 * lobe)[:, None]], 1).astype(f32)
        r.draw_dynamic([('box', base, ID['fixture_body'], None), ('box', yoke, ID['fixture_body'], None), ('cyl', head, ID['fixture_body'], None), ('cyl', lens, ID['lens'], tint)])

    def volume(s, r):
        sel = np.where(s.inten * s.vis > 1)[0]
        if not len(sel): return
        b = np.zeros(len(sel), BEAM); L = 34.0; d = s.dir[sel]
        rad = L * np.tan(s.half_out[sel] * 1.25) * 1.1 + 0.05   # mesh must enclose the shader cone (1.25x soft edge)
        b['M'] = gpu_mat(trs(s.pivot[sel] + d * 0.2, dir_to_rot(-d), np.stack([rad, np.full(len(sel), L), rad], -1)))
        b['apex'][:, :3] = s.pivot[sel] + d * 0.2; b['apex'][:, 3] = L; b['dir'][:, :3] = d
        b['col'][:, :3] = s.col[sel] * (s.inten[sel] * s.vis[sel])[:, None]; b['col'][:, 3] = s.lens[sel]
        b['cone'][:, 0], b['cone'][:, 1], b['cone'][:, 2] = np.cos(s.half_out[sel] * 1.25), np.cos(s.half_in[sel]), sel * 3.7
        o, nb = r.ring.push(b); r.ring.buf.ssbo(B_BEAM, o, nb)
        cmd = r.pool.cmds([('beamcone', len(sel))]); co, _ = r.ring.push(cmd)
        from OpenGL.GL import glEnable, glDisable, glCullFace, GL_CULL_FACE, GL_FRONT, GL_BACK
        glEnable(GL_CULL_FACE); glCullFace(GL_FRONT)   # back faces only: one fragment per pixel per beam, camera may be inside
        s.beam_prog.use(); draw_indirect(r.pool, r.ring.buf, 1, co)
        glCullFace(GL_BACK); glDisable(GL_CULL_FACE)
