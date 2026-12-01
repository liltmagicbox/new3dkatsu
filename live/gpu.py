"""thin OpenGL 4.5 layer. DSA only (glCreate*/glNamed*) -> no bind-to-edit.
everything going in is a numpy array. read docs/learn/m0_base.md for the why.
"""
import ctypes, os, re, numpy as np
from OpenGL.GL import *

SHADER_DIR = os.path.join(os.path.dirname(__file__), 'shaders')
PERSIST = GL_MAP_WRITE_BIT | GL_MAP_PERSISTENT_BIT | GL_MAP_COHERENT_BIT

def _new(fn, *a):
    "glCreateX(n, out) -> one id. (pyopengl wants the out array)"
    x = np.zeros(1, np.uint32); fn(*a, 1, x); return int(x[0])

def align(n, a=256): return (n + a - 1) // a * a

# ---------------------------------------------------------------- buffers
class Buffer:
    "immutable storage (glNamedBufferStorage). dynamic=SubData allowed, persistent=mapped numpy view in .map"
    def __init__(s, data, dynamic=True, persistent=False):
        arr = data if isinstance(data, np.ndarray) else None
        s.size = arr.nbytes if arr is not None else int(data)
        s.id = _new(glCreateBuffers)
        glNamedBufferStorage(s.id, s.size, arr, (GL_DYNAMIC_STORAGE_BIT if dynamic else 0) | (PERSIST if persistent else 0))
        s.map = None
        if persistent: s.map = np.ctypeslib.as_array((ctypes.c_uint8 * s.size).from_address(glMapNamedBufferRange(s.id, 0, s.size, PERSIST)))
    def write(s, arr, offset=0): arr = np.ascontiguousarray(arr); glNamedBufferSubData(s.id, offset, arr.nbytes, arr)
    def read(s, dtype, count, offset=0): out = np.zeros(count, dtype); glGetNamedBufferSubData(s.id, offset, out.nbytes, out); return out
    def ssbo(s, idx, offset=0, size=None): glBindBufferRange(GL_SHADER_STORAGE_BUFFER, idx, s.id, offset, size or s.size - offset)
    def ubo(s, idx, offset=0, size=None): glBindBufferRange(GL_UNIFORM_BUFFER, idx, s.id, offset, size or s.size - offset)

class Ring:
    """per-frame streaming memory. 3 slots in one persistent mapped buffer + fences.
    CPU writes slot i while GPU still reads slot i-1, i-2. no glBufferSubData, no driver copy."""
    def __init__(s, per_frame, frames=3):
        s.per, s.n, s.i, s.head = align(per_frame), frames, 0, 0
        s.buf = Buffer(s.per * frames, dynamic=False, persistent=True); s.fences = [None] * frames
    def begin(s):
        s.i, s.head = (s.i + 1) % s.n, 0
        f = s.fences[s.i]
        if f: glClientWaitSync(f, GL_SYNC_FLUSH_COMMANDS_BIT, 2_000_000_000); glDeleteSync(f); s.fences[s.i] = None
    def alloc(s, dtype, count):
        "-> (offset, nbytes, numpy view into mapped memory). write directly into the view."
        dt = np.dtype(dtype); n = dt.itemsize * count; o = s.i * s.per + s.head
        assert s.head + n <= s.per, f'ring overflow {s.head + n} > {s.per}'
        s.head = align(s.head + n); return o, n, s.buf.map[o:o + n].view(dt)
    def push(s, arr):
        arr = np.ascontiguousarray(arr); o, n, v = s.alloc(arr.dtype, arr.size); v[:] = arr.reshape(-1); return o, n
    def end(s): s.fences[s.i] = glFenceSync(GL_SYNC_GPU_COMMANDS_COMPLETE, 0)

# ---------------------------------------------------------------- shaders
STAGE = {'.vert': GL_VERTEX_SHADER, '.frag': GL_FRAGMENT_SHADER, '.comp': GL_COMPUTE_SHADER, '.geom': GL_GEOMETRY_SHADER}

def load_src(name, deps):
    "read shader file, expand #include \"x.glsl\" recursively. deps collects file paths for hot reload."
    path = os.path.join(SHADER_DIR, name); deps.add(path)
    out = []
    for i, line in enumerate(open(path, encoding='utf8').read().splitlines()):
        m = re.match(r'\s*#include\s+"(.+)"', line)
        out.append(load_src(m.group(1), deps) + f'\n#line {i + 2}' if m else line)
    return '\n'.join(out)

class Program:
    "files by extension -> stages. hot reload: call .check() sometimes; on compile error the old program stays."
    def __init__(s, *files, defines=None):
        s.files, s.defines, s.id, s.locs, s.deps, s.mtime = files, defines or {}, 0, {}, set(), 0
        if not s.reload(): raise RuntimeError(f'shader failed: {files}')
    def reload(s):
        deps = set(); head = '#version 450 core\n' + ''.join(f'#define {k} {v}\n' for k, v in s.defines.items()) + '#line 1\n'
        shaders = []
        try:
            for f in s.files:
                sh = glCreateShader(STAGE[os.path.splitext(f)[1]]); shaders.append(sh)
                glShaderSource(sh, head + load_src(f, deps)); glCompileShader(sh)
                if not glGetShaderiv(sh, GL_COMPILE_STATUS): raise RuntimeError(f'{f}:\n{glGetShaderInfoLog(sh).decode()}')
            p = glCreateProgram()
            for sh in shaders: glAttachShader(p, sh)
            glLinkProgram(p)
            if not glGetProgramiv(p, GL_LINK_STATUS): raise RuntimeError(f'link {s.files}:\n{glGetProgramInfoLog(p).decode()}')
        except Exception as e:
            print('[shader]', e); return False
        finally:
            for sh in shaders: glDeleteShader(sh)
        if s.id: glDeleteProgram(s.id)
        s.id, s.locs, s.deps = p, {}, deps; s.mtime = max(os.path.getmtime(d) for d in deps); return True
    def check(s):
        if max(os.path.getmtime(d) for d in s.deps) > s.mtime: print('[shader] reload', s.files); s.reload()
    def use(s): glUseProgram(s.id); return s
    def loc(s, name):
        if name not in s.locs: s.locs[name] = glGetUniformLocation(s.id, name)
        return s.locs[name]
    def set(s, name, v):
        "glProgramUniform* by python type. no need to bind first (DSA)."
        l = s.loc(name)
        if l < 0: return s
        if isinstance(v, (bool, int, np.integer)): glProgramUniform1i(s.id, l, int(v))
        elif isinstance(v, (float, np.floating)): glProgramUniform1f(s.id, l, float(v))
        else:
            a = np.asarray(v, np.float32)
            if a.shape == (4, 4): glProgramUniformMatrix4fv(s.id, l, 1, GL_TRUE, a)
            else: [None, glProgramUniform1fv, glProgramUniform2fv, glProgramUniform3fv, glProgramUniform4fv][a.shape[-1]](s.id, l, 1, a)
        return s
    def dispatch(s, n, local=256): glDispatchCompute((n + local - 1) // local, 1, 1)

# ---------------------------------------------------------------- textures / framebuffers
class Tex:
    def __init__(s, w, h, fmt=GL_RGBA16F, levels=1, filt=GL_LINEAR, wrap=GL_CLAMP_TO_EDGE, data=None, mipfilt=None):
        s.w, s.h, s.fmt, s.levels = w, h, fmt, levels
        s.id = _new(glCreateTextures, GL_TEXTURE_2D); glTextureStorage2D(s.id, levels, fmt, w, h)
        glTextureParameteri(s.id, GL_TEXTURE_MIN_FILTER, mipfilt or (GL_LINEAR_MIPMAP_LINEAR if levels > 1 else filt))
        glTextureParameteri(s.id, GL_TEXTURE_MAG_FILTER, filt)
        for k in (GL_TEXTURE_WRAP_S, GL_TEXTURE_WRAP_T): glTextureParameteri(s.id, k, wrap)
        if data is not None: s.upload(data)
    def upload(s, data, level=0):
        "data: uint8 HxWxC or float32 HxWxC"
        h, w = data.shape[:2]; c = data.shape[2] if data.ndim == 3 else 1
        glTextureSubImage2D(s.id, level, 0, 0, w, h, [0, GL_RED, GL_RG, GL_RGB, GL_RGBA][c], GL_FLOAT if data.dtype == np.float32 else GL_UNSIGNED_BYTE, np.ascontiguousarray(data))
        if s.levels > 1: glGenerateTextureMipmap(s.id)
    def bind(s, unit): glBindTextureUnit(unit, s.id)
    def mip_size(s, l): return max(1, s.w >> l), max(1, s.h >> l)

class Fbo:
    def __init__(s, colors=(), depth=None, level=0):
        s.id = _new(glCreateFramebuffers); s.colors, s.depth = list(colors), depth
        for i, t in enumerate(s.colors): glNamedFramebufferTexture(s.id, GL_COLOR_ATTACHMENT0 + i, t.id, level)
        if depth: glNamedFramebufferTexture(s.id, GL_DEPTH_ATTACHMENT, depth.id, 0)
        if s.colors: glNamedFramebufferDrawBuffers(s.id, len(s.colors), [GL_COLOR_ATTACHMENT0 + i for i in range(len(s.colors))])
        t = (s.colors or [depth])[0]; s.w, s.h = t.mip_size(level)
        st = glCheckNamedFramebufferStatus(s.id, GL_FRAMEBUFFER); assert st == GL_FRAMEBUFFER_COMPLETE, hex(st)
    def bind(s): glBindFramebuffer(GL_FRAMEBUFFER, s.id); glViewport(0, 0, s.w, s.h); return s

# ---------------------------------------------------------------- meshes: one pool, multi-draw-indirect
VERT = np.dtype([('p', '<f4', 3), ('n', '<f4', 3), ('uv', '<f4', 2)])   # 32 bytes
SKVERT = np.dtype([('p', '<f4', 3), ('n', '<f4', 3), ('uv', '<f4', 2), ('j', '<u2', 4), ('w', '<f4', 4)])   # 56 bytes: + 4 joints, 4 weights
CMD = np.dtype([('count', '<u4'), ('inst', '<u4'), ('first', '<u4'), ('base', '<i4'), ('binst', '<u4')])  # DrawElementsIndirectCommand
MAX_INST = 1 << 20

class MeshPool:
    """all meshes live in ONE vbo + ONE ebo. a mesh is just (first_index, count, base_vertex).
    attr 7 = instance index: buffer [0,1,2..] with divisor 1. MDI's baseInstance offsets it,
    so the vertex shader gets a global instance id without gl_DrawID / GL 4.6."""
    def __init__(s, skinned=False): s.parts, s.meshes, s.nv, s.ni, s.fmt = [], {}, 0, 0, SKVERT if skinned else VERT
    def add(s, name, mesh, joints=None, weights=None):
        p, n, uv, idx = mesh; v = np.zeros(len(p), s.fmt); v['p'], v['n'], v['uv'] = p, n, uv
        if joints is not None: v['j'], v['w'] = joints, weights
        s.meshes[name] = (s.ni, len(idx), s.nv); s.parts.append((v, idx.astype(np.uint32))); s.nv += len(v); s.ni += len(idx); return name
    def build(s):
        if not s.parts: s.vao = None; return s
        vb = Buffer(np.concatenate([p[0] for p in s.parts]), dynamic=False); eb = Buffer(np.concatenate([p[1] for p in s.parts]), dynamic=False)
        ib = Buffer(np.arange(MAX_INST, dtype=np.uint32), dynamic=False)
        s.vao = vao = _new(glCreateVertexArrays); s.bufs = (vb, eb, ib)
        glVertexArrayVertexBuffer(vao, 0, vb.id, 0, s.fmt.itemsize); glVertexArrayElementBuffer(vao, eb.id)
        for loc, off, n in ((0, 0, 3), (1, 12, 3), (2, 24, 2)) + (((4, 40, 4),) if s.fmt is SKVERT else ()):
            glEnableVertexArrayAttrib(vao, loc); glVertexArrayAttribFormat(vao, loc, n, GL_FLOAT, GL_FALSE, off); glVertexArrayAttribBinding(vao, loc, 0)
        if s.fmt is SKVERT: glEnableVertexArrayAttrib(vao, 3); glVertexArrayAttribIFormat(vao, 3, 4, GL_UNSIGNED_SHORT, 32); glVertexArrayAttribBinding(vao, 3, 0)
        glVertexArrayVertexBuffer(vao, 1, ib.id, 0, 4); glVertexArrayBindingDivisor(vao, 1, 1)
        glEnableVertexArrayAttrib(vao, 7); glVertexArrayAttribIFormat(vao, 7, 1, GL_UNSIGNED_INT, 0); glVertexArrayAttribBinding(vao, 7, 1)
        return s
    def cmds(s, groups):
        "groups: [(mesh_name, n_instances)] in instance order -> CMD array (contiguous instance ranges)"
        c = np.zeros(len(groups), CMD); b = 0
        for i, (name, n) in enumerate(groups): f, cnt, bv = s.meshes[name]; c[i] = (cnt, n, f, bv, b); b += n
        return c

def draw_indirect(pool, cmd_buf, n, offset=0):
    glBindVertexArray(pool.vao); glBindBuffer(GL_DRAW_INDIRECT_BUFFER, cmd_buf.id)
    glMultiDrawElementsIndirect(GL_TRIANGLES, GL_UNSIGNED_INT, ctypes.c_void_p(offset), n, 0)

# ---------------------------------------------------------------- misc state helpers
def blend(mode):
    "None | 'add' | 'alpha'"
    if mode is None: glDisable(GL_BLEND); return
    glEnable(GL_BLEND); glBlendEquation(GL_FUNC_ADD)
    glBlendFunc(*{'add': (GL_ONE, GL_ONE), 'alpha': (GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA), 'premul': (GL_ONE, GL_ONE_MINUS_SRC_ALPHA)}[mode])

def depth(test=True, write=True, func=GL_GREATER):
    "reverse-Z: depth 1 = near, 0 = far. GL_GREATER. much better precision for a 100m hall."
    (glEnable if test else glDisable)(GL_DEPTH_TEST); glDepthMask(write); glDepthFunc(func)

def empty_vao():
    global _EMPTY
    if not globals().get('_EMPTY'): _EMPTY = _new(glCreateVertexArrays)
    glBindVertexArray(_EMPTY)

def fullscreen(): empty_vao(); glDrawArrays(GL_TRIANGLES, 0, 3)
