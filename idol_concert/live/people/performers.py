"""idols: procedural figures on a 13-bone skeleton. no skinning yet: every body part is an instance glued to a bone.
dance = move library (vectorized over performers) -> bone euler angles -> smoothed -> FK (python loop over 13 bones, numpy over members).
blocking (動線) = formations in the show json, eased; walking is detected from speed and blended in.
later (M10): replace parts with a skinned glTF/VRM, keep the skeleton + moves.
"""
import os, numpy as np
from live.core import paths
from live.core.mathx import trs, rx, ry, rz, f32, hexrgb
from live.world.materials import ID

#         name        parent  offset (performer local, facing +z, left = +x)
BONES = [('root', -1, (0, 0, 0)), ('spine', 0, (0, 0.02, 0)), ('chest', 1, (0, 0.24, 0)), ('neck', 2, (0, 0.2, 0)), ('head', 3, (0, 0.05, 0)),
         ('l_up', 2, (0.165, 0.16, 0)), ('l_fore', 5, (0, -0.27, 0)), ('r_up', 2, (-0.165, 0.16, 0)), ('r_fore', 7, (0, -0.27, 0)),
         ('l_thigh', 0, (0.085, -0.03, 0)), ('l_shin', 9, (0, -0.41, 0)), ('r_thigh', 0, (-0.085, -0.03, 0)), ('r_shin', 11, (0, -0.41, 0))]
BI = {b[0]: i for i, b in enumerate(BONES)}; NB = len(BONES)
HIP = 0.86

def _p(mesh, bone, off, scale, mat, col='costume', rot=(0, 0, 0)):
    return (mesh, BI[bone], np.array(off, f32), np.array(scale, f32), mat, col, np.array(rot, f32))
# unit meshes: sphere r=1, capsule y[-1,1] r=.5, cyl y[0,1] r=1, cone base r=1 at y=0 apex y=1, box 1^3
PARTS = [
    _p('sphere', 'root', (0, 0.0, 0), (0.125, 0.09, 0.095), 'costume'),
    _p('cyl', 'spine', (0, 0, 0), (0.09, 0.26, 0.07), 'costume'),
    _p('capsule', 'chest', (0, 0.03, 0), (0.24, 0.12, 0.17), 'costume'),
    _p('cone', 'root', (0, -0.3, 0), (0.31, 0.44, 0.28), 'costume'),                  # skirt
    _p('cone', 'root', (0, -0.27, 0), (0.33, 0.12, 0.30), 'costume', 'white'),        # petticoat frill
    _p('box', 'chest', (0, 0.07, 0.085), (0.07, 0.05, 0.02), 'costume_metal', 'white'),  # ribbon
    _p('sphere', 'l_up', (0, -0.02, 0), (0.06, 0.055, 0.06), 'costume', 'white'),     # puff sleeves
    _p('sphere', 'r_up', (0, -0.02, 0), (0.06, 0.055, 0.06), 'costume', 'white'),
    _p('cyl', 'neck', (0, 0, 0), (0.035, 0.08, 0.035), 'skin', 'skin'),
    _p('sphere', 'head', (0, 0.105, 0.005), (0.1, 0.115, 0.105), 'skin', 'skin'),
    _p('sphere', 'head', (0, 0.125, -0.012), (0.112, 0.118, 0.112), 'hair', 'hair'),   # hair cap
    _p('capsule', 'head', (0, 0.02, -0.07), (0.2, 0.12, 0.08), 'hair', 'hair'),        # back hair
    _p('sphere', 'head', (0, 0.185, 0.04), (0.098, 0.055, 0.075), 'hair', 'hair'),     # bangs
    _p('sphere', 'head', (0.036, 0.105, 0.094), (0.019, 0.027, 0.01), 'black_metal', 'eye'),   # eyes (read on IMAG)
    _p('sphere', 'head', (-0.036, 0.105, 0.094), (0.019, 0.027, 0.01), 'black_metal', 'eye'),
    _p('sphere', 'head', (0.05, 0.08, 0.088), (0.02, 0.01, 0.01), 'skin', 'blush'),
    _p('sphere', 'head', (-0.05, 0.08, 0.088), (0.02, 0.01, 0.01), 'skin', 'blush'),
    _p('capsule', 'l_up', (0, -0.13, 0), (0.075, 0.1, 0.075), 'skin', 'skin'),
    _p('capsule', 'r_up', (0, -0.13, 0), (0.075, 0.1, 0.075), 'skin', 'skin'),
    _p('capsule', 'l_fore', (0, -0.12, 0), (0.066, 0.1, 0.066), 'costume', 'white'),  # gloves
    _p('capsule', 'r_fore', (0, -0.12, 0), (0.066, 0.1, 0.066), 'costume', 'white'),
    _p('capsule', 'l_thigh', (0, -0.2, 0), (0.105, 0.16, 0.105), 'skin', 'skin'),
    _p('capsule', 'r_thigh', (0, -0.2, 0), (0.105, 0.16, 0.105), 'skin', 'skin'),
    _p('capsule', 'l_shin', (0, -0.2, 0), (0.09, 0.17, 0.09), 'costume', 'boots'),
    _p('capsule', 'r_shin', (0, -0.2, 0), (0.09, 0.17, 0.09), 'costume', 'boots'),
    _p('box', 'l_shin', (0, -0.41, 0.035), (0.075, 0.06, 0.15), 'costume', 'boots'),
    _p('box', 'r_shin', (0, -0.41, 0.035), (0.075, 0.06, 0.15), 'costume', 'boots'),
]
HAIRSTYLE = [  # per member extra hair parts (twin tails, ponytail, side tail, long, bob)
    [_p('capsule', 'head', (0.13, 0.02, -0.04), (0.07, 0.2, 0.07), 'hair', 'hair', (0, 0, 0.25)), _p('capsule', 'head', (-0.13, 0.02, -0.04), (0.07, 0.2, 0.07), 'hair', 'hair', (0, 0, -0.25))],
    [_p('capsule', 'head', (0, 0.02, -0.14), (0.08, 0.22, 0.08), 'hair', 'hair', (0.35, 0, 0))],
    [_p('capsule', 'head', (0.12, 0.05, -0.03), (0.07, 0.15, 0.07), 'hair', 'hair', (0, 0, 0.3))],
    [_p('capsule', 'head', (0, -0.08, -0.08), (0.22, 0.26, 0.09), 'hair', 'hair')],
    [_p('sphere', 'head', (0, 0.07, -0.02), (0.125, 0.11, 0.12), 'hair', 'hair')],
]

DEFAULT_DANCE = {'intro': 'pose', 'A': 'step', 'A2': 'step', 'B': 'clap', 'B2': 'clap', 'chorus': 'chorus', 'chorus2': 'chorus',
                 'interlude': 'sway', 'bridge': 'heart', 'outro': 'wave', 'end': 'pose',
                 'build': 'pose', 'build2': 'pose', 'drop': 'sway', 'drop2': 'chorus', 'break': 'heart'}

def E(P): return np.zeros((P, NB, 3), f32)   # euler (pitch x, yaw y, roll z) per bone

def arm(a, side_bone, fore_bone, out, fwd, bend, s=1.0):
    "out: raise sideways (rad), fwd: raise forward (rad), bend: elbow. s: +1 left arm, -1 right arm"
    a[:, BI[side_bone], 2] = out * s; a[:, BI[side_bone], 0] = -fwd; a[:, BI[fore_bone], 0] = -bend

class Performers:
    def __init__(s, show):
        s.show = show; s.P = len(show.members)
    def init(s, world, r):
        s.world = world; P = s.P
        s.pos = np.zeros((P, 3), f32); s.yaw = np.zeros(P, f32); s.ang = E(P); s.prev_pos = None; s.walk_ph = np.zeros(P, f32)
        s.color = s.show.member_rgb; s.offs = np.linspace(-0.012, 0.012, P)[np.random.default_rng(3).permutation(P)]
        s.hair = np.clip(s.color * 0.55 + 0.02, 0, 1) ** 1.0; s.hair[3] = hexrgb('#2a1c40')   # mixed: colored + one dark-purple
        s.models = {}    # member -> ([(mesh, mat)], fit): static glTF (no humanoid rig) riding the root
        s.skin_items = []
        s.skinned = {}   # member -> (SkinnedModel, Retarget, fit): humanoid rig, dance retargeted every frame (GPU skinning)
        for i, m in enumerate(s.show.members):
            spec = m.get('model')
            if not spec: continue
            if spec == 'gen' or spec.startswith('gen:'):
                from live.assets import idolgen; f = idolgen.ensure(i, m)
            else: f = paths.data(spec)
            if not os.path.exists(f): print('[performers] missing model', spec, '-> procedural figure'); continue
            from live.assets.gltf import Gltf
            from live.render.skinned import SkinnedModel
            from live.people.retarget import Retarget
            from live.assets.props import load_model, fit
            g = Gltf(f)
            if any('skin' in p for p in g.parts) and g.humanoid:
                rt = Retarget(g, BONES)
                if rt.ok:
                    sm = SkinnedModel(r, g, f'member{i}', m.get('height', 1.58)); hp = rt.Wrest[rt.hips, :3, 3]
                    F = np.eye(4, dtype=np.float32); F[:3, :3] = rt.F * sm.scale; F[:3, 3] = -(rt.F @ np.array([hp[0], sm.lo[1], hp[2]])) * sm.scale
                    from live.people.springs import Springs
                    s.skinned[i] = (sm, rt, F, Springs(g, rt.Lrest, rt.Rrest_local)); continue
            parts, lo, hi = load_model(r, f, key=f'member{i}'); s.models[i] = (parts, fit(lo, hi, m.get('height', 1.58)))
        s.build_parts()
        s.fixtures = next((m for m in world.modules if hasattr(m, 'targets_follow')), None)
        s.formations = s.show.formations
    # ---------------------------------------------------------------- blocking
    def blocking(s, bar):
        F = s.formations; i = max([k for k, f in enumerate(F) if f['bar'] <= bar] or [0])
        cur, prev = F[i], F[max(i - 1, 0)]; mb = cur.get('move_bars', 1.0)
        a = np.clip((bar - cur['bar']) / mb, 0, 1); a = a * a * (3 - 2 * a)
        p0, p1 = np.array(prev['pos'], f32), np.array(cur['pos'], f32)
        if cur.get('runway'):   # walk in a line: everyone follows the same path, staggered
            path = p1; k = np.arange(s.P)[:, None]; t = np.clip(a * 1.3 - k * 0.06, 0, 1)
            return p0 + (path - p0) * t
        return p0 + (p1 - p0) * a
    def ground(s, x, z):
        "stage deck height under (x,z): deck 1.5, riser +1.0 with a stair ramp"
        c = s.world.venue.cfg; ri = c['riser']; h = c['stage']['h']
        on_riser = (np.abs(x) < ri['w'] / 2) * np.clip((ri['z'] + ri['d'] / 2 + 1.2 - z) / 1.2, 0, 1) * (z > ri['z'] - ri['d'] / 2 - 0.5)
        return h + ri['h'] * on_riser
    # ---------------------------------------------------------------- dance
    def dance(s, move, b, e, t):
        "b: personal beat (P,), e: energy -> angles (P,NB,3), root offset (P,3), yaw add (P,)"
        P = s.P; a = E(P); off = np.zeros((P, 3), f32); yaw = np.zeros(P, f32); ph = b % 1; pi = np.pi
        side = np.where(np.arange(P) % 2 == 0, 1.0, -1.0)
        knee = 0.22 * (0.5 - 0.5 * np.cos(2 * pi * ph)) * e
        if move == 'pose':
            arm(a, 'l_up', 'l_fore', 0.25, 0.1, 0.3, 1); arm(a, 'r_up', 'r_fore', 2.6, 0.2, 0.2, -1); a[:, BI['chest'], 2] = 0.06
            a[:, BI['head'], 2] = 0.12 * np.sin(t * 0.7 + np.arange(P))
        elif move == 'sway':
            sw = np.sin(pi * b); off[:, 0] = 0.035 * sw; a[:, BI['spine'], 2] = -0.08 * sw; a[:, BI['head'], 2] = 0.1 * sw
            arm(a, 'l_up', 'l_fore', 0.3 + 0.15 * sw, 0.25, 0.6, 1); arm(a, 'r_up', 'r_fore', 0.3 - 0.15 * sw, 0.25, 0.6, -1)
        elif move == 'step':
            sw = np.sin(pi * b); off[:, 0] = 0.16 * sw; off[:, 1] = -0.03 * knee
            for l, sgn in (('l', 1), ('r', -1)): a[:, BI[f'{l}_thigh'], 2] = 0.12 * sgn * np.maximum(sw * sgn, 0); a[:, BI[f'{l}_thigh'], 0] = -knee; a[:, BI[f'{l}_shin'], 0] = 2 * knee
            arm(a, 'l_up', 'l_fore', 0.35, 0.5 * np.maximum(-sw, 0) + 0.1, 1.3, 1); arm(a, 'r_up', 'r_fore', 0.35, 0.5 * np.maximum(sw, 0) + 0.1, 1.3, -1)
            a[:, BI['chest'], 1] = 0.15 * sw
        elif move == 'clap':
            hit = np.exp(-((b + 1) % 2) * 6)   # clap on 2 and 4
            arm(a, 'l_up', 'l_fore', 2.5 - 0.35 * hit, 0.35, 0.5 + 0.4 * hit, 1); arm(a, 'r_up', 'r_fore', 2.5 - 0.35 * hit, 0.35, 0.5 + 0.4 * hit, -1)
            off[:, 1] = -0.04 * knee; a[:, BI['l_thigh'], 0] = a[:, BI['r_thigh'], 0] = -knee; a[:, BI['l_shin'], 0] = a[:, BI['r_shin'], 0] = 2 * knee
        elif move == 'wave':
            sw = np.sin(pi * b / 1.0); off[:, 0] = 0.05 * sw
            arm(a, 'l_up', 'l_fore', 2.7 + 0.25 * sw, 0.15, 0.2, 1); arm(a, 'r_up', 'r_fore', 2.7 - 0.25 * sw, 0.15, 0.2, -1); a[:, BI['spine'], 2] = -0.1 * sw
        elif move == 'point':
            pump = np.exp(-ph * 5); a[:, BI['chest'], 1] = -0.2 * side
            arm(a, 'r_up', 'r_fore', 0.3, 1.5 + 0.5 * pump, 0.05, -1); arm(a, 'l_up', 'l_fore', 0.6, -0.1, 1.9, 1)   # left hand on hip
            off[:, 1] = -0.05 * knee; a[:, BI['l_thigh'], 0] = a[:, BI['r_thigh'], 0] = -knee; a[:, BI['l_shin'], 0] = a[:, BI['r_shin'], 0] = 2 * knee
        elif move == 'heart':
            sw = np.sin(pi * b / 2); off[:, 0] = 0.03 * sw; a[:, BI['head'], 2] = 0.15 * sw
            arm(a, 'l_up', 'l_fore', 0.35, 0.95, 1.7, 1); arm(a, 'r_up', 'r_fore', 0.35, 0.95, 1.7, -1)
            a[:, BI['l_fore'], 2] = -0.5; a[:, BI['r_fore'], 2] = 0.5
        elif move == 'jump':
            j = np.clip(np.sin(pi * ph * 1.2), 0, 1) * (np.floor(b) % 2 == 0); off[:, 1] = 0.28 * j * e
            arm(a, 'l_up', 'l_fore', 2.8, 0.2, 0.1, 1); arm(a, 'r_up', 'r_fore', 2.8, 0.2, 0.1, -1)
            a[:, BI['l_thigh'], 0] = a[:, BI['r_thigh'], 0] = -0.6 * j; a[:, BI['l_shin'], 0] = a[:, BI['r_shin'], 0] = 1.2 * j
        elif move == 'spin':
            yaw += 2 * pi * np.clip((b % 4) / 2, 0, 1); arm(a, 'l_up', 'l_fore', 1.2, 0.0, 0.4, 1); arm(a, 'r_up', 'r_fore', 1.2, 0.0, 0.4, -1)
        return a, off, yaw

    def choose(s, ctx):
        mv = ctx.cue.get('dance') or DEFAULT_DANCE.get(ctx.cue.section, 'sway')
        if mv == 'chorus':   # chorus choreography: wave / point alternating per 2 bars, jump on the last bar of 8
            bar = int(ctx.beat[1]) % 8; mv = 'jump' if bar == 7 else 'spin' if bar == 3 else ('wave' if (bar // 2) % 2 == 0 else 'point')
        if ctx.cue.section == 'intro' and ctx.cue.sec_bar > 4: mv = 'sway'
        return mv

    def update(s, ctx):
        t, dt, bar = ctx.t, max(ctx.dt, 1e-3), ctx.beat[1]
        target = s.blocking(bar); y = s.ground(target[:, 0], target[:, 1])
        newpos = np.stack([target[:, 0], y, target[:, 1]], -1).astype(f32)
        vel = (newpos - s.pos) / dt if s.prev_pos is not None else np.zeros_like(newpos)
        if dt > 0.5 or s.prev_pos is None: vel[:] = 0   # first frame / seek
        s.prev_pos = s.pos = newpos; speed = np.hypot(vel[:, 0], vel[:, 2]); walk = np.clip(speed / 0.9, 0, 1)
        # facing: audience (+z), center stage -> outward + slow turn, walking -> travel direction
        c = s.world.venue.cfg['center']; on_center = np.hypot(s.pos[:, 0], s.pos[:, 2] - c['z']) < c['r'] + 0.5
        face = np.where(on_center, np.arctan2(s.pos[:, 0], s.pos[:, 2] - c['z']) + 0.6 * np.sin(t * 0.4 + np.arange(s.P)), np.arctan2(-s.pos[:, 0] * 0.15, 6.0))
        face = np.where(walk > 0.3, np.arctan2(vel[:, 0], vel[:, 2]), face)
        mv = s.choose(ctx); b = ctx.beat[0] + s.offs * s.show.bpm / 60; e = max(ctx.beat[3], 0.3)
        a, off, yaw_add = s.dance(mv, b, e, t)
        if walk.max() > 0:   # walk cycle blended by speed
            s.walk_ph += speed * dt * 1.6; w = walk[:, None]; sw = np.sin(s.walk_ph)
            wa = E(s.P); wa[:, BI['l_thigh'], 0] = 0.45 * sw; wa[:, BI['r_thigh'], 0] = -0.45 * sw; wa[:, BI['l_shin'], 0] = 0.5 * np.maximum(-sw, 0) + 0.1; wa[:, BI['r_shin'], 0] = 0.5 * np.maximum(sw, 0) + 0.1
            arm(wa, 'l_up', 'l_fore', 0.15, -0.35 * sw, 0.3, 1); arm(wa, 'r_up', 'r_fore', 0.15, 0.35 * sw, 0.3, -1)
            a = a * (1 - w[:, :, None]) + wa * w[:, :, None]; off = off * (1 - w) + np.stack([np.zeros(s.P), 0.02 * np.abs(sw), np.zeros(s.P)], -1) * w
        k = 1 - np.exp(-dt * 14)   # human lag + crossfade between moves for free
        s.ang += (a - s.ang) * k
        dy = (face + yaw_add - s.yaw + np.pi) % (2 * np.pi) - np.pi; s.yaw += dy * (1 - np.exp(-dt * 5))
        s.root_off = off
        s.world_bones = s.fk()
        s.solve_skinned(dt, jumped=dt > 0.5 or s.prev_pos is None)
        if s.fixtures is not None: s.fixtures.targets_follow = s.pos[[2, 0, 4]] if s.P >= 5 else s.pos

    def fk(s):
        "forward kinematics: python loop over 13 bones, numpy over performers"
        P = s.P; W = np.zeros((P, NB, 4, 4), f32)
        root = trs(s.pos + [0, HIP, 0] + (ry(s.yaw) @ s.root_off[:, :, None])[:, :, 0], ry(s.yaw))
        for i, (name, par, off) in enumerate(BONES):
            R = rz(s.ang[:, i, 2]) @ rx(s.ang[:, i, 0]) @ ry(s.ang[:, i, 1]); L = trs(np.broadcast_to(np.array(off, f32), (P, 3)), R)
            W[:, i] = (root @ L) if par < 0 else W[:, par] @ L
        return W

    def build_parts(s):
        "flatten (performer x part) into arrays once -> per frame it's one batched matmul, no python loop over parts"
        rows = [(p, part) for p in range(s.P) if p not in s.models and p not in s.skinned for part in PARTS + HAIRSTYLE[p % len(HAIRSTYLE)]]
        s.part_groups = {}
        if not rows: return   # every member is a glTF model
        s.part_perf = np.array([p for p, _ in rows]); s.part_bone = np.array([pt[1] for _, pt in rows])
        s.part_local = np.stack([trs([pt[2]], rz([pt[6][2]]) @ rx([pt[6][0]]), [pt[3]])[0] for _, pt in rows])
        white, boots = np.array([0.9, 0.9, 0.92], f32), np.array([0.95, 0.95, 0.97], f32)
        tint = np.array([{'costume': s.color[p], 'white': white, 'skin': np.ones(3, f32), 'hair': s.hair[p], 'boots': boots, 'eye': s.color[p] * 0.5 + 0.1,
                          'blush': np.array([1.0, 0.55, 0.6], f32)}[pt[5]] for p, pt in rows], f32)
        s.part_tint = np.concatenate([tint, np.ones((len(rows), 1), f32)], 1)
        s.part_groups = {}
        for i, (_, pt) in enumerate(rows): s.part_groups.setdefault((pt[0], ID[pt[4]]), []).append(i)
        s.part_groups = {k: np.array(v) for k, v in s.part_groups.items()}

    def opaque(s, r):
        groups = []
        if s.part_groups:
            M = s.world_bones[s.part_perf, s.part_bone] @ s.part_local   # (parts,4,4) in one go
            groups = [(mesh, M[idx], mat, s.part_tint[idx]) for (mesh, mat), idx in s.part_groups.items()]
        for i, (parts, F) in s.models.items():   # glTF members ride the root (blocking + facing + bounce)
            R = trs(s.pos[i:i + 1] + (ry(s.yaw[i:i + 1]) @ s.root_off[i:i + 1, :, None])[:, :, 0], ry(s.yaw[i:i + 1]))[0] @ F
            groups += [(mesh, R[None], mat, None) for mesh, mat in parts]
        if groups: r.draw_dynamic(groups)
        if s.skin_items: r.draw_skinned(s.skin_items)   # palettes were solved once in update(); every pass reuses them

    def solve_skinned(s, dt, jumped):
        "retarget + spring bones -> skinning palettes. once per frame (shadow/IMAG/main passes just draw)"
        s.skin_items = []
        for i, (sm, rt, F, sp) in s.skinned.items():
            W = rt.solve(s.ang[i:i + 1], s.root_off[i:i + 1], sm.scale)
            place = trs(s.pos[i:i + 1], ry(s.yaw[i:i + 1]))[0] @ F
            if sp.ok:   # physics runs in world space (so walking/spinning swings the hair), then back to model space
                if jumped: sp.reset()
                Wm = place[None, None] @ W; sp.step(Wm, dt); W = np.linalg.inv(place)[None, None] @ Wm
            s.skin_items.append((sm, sm.palettes(W, place[None])[0], None))
