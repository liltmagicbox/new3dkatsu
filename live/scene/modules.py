"module registry: what lives in the world. order = update/draw order."
def create(r, show):
    mods = []
    from live.scene.fixtures import Fixtures; mods.append(Fixtures(show))
    from live.scene.stagefx import StageFx; mods.append(StageFx(show))
    return mods
