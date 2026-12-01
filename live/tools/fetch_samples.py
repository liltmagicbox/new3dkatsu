"""download free sample models into live/data/assets (gitignored) to test the asset pipeline.
licenses / credits:
  Fox CC-BY 4.0 (PixelMannen / tomkranis), CesiumMan CC-BY 4.0 (Cesium), DamagedHelmet CC-BY 4.0 (theblueturtle_)  - Khronos glTF-Sample-Assets
  Seed-san (c) VirtualCast, Inc. - VRM Public License 1.0           - vrm-c/vrm-specification samples
  VRM1_Constraint_Twist_Sample (c) 2022 pixiv Inc. - VRM Public License 1.0
then set "enabled": true in data/props.json, or give a member "model": "assets/<file>" in data/show_demo.json (see data/show_vrm.json)."""
import os, urllib.request
BASE = 'https://raw.githubusercontent.com/KhronosGroup/glTF-Sample-Assets/main/Models/'
FILES = ['Fox/glTF-Binary/Fox.glb', 'CesiumMan/glTF-Binary/CesiumMan.glb', 'DamagedHelmet/glTF-Binary/DamagedHelmet.glb']
VRM = 'https://raw.githubusercontent.com/vrm-c/vrm-specification/master/samples/'
EXTRA = [VRM + 'Seed-san/vrm/Seed-san.vrm', 'https://raw.githubusercontent.com/pixiv/three-vrm/dev/packages/three-vrm/examples/models/VRM1_Constraint_Twist_Sample.vrm']
def main():
    d = os.path.join(os.path.dirname(__file__), '..', 'data', 'assets'); os.makedirs(d, exist_ok=True)
    for url in [BASE + f for f in FILES] + EXTRA:
        out = os.path.join(d, os.path.basename(url))
        if os.path.exists(out): print('have', out); continue
        print('get', url); urllib.request.urlretrieve(url, out)
if __name__ == '__main__': main()
