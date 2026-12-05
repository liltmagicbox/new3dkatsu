"LED edge strips + balcony ribbon boards: colors follow the cue ('strip': '#hex' | 'members'), chase on the beat."
import numpy as np
from live.core.mathx import f32
from live.world.materials import ID

class StageFx:
    def __init__(s, show): s.show = show
    def init(s, world, r): v = world.venue; s.strips, s.kind, s.ribbons = v.strips, v.strip_kind, v.ribbons
    def update(s, ctx):
        cue = ctx.cue; c = cue.get('strip', '#2040ff'); e = ctx.beat[3]; ph = ctx.beat[2]; b = ctx.beat[0]
        pal = s.show.member_rgb if c == 'members' else s.show.palette(cue, 'strip')
        n = len(s.strips); i = np.arange(n)
        col = pal[(i // 4 + int(b)) % len(pal)] if c == 'members' else np.repeat(pal[:1], n, 0)
        k = (0.35 + 0.65 * e) * (1 + 0.8 * e * np.exp(-ph * 5))
        s.tint = np.concatenate([col, np.full((n, 1), k, f32)], 1).astype(f32)
        rb = pal[int(b // 4) % len(pal)] if c == 'members' else pal[0]
        s.rtint = np.tile(np.r_[rb, 0.6 + 0.4 * e], (len(s.ribbons), 1)).astype(f32)
    def opaque(s, r):
        r.draw_dynamic([('box', s.strips[s.kind == 0], ID['led_strip'], s.tint[s.kind == 0]), ('cyl', s.strips[s.kind == 1], ID['led_strip'], s.tint[s.kind == 1]),
                        ('box', s.ribbons, ID['ribbon_board'], s.rtint)])
