"""follow-spot shadows: performers (and props) rendered depth-only from each follow spot into a depth array.
cheap because the casters are few; receivers are everything that uses pbr.glsl."""
import numpy as np
from OpenGL.GL import *
from live.core import gpu
from live.core.gpu import Tex, _new
from live.core.mathx import look_at, perspective, gpu_mat, f32

SIZE = 1024

class Shadows:
    def __init__(s, show): s.show = show
    def init(s, world, r):
        s.fx = next((m for m in world.modules if hasattr(m, 'is_follow')), None)
        s.casters = [m for m in world.modules if hasattr(m, 'blocking') or type(m).__name__ == 'Props']
        if s.fx is None: return
        s.idx = np.where(s.fx.is_follow)[0][:4]; s.fx.shadow_idx, s.fx.shadow_layers = s.idx, np.arange(len(s.idx), dtype=f32)
        s.tex = _new(glCreateTextures, GL_TEXTURE_2D_ARRAY); glTextureStorage3D(s.tex, 1, GL_DEPTH_COMPONENT32F, SIZE, SIZE, len(s.idx))
        for k, v in ((GL_TEXTURE_MIN_FILTER, GL_LINEAR), (GL_TEXTURE_MAG_FILTER, GL_LINEAR), (GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE), (GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE),
                     (GL_TEXTURE_COMPARE_MODE, GL_COMPARE_REF_TO_TEXTURE), (GL_TEXTURE_COMPARE_FUNC, GL_GEQUAL)): glTextureParameteri(s.tex, k, v)   # hardware PCF
        s.fbos = []
        for i in range(len(s.idx)):
            f = _new(glCreateFramebuffers); glNamedFramebufferTextureLayer(f, GL_DEPTH_ATTACHMENT, s.tex, 0, i); glNamedFramebufferDrawBuffer(f, GL_NONE); s.fbos.append(f)
        s.vps = np.zeros((4, 4, 4), f32)
    def prepass(s, r):
        if s.fx is None: return
        fx = s.fx; prog = r.prog['shadow']; r.depth_only = prog
        gpu.depth(True, True); gpu.blend(None); glEnable(GL_CULL_FACE); glCullFace(GL_FRONT)   # back faces into the map: less acne
        for i, fi in enumerate(s.idx):
            pos = fx.pivot[fi] + fx.dir[fi] * 0.3; up = (0, 1, 0) if abs(fx.dir[fi][1]) < 0.95 else (1, 0, 0)
            VP = perspective(np.degrees(fx.half_out[fi] * 2.6), 1.0, 0.5) @ look_at(pos, pos + fx.dir[fi], up); s.vps[i] = gpu_mat(VP[None])[0]
            glBindFramebuffer(GL_FRAMEBUFFER, s.fbos[i]); glViewport(0, 0, SIZE, SIZE); glClearDepth(0.0); glClear(GL_DEPTH_BUFFER_BIT)
            prog.set('u_vp', VP); r.prog['shadow_skin'].set('u_vp', VP)
            for m in s.casters: m.opaque(r)
        glCullFace(GL_BACK); r.depth_only = None
        u = np.zeros(1, [('vp', '<f4', (4, 4, 4)), ('texel', '<f4', 4)]); u['vp'] = s.vps; u['texel'] = (1 / SIZE, 0, 0, 0)
        o, n = r.ring.push(u); r.ring.buf.ubo(1, o, n); glBindTextureUnit(4, s.tex)
