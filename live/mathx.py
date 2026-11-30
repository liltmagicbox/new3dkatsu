"""numpy math. matrices are row-major numpy, used as M @ column_vector (same as GLSL math).
GPU wants column-major -> upload M.T (or transpose=GL_TRUE for uniforms).
every function takes batches: (...,3) vectors, (...,4,4) matrices. no python loops per entity.
"""
import numpy as np
f32 = np.float32

def v3(*a): return np.array(a, f32)
def norm(v, axis=-1): return v / np.maximum(np.linalg.norm(v, axis=axis, keepdims=True), 1e-9)
def lerp(a, b, t): return a + (b - a) * t
def smooth(t): t = np.clip(t, 0, 1); return t * t * (3 - 2 * t)
def hexrgb(h): h = h.lstrip('#'); return np.array([int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)], f32) ** 2.2   # sRGB -> linear

def perspective(fovy_deg, aspect, near=0.1):
    "infinite reverse-Z (near->1, far->0). pair with glClipControl(LOWER_LEFT, ZERO_TO_ONE) + GL_GREATER."
    f = 1 / np.tan(np.radians(fovy_deg) / 2)
    return np.array([[f / aspect, 0, 0, 0], [0, f, 0, 0], [0, 0, 0, near], [0, 0, -1, 0]], f32)

def look_at(eye, target, up=(0, 1, 0)):
    eye, target, up = (np.asarray(x, f32) for x in (eye, target, up))
    z = norm(eye - target); x = norm(np.cross(up, z)); y = np.cross(z, x)
    m = np.eye(4, dtype=f32); m[0, :3], m[1, :3], m[2, :3] = x, y, z; m[:3, 3] = -m[:3, :3] @ eye
    return m

# ---- batched rotations: angle arrays (N,) -> (N,3,3)
def _rot(a, i, j):
    a = np.asarray(a, f32); c, s = np.cos(a), np.sin(a); r = np.zeros(a.shape + (3, 3), f32)
    k = 3 - i - j; r[..., k, k] = 1; r[..., i, i] = c; r[..., j, j] = c; r[..., i, j] = -s; r[..., j, i] = s
    return r
def rx(a): return _rot(a, 1, 2)
def ry(a): return _rot(a, 2, 0)
def rz(a): return _rot(a, 0, 1)

def trs(pos, rot=None, scale=None):
    "pos (N,3), rot (N,3,3)|None, scale -> (N,4,4).  M = T R S"
    pos = np.atleast_2d(np.asarray(pos, f32)); n = len(pos)
    m = np.zeros((n, 4, 4), f32); m[:, 3, 3] = 1
    r = np.broadcast_to(np.eye(3, dtype=f32), (n, 3, 3)) if rot is None else np.asarray(rot, f32)
    if scale is not None: r = r * np.broadcast_to(np.asarray(scale, f32), (n, 3))[:, None, :]   # scale: scalar | (3,) | (N,1) | (N,3)
    m[:, :3, :3] = r; m[:, :3, 3] = pos
    return m

def dir_to_rot(d, up=(0, 1, 0)):
    "(N,3) directions -> (N,3,3) rotation taking local -Y to d (fixtures/beams hang down by default)"
    d = norm(np.asarray(d, f32)); up = np.broadcast_to(np.asarray(up, f32), d.shape)
    alt = np.where(np.abs((d * up).sum(-1, keepdims=True)) > 0.99, np.array([1, 0, 0], f32), up)
    x = norm(np.cross(alt, d)); z = np.cross(d, x)   # right handed: x * y(-d) = z
    return np.stack([x, -d, z], -1)   # columns: x, y(=-d), z

def gpu_mat(m):
    "(N,4,4) row-major -> memory layout of GLSL column-major mat4"
    return np.ascontiguousarray(np.swapaxes(m, -1, -2))
