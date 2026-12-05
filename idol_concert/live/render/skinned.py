"""skinned glTF models on the GPU.
SkinnedModel: glTF primitives -> skinned mesh pool (joints remapped into one palette per model instance), materials (+ textures).
draw_skinned(): per frame, palettes for all instances -> ring SSBO (binding 11), one MDI on the skinned pool."""
import numpy as np
from live.core.gpu import draw_indirect
from live.core.mathx import gpu_mat, f32
from live.render.structs import INST, B_INST
from live.world import materials
B_PAL = 11

class SkinnedModel:
    def __init__(s, r, g, key, height=None):
        s.g, s.key = g, key; s.meshes = []; s.joint_nodes, s.ibm, off = [], [], {}
        for k, sk in enumerate(g.skins): off[k] = sum(len(x) for x in s.joint_nodes); s.joint_nodes.append(sk['joints']); s.ibm.append(sk['ibm'])
        s.joint_nodes = np.concatenate(s.joint_nodes) if s.joint_nodes else np.zeros(0, np.int64); s.ibm = np.concatenate(s.ibm) if len(s.ibm) else np.zeros((0, 4, 4), f32)
        texcache = {}
        for pi, p in enumerate(g.parts):
            if 'skin' not in p: continue
            m = g.materials[min(p['mat'], len(g.materials) - 1)]; layer = None
            if m['base_tex'] is not None and r.textures is not None:
                if m['base_tex'] not in texcache:
                    try: texcache[m['base_tex']] = r.textures.add(g.image(m['base_tex']))
                    except Exception as e: texcache[m['base_tex']] = None; print('[skin] texture skipped:', e)
                layer = texcache[m['base_tex']]
            base = m['base'][:3] if layer is not None or m['base_tex'] is None else m['base'][:3] * (g.texture_mean(m['base_tex']) if g.texture_mean(m['base_tex']) is not None else 1)
            cut = m['cutoff'] if m['alpha'] in ('MASK', 'BLEND') else 0.0
            mid = materials.register(f'{key}:{pi}:{m["name"]}', base, m['metal'], m['rough'], m['emis'], 1.0 if m['emis'].any() else 0.0, tex=layer, cutoff=cut)
            name = f'{key}#skin{pi}'; r.skin_pool.add(name, (p['bind_pos'], p['bind_nrm'], p['uv'], p['idx']), p['joints'] + off[p['skin']], p['weights'])
            s.meshes.append((name, mid))
        lo, hi = g.bounds(); s.lo, s.hi = lo, hi
        s.scale = height / max(hi[1] - lo[1], 1e-6) if height else 1.0
        print(f'[skin] {key}: {len(s.meshes)} skinned primitives, {len(s.joint_nodes)} joints, textures {sum(v is not None for v in texcache.values())}, scale {s.scale:.3f}')
    def palettes(s, W, place):
        "W: (B,N,4,4) model-space node world matrices, place: (B,4,4) -> (B,J,4,4) skinning palette"
        return place[:, None] @ W[:, s.joint_nodes] @ s.ibm

def draw_skinned(r, items):
    "items: [(model, palettes (J,4,4), tint or None)] -> one MDI"
    if not items or r.skin_pool.vao is None: return
    pals, rows, base = [], [], 0
    for model, P, tint in items:
        pals.append(P); rows += [(name, mid, base, tint) for name, mid in model.meshes]; base += len(P)
    pal = gpu_mat(np.concatenate(pals)); o, n = r.ring.push(pal); r.ring.buf.ssbo(B_PAL, o, n)
    inst = np.zeros(len(rows), INST); inst['M'] = np.eye(4, dtype=f32); inst['tint'] = 1
    for i, (name, mid, b, tint) in enumerate(rows):
        inst['info'][i, 0], inst['info'][i, 1] = mid, b
        if tint is not None: inst['tint'][i] = tint
    cmd = r.skin_pool.cmds([(name, 1) for name, _, _, _ in rows])
    io, inn = r.ring.push(inst); co, _ = r.ring.push(cmd); r.ring.buf.ssbo(B_INST, io, inn)
    from OpenGL.GL import glDisable, glEnable, GL_CULL_FACE, glIsEnabled
    cull = glIsEnabled(GL_CULL_FACE); glDisable(GL_CULL_FACE)   # assets are often single-sheet (hair, skirts)
    (r.prog['shadow_skin'] if r.depth_only is not None else r.prog['skin']).use(); draw_indirect(r.skin_pool, r.ring.buf, len(cmd), co)
    if cull: glEnable(GL_CULL_FACE)
