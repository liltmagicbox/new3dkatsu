"""procedural unit meshes (numpy, no loops per vertex). mesh = (pos, nrm, uv, idx).
the venue is built from MANY INSTANCES of FEW unit meshes (box/cyl/sphere...) scaled by TRS.
"""
import numpy as np
f32 = np.float32

def _grid_idx(nu, nv, closed_u=False):
    "quad grid (nu x nv vertices) -> triangle indices"
    u, v = np.meshgrid(np.arange(nu - 1), np.arange(nv - 1), indexing='ij'); a = (u * nv + v).ravel(); b = a + nv
    return np.stack([a, b, a + 1, a + 1, b, b + 1], -1).ravel().astype(np.uint32)

def box():
    "unit cube [-0.5,0.5]^3, flat normals, 24 verts"
    n = np.array([[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]], f32)
    t = np.array([[0, 1, 0], [0, 1, 0], [0, 0, -1], [0, 0, 1], [0, 1, 0], [0, 1, 0]], f32)
    b = np.cross(n, t); c = np.array([[-1, -1], [1, -1], [1, 1], [-1, 1]], f32) * 0.5
    p = (n[:, None] * 0.5 + c[None, :, :1] * b[:, None] + c[None, :, 1:] * t[:, None]).reshape(-1, 3)
    idx = (np.arange(6)[:, None] * 4 + np.array([0, 1, 2, 0, 2, 3])).ravel().astype(np.uint32)
    return p, np.repeat(n, 4, 0), np.tile(c + 0.5, (6, 1)), idx

def cylinder(seg=24, caps=True, r0=1.0, r1=1.0):
    "y in [0,1], radius r0 at bottom, r1 at top (cone when r1=0). side normals smooth."
    a = np.linspace(0, 2 * np.pi, seg + 1, dtype=f32); c, s = np.cos(a), np.sin(a)
    y = np.array([0, 1], f32); r = np.array([r0, r1], f32)
    p = np.stack([c[:, None] * r, np.broadcast_to(y, (seg + 1, 2)), s[:, None] * r], -1).reshape(-1, 3)
    slope = (r0 - r1); n = np.stack([c, np.full_like(c, slope), s], -1); n /= np.linalg.norm(n, axis=-1, keepdims=True)
    n = np.repeat(n, 2, 0); uv = np.stack(np.meshgrid(a / (2 * np.pi), y, indexing='ij'), -1).reshape(-1, 2)
    parts = [(p, n, uv, _grid_idx(seg + 1, 2))]
    if caps:
        for yy, rr, sg in ((0, r0, -1), (1, r1, 1)):
            if rr <= 0: continue
            cp = np.concatenate([[[0, yy, 0]], np.stack([c * rr, np.full_like(c, yy), s * rr], -1)]).astype(f32)
            k = np.arange(1, seg + 1); tri = np.stack([np.zeros_like(k), k + 1, k] if sg > 0 else [np.zeros_like(k), k, k + 1], -1)
            parts.append((cp, np.tile([0, sg, 0], (len(cp), 1)).astype(f32), cp[:, [0, 2]] * 0.5 + 0.5, tri.ravel().astype(np.uint32)))
    return merge(parts)

def sphere(seg=24, rings=12):
    "unit radius uv-sphere"
    th = np.linspace(0, np.pi, rings + 1, dtype=f32); ph = np.linspace(0, 2 * np.pi, seg + 1, dtype=f32)
    P, T = np.meshgrid(ph, th, indexing='ij')
    n = np.stack([np.sin(T) * np.cos(P), np.cos(T), np.sin(T) * np.sin(P)], -1).reshape(-1, 3).astype(f32)
    uv = np.stack([P / (2 * np.pi), T / np.pi], -1).reshape(-1, 2)
    return n.copy(), n, uv.astype(f32), _grid_idx(seg + 1, rings + 1)

def capsule(seg=16, rings=8, half=0.5, r=0.5):
    "y in [-half-r, half+r]. sphere split and pushed apart"
    p, n, uv, idx = sphere(seg, rings * 2); p = p * r; p[:, 1] += np.sign(n[:, 1]) * half
    return p, n, uv, idx

def plane():
    "unit quad on XZ, normal +Y"
    p = np.array([[-.5, 0, -.5], [.5, 0, -.5], [.5, 0, .5], [-.5, 0, .5]], f32)
    return p, np.tile([0, 1, 0], (4, 1)).astype(f32), np.array([[0, 0], [1, 0], [1, 1], [0, 1]], f32), np.array([0, 3, 2, 0, 2, 1], np.uint32)

def quad():
    "unit quad on XY facing +Z (screens, billboards)"
    p = np.array([[-.5, -.5, 0], [.5, -.5, 0], [.5, .5, 0], [-.5, .5, 0]], f32)
    return p, np.tile([0, 0, 1], (4, 1)).astype(f32), np.array([[0, 0], [1, 0], [1, 1], [0, 1]], f32), np.array([0, 1, 2, 0, 2, 3], np.uint32)

def merge(parts):
    "concat meshes, offset indices"
    off = np.cumsum([0] + [len(p[0]) for p in parts[:-1]])
    return (np.concatenate([p[0] for p in parts]).astype(f32), np.concatenate([p[1] for p in parts]).astype(f32),
            np.concatenate([p[2] for p in parts]).astype(f32), np.concatenate([p[3] + o for p, o in zip(parts, off)]).astype(np.uint32))

def orient(mesh):
    "make every triangle CCW w.r.t. its vertex normals (flip the ones that disagree). saves hand-checking winding."
    p, n, uv, idx = mesh; t = idx.reshape(-1, 3).copy(); a, b, c = p[t[:, 0]], p[t[:, 1]], p[t[:, 2]]
    bad = (np.cross(b - a, c - a) * n[t].sum(1)).sum(-1) < 0; t[bad] = t[bad][:, [0, 2, 1]]
    return p, n, uv, t.ravel()

def transform(mesh, M):
    "bake a 4x4 into a mesh (for building compound meshes)"
    p, n, uv, idx = mesh; R = M[:3, :3]; nn = n @ np.linalg.inv(R)   # inverse-transpose, row vectors
    return (p @ R.T + M[:3, 3]).astype(f32), (nn / np.linalg.norm(nn, axis=-1, keepdims=True)).astype(f32), uv, idx

UNIT0 = {'box': box, 'cyl': cylinder, 'cone': lambda: cylinder(24, True, 1.0, 0.0), 'sphere': sphere, 'capsule': capsule, 'plane': plane, 'quad': quad}
UNIT = {k: (lambda f=f: orient(f())) for k, f in UNIT0.items()}
