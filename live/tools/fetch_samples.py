"""download free Khronos glTF sample models into live/data/assets (gitignored) to test the asset pipeline.
licenses: Fox CC-BY 4.0 (PixelMannen / tomkranis), CesiumMan CC-BY 4.0 (Cesium), DamagedHelmet CC-BY 4.0 (theblueturtle_).
then set "enabled": true in data/props.json, or give a member a "model" in data/show_demo.json."""
import os, urllib.request
BASE = 'https://raw.githubusercontent.com/KhronosGroup/glTF-Sample-Assets/main/Models/'
FILES = ['Fox/glTF-Binary/Fox.glb', 'CesiumMan/glTF-Binary/CesiumMan.glb', 'DamagedHelmet/glTF-Binary/DamagedHelmet.glb']
def main():
    d = os.path.join(os.path.dirname(__file__), '..', 'data', 'assets'); os.makedirs(d, exist_ok=True)
    for f in FILES:
        out = os.path.join(d, os.path.basename(f))
        if os.path.exists(out): print('have', out); continue
        print('get', f); urllib.request.urlretrieve(BASE + f, out)
if __name__ == '__main__': main()
