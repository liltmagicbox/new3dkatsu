# cloth — 파라미터로 만드는 3D 옷 메시

옷을 정점 데이터가 아니라 **파라미터 몇 개**로 저장하고, 필요할 때 CPU 로 메시를 굽는다.
셔츠 한 벌 = JSON 316 바이트 → 정점 560개 (detail 로 조절). 외부 라이브러리 없음 (파이썬 표준만).

```
cd cloth
python3 demo.py        # samples/*.json 과 ../screenshots/cloth_*.png 생성
python3 test_cloth.py  # 테스트
```

![catalog](../screenshots/cloth_catalog.png)

## 생각의 뼈대

1. **옷 = 뼈를 따라 링을 쌓은 통(Tube) 의 묶음.** `code/sphere.py` 의 floor/wall 방식 그대로. 셔츠 = 몸통 통 + 소매 통 2개. 바지 = 엉덩이 통 + 다리 통 2개. 치마 = 허리 통 + 아래로 퍼지는 통.
2. **통의 굵기 = 몸 반지름 + 여유(ease).** 그래서 옷이 뼈와 몸을 따라간다. 팔을 벌리든, 키가 작든, 같은 JSON 이 그대로 입혀진다.
3. **곡선은 키포인트.** `[(0, 0.10), (0.4, 0.03), (1, 0.03)]` 처럼 점 몇 개 찍으면 사이를 3차 베지어로 잇는다 (넘치지 않는 monotone cubic). 초보는 베지어 제어점을 몰라도 된다.
4. **복잡도는 `build(body, detail=…)` 하나.** 0.5 성김, 1 보통, 2 촘촘.
5. **결과 확인은 선 그림 + 스스로 점검.** `draw()` 가 앞/옆/비스듬히 PNG 를 만들고, `check()` 가 몸을 파고드는 곳, 없는 뼈 같은 것을 알려준다.

## 기본 API (제안)

| API | 역할 | 예 |
|---|---|---|
| `Body(height=1.7, arm_angle=30, leg_spread=4, thick=1.0)` | 뼈대 + 몸 두께 | `body.point('spine', 0.5)` `body.radius('arm.L', 0.3)` `body.direction(...)` |
| `Tube(bone, start, end, ease=0.02, …)` | 뼈 따라 링을 쌓은 통. **옷의 기본 단위** | `Tube('spine', 0.05, 1.0, ease=0.03)` |
| `Garment(name).add(…)` | 통 묶음. `build` `save` `load` `check` `+` | `g.build(body, detail=1)` `g.save('a.json')` |
| `smooth(keypoints)` `bezier(p0,p1,p2,p3,u)` | 곡선 | `smooth([(0,0.1),(1,0.3)])(0.5)` |
| `draw(mesh, path, body=…, views=…)` `draw_row(…)` | 선으로 그려 PNG | `draw(mesh, 'a.png', body=body)` |
| `shirt()` `pants()` `skirt()` `dress()` | 기본형. 인자로 분화 | `shirt(sleeve=1.0, neck=0.1)` |

### Tube 인자

```
Tube(bone, start=0.0, end=1.0, ease=0.02, width=None, depth=None,
     start_edge=None, end_edge=None, square=0.0,
     segments=16, rings=None, spacing=0.03, color=(r,g,b))
```

| 인자 | 뜻 |
|---|---|
| `bone` | 뼈 이름 `'spine'` / 체인 `'arm.L'` / 리스트 `['thigh.L','shin.L']` |
| `start, end` | 뼈 위 위치 t. 0 = 머리쪽 관절, 1 = 꼬리쪽 관절. 범위 밖(-0.1, 1.2)도 됨 → 뼈를 곧게 연장 |
| `ease` | 몸에서 띄우는 여유 (m). 숫자 or `[(u, 값)]` (u: 0 = start 쪽, 1 = end 쪽). 밑단만 퍼지게 하려면 `[(0, 0.1), (1, 0.03)]` |
| `width, depth` | 몸 무시하고 반지름 직접 지정 (m). 폭(x) / 두께(z). width 만 주면 동그란 단면 |
| `start_edge, end_edge` | 가장자리 곡선 `[(a, 이동 m)]`. a: 둘레 위치 0 앞, 0.25 왼, 0.5 뒤, 0.75 오른. 이동은 뼈의 + 방향(머리→꼬리). 브이넥, 앞뒤 길이 다른 치마 |
| `square` | 단면 각짐. 0 타원, 1 네모 |
| `segments, rings, spacing` | 둘레 점 개수 / 링 개수 (None 이면 spacing m 간격으로 자동) |

### 좌표와 뼈

y 위, z 앞(얼굴 방향), x 캐릭터의 왼쪽. 단위 m. 발바닥 y=0.

| 뼈 | t=0 | 중간 | t=1 |
|---|---|---|---|
| `spine` | 골반(엉덩이) | 0.3 허리, 0.63 가슴, 0.93 어깨선 | 목 밑 |
| `neck` / `head` | 목 밑 / 턱 | | 턱 / 정수리 |
| `upper_arm.L/R` → `forearm.L/R` | 어깨 → 팔꿈치 | | 팔꿈치 → 손목 |
| `thigh.L/R` → `shin.L/R` | 고관절 → 무릎 | | 무릎 → 발목 |
| `down` | 골반 | | 발바닥 (수직 가상 뼈. 치마/원피스용) |
| 체인 `arm.L` `leg.L` (R 도) | 어깨 / 고관절 | 0~1 이 팔 전체 / 다리 전체 | 손목 / 발목 |

## 코드로 엮어서 모양 완성하기

```python
from body import Body
from tube import Tube
from garment import Garment, load
from draw import draw

body = Body()

jacket = Garment('jacket').add(
	# 몸통: 엉덩이 아래(-0.1)부터 목까지. 밑단 10cm 여유 → 허리부터 3cm. 앞 목 6cm 파임. 단면 살짝 각지게
	Tube('spine', -0.1, 1.0, ease=[(0, 0.10), (0.4, 0.03), (1, 0.03)],
	     end_edge=[(0, -0.06), (0.15, 0), (0.85, 0)], square=0.3),
	Tube('arm.L', -0.05, 0.9, ease=[(0, 0.02), (1, 0.06)]),   # 끝이 벌어지는 소매
	Tube('arm.R', -0.05, 0.9, ease=[(0, 0.02), (1, 0.06)]),
	Tube('neck', 0.0, 0.6, ease=0.015),                       # 옷깃
)
print(jacket.check(body))              # [] 면 OK
mesh = jacket.build(body, detail=1.0)  # {'position', 'index', 'line', 'color'}
draw(mesh, 'jacket.png', body=body)    # 앞 / 옆 / 비스듬히
jacket.save('jacket.json')             # 749 바이트
jacket = load('jacket.json')

outfit = jacket + pants()              # 옷 겹치기
```

![custom](../screenshots/cloth_custom.png)

기본형에서 분화:

```python
shirt()                                    # 반팔 티셔츠
shirt(sleeve=1.0, collar=0.5, square=0.3)  # 긴팔 + 옷깃
shirt(sleeve=0, neck=0.1)                  # 민소매 브이넥
shirt(sleeve=0.6, flare=0.08, hem=-0.15)   # 밑단 퍼지는 블라우스
pants(length=0.45)                         # 반바지
pants(flare=0.08)                          # 나팔바지
skirt(length=0.35, flare=0.05)             # 미니
skirt(length=0.85, flare=0.3, back=0.12)   # 긴 플레어, 뒤가 12cm 더 긴
dress()                                    # 원피스 = shirt(hem=0) + 아래로 퍼지는 통
```

같은 옷(JSON), 다른 몸. 팔을 75도 벌린 포즈, 키 1.4 통통한 체형:

![pose](../screenshots/cloth_pose.png)

복잡도 detail 0.5 / 1 / 2 (정점 152 / 560 / 2080):

![detail](../screenshots/cloth_detail.png)

## 메시 형식

`build()` 결과는 `code/mesh.py` 의 mesh_data 와 같은 꼴의 dict.

```
position  [x,y,z, x,y,z, ...]   링 순서대로. 링 i 의 j 번째 점 = i*segments + j
index     [a,b,c, ...]          삼각형. 바깥을 향하게 감김 (반시계)
line      [a,b, a,b, ...]       선 (링 둘레 + 세로). GL_LINES 용
color     [r,g,b, ...]          0~1, 점마다
```

엔진에 넣을 때는 `position` → `position3f`, `color` → `color3f`, `index` 는 그대로.

## 파일

| 파일 | 내용 |
|---|---|
| `curve.py` | `smooth` `bezier` `as_curve`. 키포인트 → 함수 |
| `body.py` | `Body`. 관절, 뼈, 체인, 몸 반지름 |
| `tube.py` | `Tube`. 링 쌓기, 단면, 가장자리, 삼각형/선 인덱스 |
| `garment.py` | `Garment` `load` `merge` `mesh_info`. 묶음, JSON, 점검 |
| `presets.py` | `shirt` `pants` `skirt` `dress` |
| `draw.py` | `draw` `draw_row` `Canvas` `write_png`. 순수 파이썬 선 그리기 + PNG |
| `demo.py` | 샘플 생성 |
| `test_cloth.py` | 테스트 |
| `samples/*.json` | demo 가 만든 옷 데이터 |

## 아직 안 한 것 (다음 단계)

- **어깨 판(요크)**: 지금 목선은 격자 위에서 앞 열을 끌어내려 만든다. 브이넥은 되지만, 넓은 스쿱넥은 어깨 폭으로 벌어진다. 어깨선 링 → 목 링을 잇는 별도 조각이 필요.
- **프릴/주름**: `ease` 를 둘레 방향 sin 으로 흔들면 된다 (`wave=(개수, 폭)` 인자 하나. 밑단으로 갈수록 폭 키우기). 링 구조라 붙이기 쉬움.
- **끝 막기(cap)**, 소매-몸통 이어붙이기(솔기), UV, 법선.
- **굽은 관절**: 체인은 지금도 관절 근처에서 방향을 섞지만, 팔꿈치를 많이 굽힌 포즈는 안쪽이 겹친다.
- 몸 두께(`body.py` 의 `RADII`)는 대략치. 실제 치수로 다듬기.
