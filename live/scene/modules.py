"module registry: what lives in the world. order = update/draw order."
def create(r, show):
    mods = []
    from live.scene.fixtures import Fixtures; mods.append(Fixtures(show))
    from live.scene.stagefx import StageFx; mods.append(StageFx(show))
    from live.scene.performers import Performers; mods.append(Performers(show))
    from live.scene.audience import Audience; mods.append(Audience(show))
    from live.scene.screen import Screen; mods.append(Screen(show))
    return mods
