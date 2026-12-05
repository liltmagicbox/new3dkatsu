"""glTF props placed from data/props.json. each (file, material) -> one pool mesh; all props together = one static MDI.
load_model() is shared with performers.py (member "model" override)."""
import json, os, numpy as np
from live.assets.gltf import Gltf
from live.world import materials
from live.render.batch import StaticBatch
from live.core.mathx import trs, ry, f32

from live.core import paths
DATA = paths.DATA

def load_model(r, path, key=None):
    "glTF -> pool meshes + registered materials -> ([(mesh_name, material_id)], bounds lo, hi)"
    g = Gltf(path); key = key or os.path.basename(path); out = []
    for mi, mesh in g.merged().items():
        m = g.materials[min(mi, len(g.materials) - 1)]; base = m['base'][:3].copy()
        if m['base_tex'] is not None:
            tm = g.texture_mean(m['base_tex']); base = base * tm if tm is not None else base   # material-only shading: use the texture's mean
        mid = materials.register(f'{key}:{m["name"]}:{mi}', base, m['metal'], m['rough'], m['emis'], 1.0 if m['emis'].any() else 0.0)
        name = f'{key}#{mi}'; r.pool.add(name, mesh); out.append((name, mid))
    lo, hi = g.bounds(); print(f'[gltf] {key}: {len(g.parts)} parts, {sum(len(p["idx"]) // 3 for p in g.parts)} tris, skins {len(g.skins)}, anims {g.animations}')
    return out, lo, hi

def fit(lo, hi, height=None, scale=1.0):
    "matrix that puts the model's feet on y=0, centered in xz, optionally scaled to a height"
    s = height / max(hi[1] - lo[1], 1e-6) if height else scale; c = (lo + hi) / 2
    M = np.eye(4, dtype=f32); M[:3, :3] *= s; M[:3, 3] = -np.array([c[0], lo[1], c[2]]) * s; return M

class Props:
    def __init__(s, show, path=os.path.join(DATA, 'props.json')): s.path, s.batch, s.animated = path, None, []
    def init(s, world, r):
        if not os.path.exists(s.path): return
        groups = []
        for it in json.load(open(s.path, encoding='utf8')).get('props', []):
            if not it.get('enabled', True): continue
            f = os.path.join(DATA, it['file'])
            if not os.path.exists(f): print('[props] missing', it['file'], '-> python -m live.tools.fetch_samples'); continue
            if it.get('anim') is not None:   # skinned + glTF animation playback (GPU skinning)
                from live.assets.gltf import Gltf
                from live.render.skinned import SkinnedModel
                g = Gltf(f); sm = SkinnedModel(r, g, os.path.basename(f) + f'@{len(s.animated)}', it.get('height'))
                ai = g.animations.index(it['anim']) if isinstance(it['anim'], str) and it['anim'] in g.animations else int(it.get('anim') or 0)
                place = trs([it.get('pos', [0, 0, 0])], ry([np.radians(it.get('yaw', 0))]))[0] @ fit(sm.lo, sm.hi, it.get('height'), it.get('scale', 1.0))
                s.animated.append((g, sm, ai, place, it.get('speed', 1.0))); continue
            parts, lo, hi = load_model(r, f)
            M = trs([it.get('pos', [0, 0, 0])], ry([np.radians(it.get('yaw', 0))]))[0] @ fit(lo, hi, it.get('height'), it.get('scale', 1.0))
            groups += [(name, M[None], mid, None) for name, mid in parts]
        s.batch = StaticBatch(r.pool, groups) if groups else None
    def update(s, ctx):
        s.items = []   # sample animations once per frame
        for g, sm, ai, place, speed in s.animated:
            T, R, S = g.sample(ai, ctx.t * speed); W = g.pose(T[None], R[None], S[None]); s.items.append((sm, sm.palettes(W, place[None])[0], None))
    def opaque(s, r):
        if s.batch: r.draw_static(s.batch)
        if getattr(s, 'items', None): r.draw_skinned(s.items)
