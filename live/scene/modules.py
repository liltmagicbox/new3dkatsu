"module registry: what lives in the world. order = update/draw order."
def create(r, show):
    mods = []
    from live.scene.fixtures import Fixtures; mods.append(Fixtures(show))
    return mods
