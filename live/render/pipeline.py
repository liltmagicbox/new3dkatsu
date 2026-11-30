"""frame graph (fixed order, see docs/DESIGN.md 5):
  prepass (compute / offscreen like IMAG)  ->  HDR main (opaque -> additive)  ->  bloom  ->  tonemap -> LDR  ->  window
"""
import numpy as np
from OpenGL.GL import *
from live import gpu
from live.gpu import Tex, Fbo, Program, Ring, MeshPool
from live.geom import UNIT
from live.mathx import gpu_mat, f32
from live.render.structs import FRAME, LIGHT, B_FRAME, B_MAT, B_LIGHT

BLOOM_LEVELS = 6

class Renderer:
    def __init__(s, w, h):
        glClipControl(GL_LOWER_LEFT, GL_ZERO_TO_ONE)   # reverse-Z with full float precision
        s.pool = MeshPool()
        for k, f in UNIT.items(): s.pool.add(k, f())
        s.extra_meshes = []   # scene modules may add meshes before build()
        s.ring = Ring(24 << 20)
        s.prog = {'mesh': Program('mesh.vert', 'mesh.frag'), 'down': Program('fullscreen.vert', 'bloom_down.frag'),
                  'up': Program('fullscreen.vert', 'bloom_up.frag'), 'tone': Program('fullscreen.vert', 'tonemap.frag')}
        s.resize(w, h)
        s.exposure, s.bloom_mix, s.bloom_threshold = 1.0, 0.06, 0.0
        s.haze = [1.0, 0.55, 1.0]   # density, anisotropy g, ambient scatter strength
        s.frame_no = 0; s.stats = {}

    def build(s):
        "after all meshes are added"
        s.pool.build(); return s

    def resize(s, w, h):
        s.w, s.h = w, h
        s.hdr = Tex(w, h, GL_RGBA16F); s.dep = Tex(w, h, GL_DEPTH_COMPONENT32F, filt=GL_NEAREST); s.main = Fbo([s.hdr], s.dep)
        s.main_nodepth = Fbo([s.hdr])   # volumes read the depth texture -> it must not be attached (feedback loop)
        s.bloom = Tex(w // 2, h // 2, GL_RGBA16F, levels=BLOOM_LEVELS, mipfilt=GL_LINEAR_MIPMAP_NEAREST); s.bfbo = [Fbo([s.bloom], level=l) for l in range(BLOOM_LEVELS)]
        s.ldr = Tex(w, h, GL_RGBA8); s.out = Fbo([s.ldr])

    def programs(s): return list(s.prog.values())

    def frame_data(s, cam, t, beat, lights, amb, spill=None):
        V, P, eye = cam.matrices(s.w / s.h, t); VP = P @ V
        f = np.zeros(1, FRAME)
        f['view'], f['proj'], f['vp'], f['ivp'] = gpu_mat(V), gpu_mat(P), gpu_mat(VP), gpu_mat(np.linalg.inv(VP))
        f['cam'] = (*eye, t); f['beat'] = beat; f['res'] = (s.w, s.h, 1 / s.w, 1 / s.h)
        f['haze'] = (s.haze[0], s.haze[1], s.haze[2], s.exposure); f['misc'] = (cam.near, len(lights), 0, s.frame_no); f['amb'][0, :3] = amb
        if spill is not None: f['spill_pos'], f['spill_col'] = spill
        s.V, s.P, s.VP, s.eye = V, P, VP, eye
        return f

    def render(s, scene, cam, t, beat):
        "scene: object with .lights() .ambient() .prepass(r) .opaque(r) .additive(r) .spill()"
        s.ring.begin(); s.frame_no += 1
        lights = scene.lights(); s.nlights = len(lights)
        if not len(lights): lights = np.zeros(1, LIGHT)
        s.frame_range = s.ring.push(s.frame_data(cam, t, beat, lights[:s.nlights], scene.ambient(), scene.spill())); s.ring.buf.ubo(B_FRAME, *s.frame_range)
        o, n = s.ring.push(lights); s.ring.buf.ssbo(B_LIGHT, o, n)
        scene.materials.ssbo(B_MAT)
        scene.prepass(s)
        s.ring.buf.ubo(B_FRAME, *s.frame_range)   # prepass may have bound another camera's frame
        # ---- main HDR pass
        s.main.bind(); glClearColor(0, 0, 0, 1); glClearDepth(0.0); glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)
        gpu.depth(True, True); gpu.blend(None); glEnable(GL_CULL_FACE)
        scene.opaque(s)
        glDisable(GL_CULL_FACE); gpu.blend('add')
        s.main_nodepth.bind(); gpu.depth(False, False); s.dep.bind(7); scene.volume(s)   # beams: raymarch, clip by depth texture (unit 7)
        s.main.bind(); gpu.depth(True, False); scene.additive(s)
        gpu.blend(None); gpu.depth(False, True)
        s.post(t)
        s.ring.end()

    def post(s, t):
        # bloom: hdr -> mip0 (karis+threshold) -> down chain -> up chain (additive)
        d, u = s.prog['down'], s.prog['up']; d.use(); d.set('src', 0)
        for l in range(BLOOM_LEVELS):
            src, sw, sh = (s.hdr, s.w, s.h) if l == 0 else (s.bloom, *s.bloom.mip_size(l - 1))
            src.bind(0); s.bfbo[l].bind()
            if l: glTextureParameteri(s.bloom.id, GL_TEXTURE_BASE_LEVEL, l - 1); glTextureParameteri(s.bloom.id, GL_TEXTURE_MAX_LEVEL, l - 1)
            d.set('texel', (1 / sw, 1 / sh)).set('first', int(l == 0)).set('threshold', s.bloom_threshold); gpu.fullscreen()
        u.use(); u.set('src', 0).set('radius', 1.0); gpu.blend('add'); s.bloom.bind(0)
        for l in range(BLOOM_LEVELS - 1, 0, -1):
            glTextureParameteri(s.bloom.id, GL_TEXTURE_BASE_LEVEL, l); glTextureParameteri(s.bloom.id, GL_TEXTURE_MAX_LEVEL, l)
            s.bfbo[l - 1].bind(); sw, sh = s.bloom.mip_size(l); u.set('texel', (1 / sw, 1 / sh)); gpu.fullscreen()
        gpu.blend(None); glTextureParameteri(s.bloom.id, GL_TEXTURE_BASE_LEVEL, 0); glTextureParameteri(s.bloom.id, GL_TEXTURE_MAX_LEVEL, 0)
        # tonemap -> LDR target
        tm = s.prog['tone'].use(); tm.set('hdr', 0).set('bloom', 1).set('exposure', s.exposure).set('bloom_mix', s.bloom_mix).set('time', float(t % 100))
        s.hdr.bind(0); s.bloom.bind(1); s.out.bind(); gpu.fullscreen()
        glTextureParameteri(s.bloom.id, GL_TEXTURE_MAX_LEVEL, 1000)

    def present(s, win_w, win_h):
        glBlitNamedFramebuffer(s.out.id, 0, 0, 0, s.w, s.h, 0, 0, win_w, win_h, GL_COLOR_BUFFER_BIT, GL_LINEAR)

    def read_ldr(s):
        px = np.zeros((s.h, s.w, 4), np.uint8); glGetTextureImage(s.ldr.id, 0, GL_RGBA, GL_UNSIGNED_BYTE, px.nbytes, px)
        return px[::-1, :, :3].copy()

    def draw_static(s, batch): s.prog['mesh'].use(); batch.draw()
    def draw_dynamic(s, groups):
        from live.render.batch import draw_dynamic
        s.prog['mesh'].use(); draw_dynamic(s.pool, s.ring, groups)
