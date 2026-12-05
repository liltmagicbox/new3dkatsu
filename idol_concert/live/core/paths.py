"""every on-disk location in one place. live/ is self-contained: code, shaders, data."""
import os
LIVE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHADERS = os.path.join(LIVE, 'shaders')
DATA = os.path.join(LIVE, 'data')
VENUES, SHOWS, SCENES = (os.path.join(DATA, d) for d in ('venues', 'shows', 'scenes'))
MUSIC = os.path.join(DATA, 'music')               # your own songs (wav) referenced by a show's song.file
ASSETS = os.path.join(DATA, 'assets')             # downloaded / provided models (gitignored)
GENERATED = os.path.join(DATA, 'generated')       # synthesized songs + generated idol models (gitignored, rebuilt on demand)
SONGS, MODELS = os.path.join(GENERATED, 'songs'), os.path.join(GENERATED, 'models')

def data(*p): return os.path.join(DATA, *p)
def ensure_dir(p): os.makedirs(p, exist_ok=True); return p
