"""LED screens: center (VJ or IMAG composite) + two side screens (IMAG).
IMAG = a broadcast camera rendered offscreen every frame (renderer.render_view), framing one member waist-up.
the content textures are mipmapped: their 1x1 mip is the average color -> spill light in pbr.glsl (no CPU readback).
"""
import numpy as np
from OpenGL.GL import glCopyImageSubData, glGenerateTextureMipmap, GL_TEXTURE_2D, GL_RGBA16F
from live.core import gpu
from live.core.gpu import Tex, Fbo, Program
from live.core.camera import Camera
from live.render.pipeline import Target
from live.core.mathx import f32, norm
from live.world.materials import ID

VJ = {'stars': 0, 'title': 1, 'prism': 2, 'imag': 3, 'tunnel': 4}
ORDER = [2, 0, 1, 3, 4]   # who the IMAG director cuts to

class Screen:
    def __init__(s, show, imag_size=(640, 360), vj_size=(768, 432)):
        s.show, s.isz, s.vsz = show, imag_size, vj_size
    def init(s, world, r):
        v = world.venue; s.quads = v.screen_quads; c = v.cfg['screen']
        s.tg = Target(*s.isz); lv = int(np.log2(max(s.isz))) + 1
        s.imag = Tex(*s.isz, GL_RGBA16F, levels=lv); s.vjt = Tex(*s.vsz, GL_RGBA16F, levels=int(np.log2(max(s.vsz))) + 1); s.vjf = Fbo([s.vjt])
        s.vj, s.prog = Program('common/fullscreen.vert', 'stage/vj.frag'), Program('mesh/mesh.vert', 'stage/screen.frag')
        s.cam = Camera(fov=12); s.cam_target = np.array([0, 2.7, -4], f32); s.cam_eye = np.array([0, 5.5, 46], f32)
        s.perf = next((m for m in world.modules if hasattr(m, 'blocking')), None)
        s.subject = 2; s.mode = 'stars'; s.nits = 3.0
        # spill lights: two halves of the center wall + the side screens. w = softening radius^2
        cy, cz, sx = c['y'] + c['h'] / 2, c['z'] + 1.5, c['side_x']
        s.spill_pos = np.array([[-c['w'] / 4, cy, cz, 40], [c['w'] / 4, cy, cz, 40], [-sx + 1.5, c['side_y'] + c['side_h'] / 2, c['side_z'] + 1.5, 20], [sx - 1.5, c['side_y'] + c['side_h'] / 2, c['side_z'] + 1.5, 20]], f32)
        area_c, area_s = c['w'] * c['h'] / 2, c['side_w'] * c['side_h']
        s.spill_k = np.array([area_c, area_c, area_s, area_s], f32) * 0.9
        s.crop = np.array([(c['w'] / c['h']) / (s.vsz[0] / s.vsz[1]), (c['side_w'] / c['side_h']) / (s.isz[0] / s.isz[1])], f32)
        s.grid = np.array([[c['w'] / 0.055, c['h'] / 0.055], [c['side_w'] / 0.055, c['side_h'] / 0.055], [c['side_w'] / 0.055, c['side_h'] / 0.055]], f32)   # 55mm "pitch" cells
    def programs(s): return [s.vj, s.prog]

    def update(s, ctx):
        cue = ctx.cue; m = cue.get('screen', 'vj:stars'); s.side = cue.get('screen_side', 'imag'); s.mode = 'imag' if m == 'imag' else m.split(':')[-1]
        s.ctx = ctx; bar = ctx.beat[1]
        if s.perf is None: return
        k = int(bar // 2); s.subject = 2 if ctx.cue.section.startswith('chorus') and ctx.cue.sec_bar < 2 else ORDER[k % len(ORDER)] % s.perf.P
        p = s.perf.pos[s.subject]
        eye = np.array([0, 5.2, 46], f32) if p[2] < 1.0 else np.array([2.5 * np.sign(p[0] + 1e-3), 3.6, 1.2], f32)
        tgt = p + [0, 1.25, 0]; a = 1 - np.exp(-max(ctx.dt, 1e-3) * 6)
        if np.linalg.norm(eye - s.cam_eye) > 1: s.cam_eye, s.cam_target = eye, tgt   # hard cut
        s.cam_target = s.cam_target + (tgt - s.cam_target) * a
        d = np.linalg.norm(s.cam_target - s.cam_eye); fov = np.degrees(2 * np.arctan(0.85 / d))
        s.cam.look(s.cam_eye, s.cam_target, fov); s.cam.near = 0.5

    def prepass(s, r):
        from OpenGL.GL import glClearColor, glClear, GL_COLOR_BUFFER_BIT
        if s.perf is not None:
            r.render_view(s.tg, s.cam, 'imag')
            glCopyImageSubData(s.tg.hdr.id, GL_TEXTURE_2D, 0, 0, 0, 0, s.imag.id, GL_TEXTURE_2D, 0, 0, 0, 0, s.isz[0], s.isz[1], 1)
            glGenerateTextureMipmap(s.imag.id)
        ctx = s.ctx; pal = s.show.palette(ctx.cue) if s.mode != 'imag' else s.show.member_rgb
        gpu.depth(False, False); gpu.blend(None); s.vjf.bind(); s.imag.bind(5)
        p = s.vj.use(); p.set('u_mode', VJ.get(s.mode, 0)).set('u_time', float(ctx.t)).set('u_beat', float(ctx.beat[0])).set('u_energy', float(ctx.beat[3])).set('u_aspect', s.vsz[0] / s.vsz[1])
        p.set('u_npal', min(len(pal), 5)).set('u_frame', s.show.member_rgb[s.subject] if s.perf else np.ones(3, f32))
        for i, c in enumerate(pal[:5]): p.set(f'u_pal[{i}]', c)
        gpu.fullscreen(); glGenerateTextureMipmap(s.vjt.id)
        s.imag.bind(5); s.vjt.bind(6)

    def opaque(s, r):
        tint = np.array([[*s.grid[0], s.crop[0], 1.0], [*s.grid[1], s.crop[1], 0.85], [*s.grid[2], s.crop[1], 0.85]], f32)   # cells x, cells y, crop, brightness
        info_src = np.array([0, 1, 1]) if s.side == 'imag' else np.zeros(3, int)   # cue screen_side: 'imag' | 'vj'
        from live.render.batch import pack
        inst, cmd = pack(r.pool, [('quad', s.quads, ID['screen'], tint)]); inst['info'][:, 1] = info_src
        io, n = r.ring.push(inst); co, _ = r.ring.push(cmd); r.ring.buf.ssbo(1, io, n)
        s.prog.use().set('u_nits', s.nits); gpu.draw_indirect(r.pool, r.ring.buf, len(cmd), co)

    def spill(s):
        col = np.zeros((4, 4), f32); col[:, :3] = (s.spill_k * s.nits * 0.5)[:, None]; col[:, 3] = [0, 0, 1, 1]
        return s.spill_pos, col
