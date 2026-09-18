# new3dkatsu
 advanced 3d engine.

dist -> newnew (14)_run_able.zip

you can run the program by
***_runable.zip -> engine.exe

## specially look:
/etc: old works.

engine.py
-main file.

world_blueprint.py
-changed, but explains the structure.

sphere.py
-calculations!

vecops.py
matrix.py
-core vector calculations.


## cloth/ : parametric clothing mesh

옷을 파라미터(JSON 수백 바이트)로 저장하고 CPU 로 메시를 굽는다. 뼈를 따라 링을 쌓은 통(Tube)이 기본 단위.
외부 라이브러리 없이 선 그림 PNG 까지 만든다.  자세한 건 [cloth/README.md](cloth/README.md).

```
cd cloth
python3 demo.py    # -> screenshots/cloth_*.png
```

![cloth](screenshots/cloth_catalog.png)
