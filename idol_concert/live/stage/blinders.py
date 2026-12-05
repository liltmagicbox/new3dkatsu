"""audience blinders: warm 2-lite panels on the front truss, flash on big hits (chorus drop, confetti, cue "blinder")."""
import numpy as np
from OpenGL.GL import glDrawArraysInstanced, glMemoryBarrier, GL_TRIANGLES, GL_TRIANGLE_STRIP, GL_SHADER_STORAGE_BARRIER_BIT, glEnable, glDisable, GL_CULL_FACE
from live.core import gpu
from live.core.gpu import Buffer, Program
from live.core.mathx import norm, f32, hexrgb, trs
from live.render.structs import LIGHT
from live.world.materials import ID

class Blinders:
    "warm 2-lite blinders on the front truss, facing the audience: flash on hits"
    def __init__(s, show): s.show = show
    def init(s, world, r):
        x = np.array([-15, -10.5, -6, 6, 10.5, 15], f32); s.pos = np.stack([x, np.full(6, 11.6), np.full(6, -0.9)], -1); s.level = 0.0
    def update(s, ctx):
        b, cue = ctx.beat[0], ctx.cue; hit = 0.0
        if ctx.cue.section.startswith(('chorus', 'drop')) and ctx.cue.sec_bar < 0.5: hit = np.exp(-(b % 4) * 4)   # the drop into the chorus
        if cue.get('blinder') and (b % 4) < 1.0: hit = np.exp(-(b % 4) * 5)
        if cue.get('confetti') is not None and 0 <= ctx.t - s.show.bar_t(cue['confetti']) < 0.6: hit = 1.0
        s.level = hit
    def opaque(s, r):
        M = trs(s.pos, None, [0.75, 0.38, 0.22]); lens = trs(s.pos + [0, 0, 0.115], None, [0.62, 0.26, 0.01])
        warm = np.array([[1.0, 0.62, 0.3, 0.02 + 60 * s.level]] * 6, f32)
        r.draw_dynamic([('box', M, ID['fixture_body'], None), ('box', lens, ID['lens'], warm)])
    def lights(s):
        if s.level < 0.02: return None
        L = np.zeros(6, LIGHT); L['pos'][:, :3] = s.pos; L['pos'][:, 3] = 80; L['dir'][:, :3] = norm(np.array([0, -0.45, 1], f32)); L['dir'][:, 3] = 1
        L['col'][:, :3] = np.array([1.0, 0.62, 0.3], f32) * 9000 * s.level; L['col'][:, 3] = 0.15; L['cone'] = (np.cos(0.75), np.cos(0.45), 0.3, 0)
        return L
