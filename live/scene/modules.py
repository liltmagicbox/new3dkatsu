"module registry: what lives in the world. order = update/draw order."
def create(r, show):
    mods = []
    from live.scene.fixtures import Fixtures; mods.append(Fixtures(show))
    from live.scene.props import Props; mods.append(Props(show))
    from live.scene.stagefx import StageFx; mods.append(StageFx(show))
    from live.scene.performers import Performers; mods.append(Performers(show))
    from live.scene.audience import Audience; mods.append(Audience(show))
    from live.scene.effects import Lasers, Particles, Blinders; mods += [Lasers(show), Particles(show), Blinders(show)]
    from live.scene.shadows import Shadows; mods.append(Shadows(show))   # before screen: IMAG uses the shadows too
    from live.scene.screen import Screen; mods.append(Screen(show))
    return mods
