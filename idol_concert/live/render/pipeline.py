"""frame graph (fixed order, see docs/DESIGN.md 5):
  prepass (compute / offscreen like IMAG)  ->  HDR main (opaque -> additive)  ->  bloom  ->  tonemap -> LDR  ->  window
"""
import numpy as np
from OpenGL.GL import *
from live.core import gpu
from live.core.gpu import Tex, Fbo, Program, Ring, MeshPool
from live.core.geom import UNIT
from live.core.mathx import gpu_mat, f32
from live.render.structs import FRAME, LIGHT, B_FRAME, B_MAT, B_LIGHT

BLOOM_LEVELS = 6

class Target:
    """an HDR view: color + depth (+ optional surface buffer: normal/roughness/gloss for SSR).
    fbo: opaque (writes surf)   fbo_add: additive (must not touch surf)   nodepth: volumes (sample the depth texture)"""
    def __init__(s, w, h, surf=False):
        s.w, s.h = w, h; s.hdr = Tex(w, h, GL_RGBA16F); s.dep = Tex(w, h, GL_DEPTH_COMPONENT32F, filt=GL_NEAREST)
        s.surf = Tex(w, h, GL_RGBA8, filt=GL_NEAREST) if surf else None
        s.fbo = Fbo([s.hdr, s.surf] if surf else [s.hdr], s.dep); s.fbo_add = Fbo([s.hdr], s.dep); s.nodepth = Fbo([s.hdr])

class Renderer:
    def __init__(s, w, h):
        glClipControl(GL_LOWER_LEFT, GL_ZERO_TO_ONE)   # reverse-Z with full float precision
        s.pool = MeshPool()
        for k, f in UNIT.items(): s.pool.add(k, f())
        s.skin_pool = MeshPool(skinned=True)   # skinned glTF primitives (render/skinned.py)
        from live.render.textures import TexArray
        try: import PIL; s.textures = TexArray()   # asset textures (optional: Pillow)
        except ImportError: s.textures = None
        s.ring = Ring(24 << 20)
        s.prog = {'mesh': Program('mesh/mesh.vert', 'mesh/mesh.frag'), 'down': Program('common/fullscreen.vert', 'post/bloom_down.frag'),
                  'up': Program('common/fullscreen.vert', 'post/bloom_up.frag'), 'tone': Program('common/fullscreen.vert', 'post/tonemap.frag'),
                  'ssr': Program('common/fullscreen.vert', 'post/ssr.frag'), 'shadow': Program('mesh/shadow.vert', 'mesh/shadow.frag'),
                  'skin': Program('mesh/skin.vert', 'mesh/mesh.frag'), 'shadow_skin': Program('mesh/skin.vert', 'mesh/shadow.frag', defines={'DEPTH_ONLY': 1}), 'add': Program('common/fullscreen.vert', 'post/add_tex.frag')}
        s.resize(w, h)
        s.exposure, s.bloom_mix, s.bloom_threshold = 1.0, 0.06, 0.0
        s.haze = [1.0, 0.55, 1.0]   # density, anisotropy g, ambient scatter strength
        s.frame_no = 0; s.stats = {}; s.depth_only = None   # set to a Program -> draw_* render depth only (shadow pass)

    def build(s):
        "after all meshes are added"
        s.pool.build(); s.skin_pool.build()
        if s.textures is not None: s.textures.build()
        return s

    def resize(s, w, h):
        s.w, s.h = w, h
        s.target = Target(w, h, surf=True); s.hdr, s.dep = s.target.hdr, s.target.dep
        s.ssr_tex = Tex(w // 2, h // 2, GL_RGBA16F); s.ssr_fbo = Fbo([s.ssr_tex]); s.ssr_on = True
        s.bloom = Tex(w // 2, h // 2, GL_RGBA16F, levels=BLOOM_LEVELS, mipfilt=GL_LINEAR_MIPMAP_NEAREST); s.bfbo = [Fbo([s.bloom], level=l) for l in range(BLOOM_LEVELS)]
        s.ldr = Tex(w, h, GL_RGBA8); s.out = Fbo([s.ldr])

    def programs(s): return list(s.prog.values())

    def frame_data(s, cam, t, beat, lights, amb, spill=None, size=None):
        w, h = size or (s.w, s.h); V, P, eye = cam.matrices(w / h, t); VP = P @ V
        f = np.zeros(1, FRAME)
        f['view'], f['proj'], f['vp'], f['ivp'] = gpu_mat(V), gpu_mat(P), gpu_mat(VP), gpu_mat(np.linalg.inv(VP))
        f['cam'] = (*eye, t); f['beat'] = beat; f['res'] = (w, h, 1 / w, 1 / h)
        f['haze'] = (s.haze[0], s.haze[1], s.haze[2], s.exposure); f['misc'] = (cam.near, len(lights), 0, s.frame_no); f['amb'][0, :3] = amb
        if spill is not None: f['spill_pos'], f['spill_col'] = spill
        s.V, s.P, s.VP, s.eye = V, P, VP, eye
        return f

    def render(s, scene, cam, t, beat):
        "scene: object with .lights() .ambient() .prepass(r) .opaque(r) .volume(r) .additive(r) .spill()"
        s.ring.begin(); s.frame_no += 1; s.t, s.beat, s.scene = t, beat, scene
        lights = scene.lights(); s.nlights = len(lights)
        if not len(lights): lights = np.zeros(1, LIGHT)
        s.lights_arr, s.amb, s.spill = lights, scene.ambient(), scene.spill()
        o, n = s.ring.push(lights); s.ring.buf.ssbo(B_LIGHT, o, n)
        scene.materials.ssbo(B_MAT)
        if s.textures is not None: s.textures.bind(8)
        s.view = 'main'; s.frame_range = s.ring.push(s.frame_data(cam, t, beat, lights[:s.nlights], s.amb, s.spill)); s.ring.buf.ubo(B_FRAME, *s.frame_range)
        scene.prepass(s)   # compute sims, offscreen views (IMAG) ...
        s.view = 'main'; s.ring.buf.ubo(B_FRAME, *s.frame_range)
        s.scene_pass(s.target, scene)
        gpu.blend(None); gpu.depth(False, False)
        if s.ssr_on: s.reflections(s.target)
        s.post(t)
        s.ring.end()

    def scene_pass(s, tg, scene):
        "opaque -> volumes (color-only fbo, depth texture on unit 7) -> additive. used by main + offscreen views"
        gpu.depth(True, True)   # glClear obeys glDepthMask! (a pass that left it False = depth never cleared)
        tg.fbo.bind(); glClearColor(0, 0, 0, 0); glClearDepth(0.0); glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)
        gpu.blend(None); glEnable(GL_CULL_FACE)
        scene.opaque(s)
        glDisable(GL_CULL_FACE); gpu.blend('add')
        tg.nodepth.bind(); gpu.depth(False, False); tg.dep.bind(7); scene.volume(s)
        tg.fbo_add.bind(); gpu.depth(True, False); scene.additive(s)
        gpu.blend(None)

    def reflections(s, tg):
        "SSR at half res -> add onto hdr. reads hdr/surf/depth, writes a separate texture (no feedback)"
        s.ssr_fbo.bind(); tg.hdr.bind(0); tg.surf.bind(2); tg.dep.bind(7); s.prog['ssr'].use(); gpu.fullscreen()
        tg.nodepth.bind(); gpu.blend('add'); s.ssr_tex.bind(3); s.prog['add'].use(); gpu.fullscreen(); gpu.blend(None)

    def render_view(s, tg, cam, name):
        "render the scene from another camera into target tg (called from a module's prepass)"
        s.view = name; o, n = s.ring.push(s.frame_data(cam, s.t, s.beat, s.lights_arr[:s.nlights], s.amb, s.spill, (tg.w, tg.h))); s.ring.buf.ubo(B_FRAME, o, n)
        s.scene_pass(s.target if tg is None else tg, s.scene)
        s.view = 'main'; s.ring.buf.ubo(B_FRAME, *s.frame_range)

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

    def draw_skinned(s, items):
        from live.render.skinned import draw_skinned
        draw_skinned(s, items)
    def draw_static(s, batch): (s.depth_only or s.prog['mesh']).use(); batch.draw()
    def draw_dynamic(s, groups):
        from live.render.batch import draw_dynamic
        (s.depth_only or s.prog['mesh']).use(); draw_dynamic(s.pool, s.ring, groups)
