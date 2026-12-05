"""material table -> SSBO (binding 2). PBR metallic/roughness + emissive + procedural pattern id.
pattern ids are handled in shaders/mesh.frag: 0 none, 1 stage deck, 2 concrete, 4 seats, 5 led strip
"""
import numpy as np
from live.core.mathx import hexrgb
from live.render.structs import MAT
from live.core.gpu import Buffer

#  name:            base,      metal, rough, emissive,  emis_strength, pattern
TABLE = {
    'default':      ('#808080', 0.0, 0.6, '#000000', 0.0, 0),
    'concrete':     ('#3a3a3c', 0.0, 0.85, '#000000', 0.0, 2),
    'wall':         ('#141418', 0.0, 0.9, '#000000', 0.0, 2),
    'stage_deck':   ('#050506', 0.0, 0.18, '#000000', 0.0, 1),   # glossy black: shows spec highlights of every light
    'stage_side':   ('#0b0b0d', 0.0, 0.6, '#000000', 0.0, 0),
    'riser':        ('#101012', 0.0, 0.35, '#000000', 0.0, 1),
    'truss':        ('#c8c8cc', 1.0, 0.32, '#000000', 0.0, 0),   # aluminium
    'black_metal':  ('#0e0e10', 0.6, 0.45, '#000000', 0.0, 0),
    'speaker':      ('#0a0a0a', 0.0, 0.8, '#000000', 0.0, 0),
    'seat':         ('#2b3448', 0.0, 0.9, '#000000', 0.0, 4),
    'stand_step':   ('#2a2a2d', 0.0, 0.9, '#000000', 0.0, 2),
    'barricade':    ('#8a8a90', 1.0, 0.45, '#000000', 0.0, 0),
    'led_strip':    ('#000000', 0.0, 0.5, '#ffffff', 6.0, 5),    # color from instance tint
    'ribbon_board': ('#000000', 0.0, 0.5, '#ffffff', 2.0, 0),
    'exit_sign':    ('#000000', 0.0, 0.5, '#1aff6a', 3.0, 0),
    'screen':       ('#020203', 0.0, 0.65, '#ffffff', 1.0, 0),    # LED screen placeholder (M6 replaces)
    'fixture_body': ('#151518', 0.3, 0.5, '#000000', 0.0, 0),
    'lens':         ('#000000', 0.0, 0.1, '#ffffff', 1.0, 0),    # emissive = beam color (tint)
    'skin':         ('#f3d2c1', 0.0, 0.55, '#000000', 0.0, 0),
    'hair':         ('#ffffff', 0.0, 0.38, '#000000', 0.0, 0),    # color from tint
    'costume':      ('#ffffff', 0.0, 0.45, '#000000', 0.0, 0),
    'costume_metal':('#ffffff', 0.9, 0.3, '#000000', 0.0, 0),
    'audience':     ('#1a1a1f', 0.0, 0.8, '#000000', 0.0, 0),
}
NAMES = list(TABLE); ID = {k: i for i, k in enumerate(NAMES)}

TEX = {}   # name -> (texture array layer, alpha cutoff)

def register(name, base, metal, rough, emis=(0, 0, 0), es=0.0, pattern=0, tex=None, cutoff=0.0):
    "add a material at runtime (glTF assets). base/emis: hex string or linear rgb. tex: TexArray layer. -> id. call before World.finalize()"
    if name not in ID: ID[name] = len(NAMES); NAMES.append(name)
    TABLE[name] = (base, metal, rough, emis, es, pattern)
    if tex is not None: TEX[name] = (tex, cutoff)
    return ID[name]

def _rgb(c): return hexrgb(c) if isinstance(c, str) else np.asarray(c, np.float32)[:3]

def build():
    m = np.zeros(len(NAMES), MAT)
    for i, k in enumerate(NAMES):
        base, metal, rough, emis, es, pat = TABLE[k]
        m[i]['base'][:3], m[i]['emis'][:3], m[i]['emis'][3], m[i]['pbr'] = _rgb(base), _rgb(emis), es, (metal, rough, pat, 0)
        m[i]['base'][3] = 1
        if k in TEX: m[i]['tex'][:2] = (TEX[k][0] + 1, TEX[k][1])
    return Buffer(m)
