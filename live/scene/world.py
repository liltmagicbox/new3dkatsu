"""World = venue + modules (lights, audience, performers, screen, lasers ...).
each module may implement: update(ctx), lights() -> LIGHT[], prepass(r), opaque(r), additive(r).
ctx = Ctx(t, dt, beat, cue) built by app every frame.
"""
import numpy as np
from live.scene import materials
from live.scene.venue import Venue
from live.render.batch import StaticBatch
from live.render.structs import LIGHT

class World:
    def __init__(s, r, modules=()):
        s.r = r; s.venue = Venue(); s.materials = materials.build()
        s.static = StaticBatch(r.pool, s.venue.groups)
        s.modules = list(modules)
        s._spill = (np.zeros((4, 4), np.float32), np.zeros((4, 4), np.float32))
        print(f'[venue] instances {s.static.count}  draws(MDI cmds) {s.static.n}  audience spots {len(s.venue.seats)}')
    def each(s, name, *a):
        for m in s.modules:
            f = getattr(m, name, None)
            if f: f(*a)
    def update(s, ctx): s.ctx = ctx; s.each('update', ctx)
    def lights(s):
        ls = [m.lights() for m in s.modules if hasattr(m, 'lights')]; ls = [l for l in ls if l is not None and len(l)]
        return np.concatenate(ls) if ls else np.zeros(0, LIGHT)
    def ambient(s):
        "haze glow color: what the whole room looks like lit by scattered stage light"
        L = s.lights()
        a = (L['col'][:, :3] * L['col'][:, 3:4]).sum(0) * 5e-6 if len(L) else np.zeros(3, np.float32)
        for m in s.modules:
            if hasattr(m, 'glow'): a = a + m.glow() * 0.04   # sea of penlights lifts the room a little
        return a
    def spill(s):
        for m in s.modules:
            if hasattr(m, 'spill'): return m.spill()
        return s._spill
    def prepass(s, r): s.each('prepass', r)
    def opaque(s, r): r.draw_static(s.static); s.each('opaque', r)
    def volume(s, r): s.each('volume', r)
    def additive(s, r): s.each('additive', r)
    def sim_only(s, r, ctx): s.each('simulate', r, ctx)
