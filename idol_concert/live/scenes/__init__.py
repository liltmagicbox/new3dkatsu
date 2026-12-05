"""scenes = venue + show + which modules + seats + options.  data/scenes/<name>.json
  uv run live --scene laser        (default: concert)
module order = update / draw order. options[<module>] are passed to its constructor as keyword args."""
import importlib, json, os
from live.core import paths

MODULES = {   # name -> (module path, class)
    'fixtures':   ('live.stage.fixtures', 'Fixtures'),     # moving heads + volumetric beams
    'props':      ('live.assets.props', 'Props'),          # glTF props from data/props.json
    'stagefx':    ('live.stage.stagefx', 'StageFx'),       # LED edge strips, ribbon boards
    'performers': ('live.people.performers', 'Performers'),
    'audience':   ('live.people.audience', 'Audience'),    # GPU crowd + penlights
    'lasers':     ('live.stage.lasers', 'Lasers'),
    'strobes':    ('live.stage.strobes', 'Strobes'),
    'particles':  ('live.stage.particles', 'Particles'),   # confetti, silver tape, sparks, flames, CO2
    'blinders':   ('live.stage.blinders', 'Blinders'),
    'shadows':    ('live.render.shadows', 'Shadows'),      # before screen: IMAG uses the shadows too
    'screen':     ('live.stage.screen', 'Screen'),         # LED walls (IMAG + VJ)
}
DEFAULT = ['fixtures', 'props', 'stagefx', 'performers', 'audience', 'lasers', 'strobes', 'particles', 'blinders', 'shadows', 'screen']

def names(): return sorted(f[:-5] for f in os.listdir(paths.SCENES) if f.endswith('.json'))

def load(name='concert'):
    p = os.path.join(paths.SCENES, f'{name}.json')
    if not os.path.exists(p): raise SystemExit(f'no scene "{name}". available: {", ".join(names())}')
    cfg = json.load(open(p, encoding='utf8')); cfg.setdefault('venue', 'arena'); cfg.setdefault('show', 'demo'); cfg.setdefault('modules', DEFAULT); cfg['name'] = name
    return cfg

def create(r, show, cfg):
    mods = []
    for n in cfg['modules']:
        path, cls = MODULES[n]; mods.append(getattr(importlib.import_module(path), cls)(show, **cfg.get('options', {}).get(n, {})))
    return mods
