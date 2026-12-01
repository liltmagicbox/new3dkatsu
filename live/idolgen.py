"""procedural anime-idol generator -> rigged, skinned GLB (T-pose, meters, +Z front, VRM-style humanoid map).
the result goes through the SAME pipeline as an external VRM (gltf.py -> skinned.py -> retarget.py).
  python -m live.idolgen            -> live/data/models/idol_<member>.glb for every member of the demo show

body = lofted cross-sections (ellipse rings along a path). skin weights are keyframed along each path and interpolated,
so elbows/knees/waist bend smoothly. pure numpy, ~10k verts per idol.
"""
import os, numpy as np
from live.gltf import write_glb, _normals
from live.mathx import hexrgb
f32 = np.float32

# ---------------------------------------------------------------- skeleton (T-pose world positions)
JOINTS = [('hips', -1, (0, 0.84, 0)), ('spine', 0, (0, 0.93, 0)), ('chest', 1, (0, 1.08, 0)), ('neck', 2, (0, 1.28, 0)), ('head', 3, (0, 1.36, 0)),
          ('leftShoulder', 2, (0.03, 1.235, 0)), ('leftUpperArm', 5, (0.14, 1.235, 0)), ('leftLowerArm', 6, (0.40, 1.235, 0)), ('leftHand', 7, (0.62, 1.235, 0)),
          ('rightShoulder', 2, (-0.03, 1.235, 0)), ('rightUpperArm', 9, (-0.14, 1.235, 0)), ('rightLowerArm', 10, (-0.40, 1.235, 0)), ('rightHand', 11, (-0.62, 1.235, 0)),
          ('leftUpperLeg', 0, (0.085, 0.80, 0)), ('leftLowerLeg', 13, (0.085, 0.44, 0)), ('leftFoot', 14, (0.085, 0.075, 0)),
          ('rightUpperLeg', 0, (-0.085, 0.80, 0)), ('rightLowerLeg', 16, (-0.085, 0.44, 0)), ('rightFoot', 17, (-0.085, 0.075, 0))]
J = {n: i for i, (n, _, _) in enumerate(JOINTS)}; NJ = len(JOINTS)

def set_joints(joints):
    "base skeleton + per-style chains (hair, skirt) -> refresh the name table used by W()/along()"
    global JOINTS_ALL, J, NJ
    JOINTS_ALL = joints; J = {n: i for i, (n, _, _) in enumerate(joints)}; NJ = len(joints)

def chain(names, pts, parent):
    "spring chain: nodes at the points (last = tip). -> joint rows"
    return [(nm, parent if k == 0 else nm_prev, tuple(p)) for k, (nm, p, nm_prev) in enumerate(zip(names, pts, [None] + list(names[:-1])))]

def resample(pts, K):
    "polyline -> K points evenly by length + param u in [0, segments]"
    pts = np.asarray(pts, f32); seg = np.linalg.norm(np.diff(pts, axis=0), axis=1); c = np.r_[0, np.cumsum(seg)]; t = np.linspace(0, c[-1], K)
    k = np.clip(np.searchsorted(c, t, side='right') - 1, 0, len(seg) - 1); f = (t - c[k]) / seg[k]
    return pts[k] + (pts[k + 1] - pts[k]) * f[:, None], k + f

def chain_weights(u, names, root, root_blend=0.5):
    "ring params u -> weights over chain bones (each segment = its start node), root of the chain blended with the attach bone"
    n = len(names) - 1; x = u - 0.5; lo = np.floor(x).astype(int); fr = x - lo; w = np.zeros((len(u), NJ), f32)
    a, b = np.clip(lo, 0, n - 1), np.clip(lo + 1, 0, n - 1)
    for i in range(len(u)): w[i, J[names[a[i]]]] += 1 - fr[i]; w[i, J[names[b[i]]]] += fr[i]
    r = np.clip(1 - u / 0.6, 0, 1) * root_blend; w = w * (1 - r)[:, None]; w[:, J[root]] += r
    return w

def W(**kw):
    "weight vector from bone names"
    w = np.zeros(NJ, f32)
    for k, v in kw.items(): w[J[k]] = v
    return w

# ---------------------------------------------------------------- mesh builders
def loft(pts, rx, rz, wts, seg=20, ref=(0, 0, 1), pleat=None, caps=True):
    """rings of ellipses along pts (K,3). rx/rz: (K,) radii. wts: (K,NJ) weights per ring (interpolated by the caller's K).
    -> pos, uv, idx, weights(V,NJ)"""
    pts = np.asarray(pts, f32); K = len(pts); t = np.gradient(pts, axis=0); t /= np.linalg.norm(t, axis=1, keepdims=True)
    u = np.cross(t, ref); u /= np.maximum(np.linalg.norm(u, axis=1, keepdims=True), 1e-6); v = np.cross(t, u)
    a = np.linspace(0, 2 * np.pi, seg, endpoint=False, dtype=f32); c, s = np.cos(a), np.sin(a)
    rr = 1 + (pleat[0] * np.cos(pleat[1] * a)) if pleat else np.ones_like(a)
    P = pts[:, None] + u[:, None] * (np.asarray(rx)[:, None] * c * rr)[..., None] + v[:, None] * (np.asarray(rz)[:, None] * s * rr)[..., None]
    P = P.reshape(-1, 3); Wv = np.repeat(np.asarray(wts, f32), seg, 0)
    k, j = np.meshgrid(np.arange(K - 1), np.arange(seg), indexing='ij'); a0 = k * seg + j; a1 = k * seg + (j + 1) % seg; b0, b1 = a0 + seg, a1 + seg
    idx = [np.stack([a0, b0, a1, a1, b0, b1], -1).ravel()]
    if caps:
        P = np.concatenate([P, pts[:1], pts[-1:]]); Wv = np.concatenate([Wv, wts[:1], wts[-1:]]); cs, ce = len(P) - 2, len(P) - 1; j = np.arange(seg)
        idx += [np.stack([np.full(seg, cs), (j + 1) % seg, j], -1).ravel(), np.stack([np.full(seg, ce), (K - 1) * seg + j, (K - 1) * seg + (j + 1) % seg], -1).ravel()]
    idx = np.concatenate(idx).astype(np.uint32)
    return P.astype(f32), idx, Wv

def ellipsoid(center, r, w, seg=24, rings=16, keep=None, chin=0.0):
    th = np.linspace(0, np.pi, rings + 1, dtype=f32); ph = np.linspace(0, 2 * np.pi, seg, endpoint=False, dtype=f32)
    T, Pp = np.meshgrid(th, ph, indexing='ij'); n = np.stack([np.sin(T) * np.cos(Pp), np.cos(T), np.sin(T) * np.sin(Pp)], -1).reshape(-1, 3)
    if chin: n[:, 0] *= 1 - chin * np.clip(-n[:, 1], 0, 1) ** 2   # narrower toward the chin (anime face)
    P = (np.asarray(center, f32) + n * np.asarray(r, f32)).astype(f32)
    k, j = np.meshgrid(np.arange(rings), np.arange(seg), indexing='ij'); a0 = k * seg + j; a1 = k * seg + (j + 1) % seg
    tri = np.stack([np.stack([a0, a1, a0 + seg], -1), np.stack([a1, a1 + seg, a0 + seg], -1)], 1).reshape(-1, 3)
    if keep is not None: ok = keep(P); tri = tri[ok[tri].all(1)]
    return P, tri.ravel().astype(np.uint32), np.tile(np.asarray(w, f32), (len(P), 1))

def along(K, keys):
    "weights per ring from keyframes [(frac, weightvec)] -> (K,NJ)"
    f = np.linspace(0, 1, K); fs = np.array([k[0] for k in keys]); ws = np.stack([k[1] for k in keys])
    return np.stack([np.interp(f, fs, ws[:, j]) for j in range(NJ)], -1).astype(f32)

def path(a, b, K, bend=None):
    t = np.linspace(0, 1, K)[:, None]; p = np.asarray(a, f32) + (np.asarray(b, f32) - np.asarray(a, f32)) * t
    if bend is not None: p = p + np.asarray(bend, f32) * np.sin(np.pi * t)
    return p

class Builder:
    def __init__(s): s.parts = {}
    def add(s, mat, piece):
        P, idx, Wv = piece; s.parts.setdefault(mat, []).append((P, idx, Wv))
    def mirror(s, mat, piece):
        P, idx, Wv = piece; P2 = P * [-1, 1, 1]; W2 = Wv.copy()
        for n, i in J.items():
            if n.startswith('left') and 'right' + n[4:] in J: W2[:, J['right' + n[4:]]], W2[:, i] = Wv[:, i], Wv[:, J['right' + n[4:]]]
        s.add(mat, (P2.astype(f32), idx.reshape(-1, 3)[:, ::-1].ravel().copy(), W2))
    def both(s, mat, piece): s.add(mat, piece); s.mirror(mat, piece)
    def meshes(s, colors):
        out = []
        for mat, pieces in s.parts.items():
            off = np.cumsum([0] + [len(p[0]) for p in pieces[:-1]])
            P = np.concatenate([p[0] for p in pieces]); idx = np.concatenate([p[1] + o for p, o in zip(pieces, off)]).astype(np.uint32)
            Wv = np.concatenate([p[2] for p in pieces]); top = np.argsort(-Wv, axis=1)[:, :4]; w4 = np.take_along_axis(Wv, top, 1)
            w4 /= np.maximum(w4.sum(1, keepdims=True), 1e-9)
            rgb, metal, rough = colors[mat]
            out.append({'name': mat, 'pos': P, 'nrm': _normals(P, idx), 'uv': np.zeros((len(P), 2), f32), 'idx': idx, 'joints': top.astype(np.uint16), 'weights': w4.astype(f32),
                        'rgba': (*rgb, 1.0), 'metal': metal, 'rough': rough})
        return out

# ---------------------------------------------------------------- the idol
HAIR = ['#b0546a', '#22305a', '#e6bf5a', '#3a2550', '#24503e']

NSK = 8   # skirt chains
CHAINS = {   # style -> [(points, radius x, radius z, bone prefix, mirrored)]
    0: [([(0.09, 1.54, -0.05), (0.16, 1.52, -0.06), (0.2, 1.40, -0.07), (0.2, 1.22, -0.07), (0.17, 1.04, -0.06)], [0.03, 0.045, 0.05, 0.042, 0.01], [0.03, 0.04, 0.045, 0.038, 0.01], 'leftTail', True)],
    1: [([(0, 1.56, -0.09), (0, 1.52, -0.16), (0, 1.38, -0.19), (0, 1.20, -0.18), (0, 1.06, -0.15)], [0.04, 0.05, 0.048, 0.04, 0.01], [0.04, 0.045, 0.045, 0.035, 0.01], 'pony', False)],
    2: [([(0.1, 1.53, -0.03), (0.15, 1.48, -0.04), (0.17, 1.34, -0.05), (0.16, 1.16, -0.04)], [0.03, 0.045, 0.04, 0.01], [0.03, 0.04, 0.035, 0.01], 'leftSide', False)],
    3: [([(0, 1.49, -0.07), (0, 1.36, -0.09), (0, 1.18, -0.1), (0, 1.02, -0.095)], [0.112, 0.125, 0.13, 0.12], [0.06, 0.045, 0.035, 0.015], 'long', False)],
    4: []}

def style_joints(style):
    rows = list(JOINTS)
    for pts, _, _, prefix, mir in CHAINS[style]:
        rows += chain([f'{prefix}{k}' for k in range(len(pts))], pts, 'head')
        if mir: rows += chain([f'right{prefix[4:]}{k}' for k in range(len(pts))], [(-x, y, z) for x, y, z in pts], 'head')
    for side in ('left', 'right'):
        sx = 1 if side == 'left' else -1; pts = [(0.093 * sx, 1.51, 0.035), (0.098 * sx, 1.44, 0.045), (0.1 * sx, 1.36, 0.048), (0.097 * sx, 1.31, 0.044)]
        rows += chain([f'{side}Lock{k}' for k in range(4)], pts, 'head')
    for c in range(NSK):
        a = 2 * np.pi * (c + 0.5) / NSK; ca, sa = np.cos(a), np.sin(a)
        rows += chain([f'skirt{c}_{k}' for k in range(3)], [(ca * 0.115, 0.97, sa * 0.088), (ca * 0.23, 0.785, sa * 0.2), (ca * 0.315, 0.60, sa * 0.273)], 'hips')
    return rows

def springs_ext(style):
    "VRMC_springBone 1.0 json for this idol (node indices refer to the skeleton order)"
    cols = [{'node': J['head'], 'shape': {'sphere': {'offset': [0, 0.1, 0], 'radius': 0.1}}}, {'node': J['chest'], 'shape': {'capsule': {'offset': [0, 0.02, 0], 'radius': 0.1, 'tail': [0, 0.17, 0]}}},
            {'node': J['hips'], 'shape': {'sphere': {'offset': [0, -0.02, 0], 'radius': 0.11}}}]
    for side in ('left', 'right'): cols.append({'node': J[f'{side}UpperLeg'], 'shape': {'capsule': {'offset': [0, -0.02, 0], 'radius': 0.075, 'tail': [0, -0.33, 0]}}})
    groups = [{'name': 'head', 'colliders': [0, 1]}, {'name': 'body', 'colliders': [2, 3, 4]}]
    hair = dict(stiffness=0.9, gravityPower=0.35, gravityDir=[0, -1, 0], dragForce=0.35, hitRadius=0.025)
    springs = []
    for nm in sorted({n.rstrip('0123456789') for n in J if n.startswith(('leftTail', 'rightTail', 'pony', 'leftSide', 'long', 'leftLock', 'rightLock'))}):
        nodes = sorted([n for n in J if n.rstrip('0123456789') == nm], key=lambda n: int(n[len(nm):]))
        st = dict(hair, stiffness=2.0, gravityPower=0.1) if 'Lock' in nm else hair
        springs.append({'name': nm, 'joints': [dict(st, node=J[n]) for n in nodes], 'colliderGroups': [0]})
    for c in range(NSK):
        springs.append({'name': f'skirt{c}', 'joints': [dict(stiffness=2.2, gravityPower=0.2, gravityDir=[0, -1, 0], dragForce=0.45, hitRadius=0.02, node=J[f'skirt{c}_{k}']) for k in range(3)], 'colliderGroups': [1]})
    return {'specVersion': '1.0', 'colliders': cols, 'colliderGroups': groups, 'springs': springs}

def build(color='#ff4f9a', hair='#3a2418', style=0, eye=None, name='idol'):
    set_joints(style_joints(style)); b = Builder(); X = np.array([1, 0, 0], f32); Y = np.array([0, 1, 0], f32)
    # torso (top of the costume)
    ys = np.array([0.80, 0.86, 0.95, 1.02, 1.10, 1.17, 1.225, 1.265, 1.285]); K = len(ys)
    rx = np.array([0.120, 0.128, 0.104, 0.098, 0.118, 0.128, 0.122, 0.085, 0.05]); rz = np.array([0.088, 0.094, 0.079, 0.076, 0.092, 0.094, 0.082, 0.06, 0.04])
    wt = along(K, [(0, W(hips=1)), (0.22, W(hips=.6, spine=.4)), (0.4, W(spine=1)), (0.55, W(spine=.4, chest=.6)), (0.75, W(chest=1)), (1, W(chest=.6, neck=.4))])
    b.add('costume', loft(np.stack([np.zeros(K), ys, np.zeros(K)], -1), rx, rz, wt, 24))
    b.add('accent', loft(path((0, 0.955, 0), (0, 0.985, 0), 3), [0.1, 0.104, 0.1], [0.08, 0.083, 0.08], along(3, [(0, W(spine=1)), (1, W(spine=1))]), 24))   # waist belt
    for sx in (1,):   # chest bow
        b.add('accent2', ellipsoid((0.032, 1.19, 0.088), (0.03, 0.02, 0.012), W(chest=1), 12, 8)); b.mirror('accent2', ellipsoid((0.032, 1.19, 0.088), (0.03, 0.02, 0.012), W(chest=1), 12, 8))
        b.add('accent2', ellipsoid((0, 1.19, 0.094), (0.012, 0.012, 0.01), W(chest=1), 10, 6))
    # neck, head, face
    b.add('skin', loft(path((0, 1.24, -0.005), (0, 1.40, 0.0), 5), [0.033] * 5, [0.031] * 5, along(5, [(0, W(neck=1)), (0.7, W(neck=1)), (1, W(neck=.4, head=.6))]), 14))
    b.add('skin', ellipsoid((0, 1.46, 0.005), (0.096, 0.112, 0.102), W(head=1), 28, 18, chin=0.35))
    eye_c = hexrgb(eye) if eye else hexrgb(color) * 0.35
    for sx in (1, -1):
        b.add('eye', ellipsoid((0.036 * sx, 1.452, 0.091), (0.021, 0.031, 0.012), W(head=1), 14, 10))
        b.add('highlight', ellipsoid((0.042 * sx, 1.466, 0.1015), (0.007, 0.008, 0.003), W(head=1), 8, 6))
        b.add('hair', loft(path((0.036 * sx, 1.497, 0.088), (0.036 * sx + 0.024 * sx, 1.497, 0.082), 3), [0.003] * 3, [0.0025] * 3, along(3, [(0, W(head=1)), (1, W(head=1))]), 6))   # brows
    b.add('mouth', ellipsoid((0, 1.398, 0.0935), (0.011, 0.004, 0.004), W(head=1), 10, 6))
    # hair: cap (face cut out), bangs, sidelocks, style
    face = lambda P: ~((P[:, 2] > 0.015) & (P[:, 1] < 1.508) & (np.abs(P[:, 0]) < 0.088))
    b.add('hair', ellipsoid((0, 1.476, -0.008), (0.108, 0.118, 0.112), W(head=1), 28, 18, keep=face))
    b.add('hair', ellipsoid((0, 1.522, 0.018), (0.103, 0.062, 0.096), W(head=1), 24, 12, keep=lambda P: P[:, 1] > 1.468))
    sl = [(0.093, 1.51, 0.035), (0.098, 1.44, 0.045), (0.1, 1.36, 0.048), (0.097, 1.31, 0.044)]; P, u = resample(sl, 6)
    b.both('hair', loft(P, np.interp(np.linspace(0, 1, 6), [0, .33, .66, 1], [0.02, 0.022, 0.018, 0.008]), np.interp(np.linspace(0, 1, 6), [0, .33, .66, 1], [0.012, 0.012, 0.01, 0.005]),
                        chain_weights(u, ['leftLock0', 'leftLock1', 'leftLock2', 'leftLock3'], 'head', 0.8), 10, ref=X))
    def tail(pts, r0, rz0, prefix, root='head', K=10, mirror=False):
        "a hair tube on its own spring chain"
        names = [f'{prefix}{k}' for k in range(len(pts))]; P, u = resample(pts, K); f = np.linspace(0, 1, K)
        piece = loft(P, np.interp(f, np.linspace(0, 1, len(r0)), r0), np.interp(f, np.linspace(0, 1, len(rz0)), rz0), chain_weights(u, names, root), 14, ref=X)
        (b.both if mirror else b.add)('hair', piece)
    for (pts, r0, rz0, prefix, mir) in CHAINS[style]: tail(pts, r0, rz0, prefix, mirror=mir)
    if style == 0: b.both('accent2', ellipsoid((0.11, 1.56, -0.04), (0.03, 0.022, 0.015), W(head=1), 10, 8))
    elif style == 1: b.add('accent2', ellipsoid((0, 1.56, -0.1), (0.035, 0.025, 0.02), W(head=1), 10, 8))
    elif style == 2:
        b.add('hair', loft([(0, 1.47, -0.07), (0, 1.36, -0.08), (0, 1.30, -0.075)], [0.11, 0.115, 0.1], [0.06, 0.05, 0.03], along(3, [(0, W(head=1)), (1, W(head=.8, neck=.2))]), 20))
        b.add('accent2', ellipsoid((0.12, 1.545, -0.02), (0.03, 0.022, 0.015), W(head=1), 10, 8))
    elif style == 3: b.both('accent2', ellipsoid((0.08, 1.575, -0.01), (0.02, 0.012, 0.02), W(head=1), 8, 6))
    else:
        b.add('hair', loft([(0, 1.48, -0.05), (0, 1.40, -0.065), (0, 1.33, -0.06)], [0.118, 0.122, 0.11], [0.08, 0.07, 0.05], along(3, [(0, W(head=1)), (1, W(head=.85, neck=.15))]), 22))
        b.add('accent2', ellipsoid((0.06, 1.575, 0.0), (0.035, 0.022, 0.018), W(head=1), 10, 8))
    # arms (left built, right mirrored): puff sleeve, upper arm, glove forearm + hand
    b.both('accent', ellipsoid((0.145, 1.238, 0), (0.058, 0.052, 0.058), W(leftUpperArm=.7, chest=.3), 16, 10))
    b.both('skin', loft(path((0.13, 1.236, 0), (0.41, 1.234, 0), 7), np.linspace(0.04, 0.034, 7), np.linspace(0.042, 0.034, 7),
                        along(7, [(0, W(leftUpperArm=.6, leftShoulder=.4)), (0.15, W(leftUpperArm=1)), (0.85, W(leftUpperArm=.9, leftLowerArm=.1)), (1, W(leftUpperArm=.5, leftLowerArm=.5))]), 14, ref=Y))
    b.both('glove', loft(path((0.39, 1.234, 0), (0.61, 1.233, 0), 6), np.linspace(0.035, 0.027, 6), np.linspace(0.035, 0.026, 6),
                         along(6, [(0, W(leftUpperArm=.4, leftLowerArm=.6)), (0.15, W(leftLowerArm=1)), (1, W(leftLowerArm=.5, leftHand=.5))]), 14, ref=Y))
    b.both('glove', ellipsoid((0.655, 1.232, 0.004), (0.05, 0.018, 0.038), W(leftHand=1), 14, 10))
    b.both('accent', loft(path((0.47, 1.234, 0), (0.49, 1.234, 0), 3), [0.04] * 3, [0.04] * 3, along(3, [(0, W(leftLowerArm=1)), (1, W(leftLowerArm=1))]), 14, ref=Y))   # glove frill
    # legs: thigh (skin), knee boots, foot
    b.both('skin', loft(path((0.085, 0.86, 0), (0.085, 0.43, 0.005), 8), np.linspace(0.068, 0.046, 8), np.linspace(0.07, 0.048, 8),
                        along(8, [(0, W(leftUpperLeg=.6, hips=.4)), (0.15, W(leftUpperLeg=1)), (0.85, W(leftUpperLeg=.9, leftLowerLeg=.1)), (1, W(leftUpperLeg=.5, leftLowerLeg=.5))]), 16))
    b.both('boots', loft(path((0.085, 0.47, 0.005), (0.085, 0.08, 0.0), 8), np.linspace(0.05, 0.034, 8), np.linspace(0.052, 0.036, 8),
                         along(8, [(0, W(leftUpperLeg=.4, leftLowerLeg=.6)), (0.12, W(leftLowerLeg=1)), (0.9, W(leftLowerLeg=1)), (1, W(leftLowerLeg=.5, leftFoot=.5))]), 16))
    b.both('accent', loft(path((0.085, 0.455, 0.005), (0.085, 0.475, 0.005), 3), [0.058] * 3, [0.06] * 3, along(3, [(0, W(leftLowerLeg=1)), (1, W(leftLowerLeg=1))]), 16))   # boot cuff
    b.both('boots', ellipsoid((0.085, 0.04, 0.035), (0.045, 0.042, 0.105), W(leftFoot=1), 16, 10))
    # skirt: pleated, 8 radial spring chains (legs push it through capsule colliders)
    K = 7; ys = np.linspace(0.97, 0.60, K); fr = np.linspace(0, 1, K)
    sk_rx, sk_rz = 0.115 + fr ** 0.8 * 0.2, 0.088 + fr ** 0.8 * 0.185
    def skirt_w(P, f):
        th = np.arctan2(P[:, 2], P[:, 0]) % (2 * np.pi) / (2 * np.pi) * NSK; a = np.floor(th).astype(int) % NSK; b2 = (a + 1) % NSK; t = th - np.floor(th)
        w = np.zeros((len(P), NJ), f32); u = np.clip(f, 0, 1) * 2   # 2 segments per chain
        x = u - 0.5; lo = np.clip(np.floor(x).astype(int), 0, 1); hi = np.clip(lo + 1, 0, 1); fx = np.clip(x - np.floor(x), 0, 1)
        for side, ws in ((a, 1 - t), (b2, t)):
            for seg, wseg in ((lo, 1 - fx), (hi, fx)):
                np.add.at(w, (np.arange(len(P)), np.array([J[f'skirt{c}_{k}'] for c, k in zip(side, seg)])), ws * wseg)
        r = np.clip(1 - f / 0.25, 0, 1); w *= (1 - r)[:, None]; w[:, J['hips']] += r; return w
    P, idx, Wv = loft(np.stack([np.zeros(K), ys, np.zeros(K)], -1), sk_rx, sk_rz, np.tile(W(hips=1), (K, 1)), 40, pleat=(0.07, 14), caps=False)
    b.add('costume', (P, idx, skirt_w(P, (0.97 - P[:, 1]) / 0.37)))
    P, idx, Wv = loft(np.stack([np.zeros(3), np.linspace(0.70, 0.585, 3), np.zeros(3)], -1), [0.27, 0.3, 0.315], [0.24, 0.27, 0.285], np.tile(W(hips=1), (3, 1)), 48, pleat=(0.05, 24), caps=False)
    b.add('accent', (P, idx, skirt_w(P, (0.97 - P[:, 1]) / 0.37)))   # petticoat frill
    c = hexrgb(color); white = np.array([0.88, 0.88, 0.9], f32)
    colors = {'costume': (c, 0.0, 0.45), 'accent': (white, 0.0, 0.5), 'accent2': (np.clip(c * 0.6 + white * 0.4, 0, 1), 0.0, 0.4), 'skin': (hexrgb('#f6d5c6'), 0.0, 0.5),
              'hair': (hexrgb(hair), 0.0, 0.35), 'glove': (white, 0.0, 0.5), 'boots': (np.clip(white * 0.9 + c * 0.1, 0, 1), 0.0, 0.3), 'eye': (eye_c, 0.0, 0.15),
              'highlight': (np.ones(3, f32), 0.0, 0.2), 'mouth': (hexrgb('#b8505c'), 0.0, 0.5)}
    names = [j[0] for j in JOINTS_ALL]; parent = [j[1] if isinstance(j[1], int) else (J[j[1]] if j[1] is not None else -1) for j in JOINTS_ALL]
    wp = np.array([j[2] for j in JOINTS_ALL], f32)
    t = np.array([wp[i] - (wp[p] if p >= 0 else 0) for i, p in enumerate(parent)], f32); r = np.tile(np.array([0, 0, 0, 1], f32), (NJ, 1))
    human = {n: i for i, n in enumerate(names) if i < len(JOINTS)}
    return b.meshes(colors), {'names': names, 'parent': parent, 't': t, 'r': r}, human, springs_ext(style)

MODELS = os.path.join(os.path.dirname(__file__), 'data', 'models')

def ensure(i, member, force=False):
    "cached GLB for member i of a show (deterministic: same member -> same file)"
    os.makedirs(MODELS, exist_ok=True); path = os.path.join(MODELS, f'idol_{member["name"].lower()}.glb')
    if force or not os.path.exists(path):
        meshes, skel, human, springs = build(member['color'], member.get('hair', HAIR[i % len(HAIR)]), member.get('style', i % 5), member.get('eye'), member['name'])
        write_glb(path, meshes, skel, human, springs=springs, meta={'name': member['name'], 'authors': ['live.idolgen (procedural)'], 'licenseUrl': 'https://creativecommons.org/publicdomain/zero/1.0/'})
    return path

if __name__ == '__main__':
    import json, sys
    show = json.load(open(os.path.join(os.path.dirname(__file__), 'data', f'show_{sys.argv[1] if len(sys.argv) > 1 else "demo"}.json'), encoding='utf8'))
    for i, m in enumerate(show['members']): print(ensure(i, m, force=True), os.path.getsize(ensure(i, m)) // 1024, 'KB')
