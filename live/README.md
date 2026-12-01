# live — 아이돌 라이브 무대 시뮬레이터

관객석에서 바라보는 **고정 시점의 라이브 체험**을 재현하는 3D 엔진. Python + numpy + PyOpenGL(4.5 core) + GLFW + OpenAL.
설계와 단계별 종료 기준은 [`docs/DESIGN.md`](../docs/DESIGN.md), 개념 설명은 [`docs/learn/`](../docs/learn/).

![chorus](../docs/shots/m6_imag.png)

## 실행

```bash
uv run live                      # 창 + 소리. 첫 실행 때 데모곡/관객 소리를 numpy로 합성 (약 10초)
uv run live --cam 5 --start 40   # 5번 좌석, 40초부터
uv run python -m live --shot 47 120 --cam 7 --out out/a.png      # 헤드리스 스틸 (같은 t = 같은 그림)
uv run python -m live.tools.record --start 37.5 --end 67.5 --cam 1 --out out/clip.mp4   # mp4 (ffmpeg 필요)
uv run python -m live.tools.fetch_samples                      # 무료 glTF 샘플 -> live/data/assets
```

요구: OpenGL 4.5 드라이버(데스크톱 GPU면 대부분 OK). 소리 장치가 없으면 오디오만 꺼지고 계속 동작.

## 조작

| 키 | 동작 |
|---|---|
| 1–9 | 좌석 프리셋 (`data/venue_arena.json`의 `cameras`) |
| 우클릭 드래그 | 좌석에서 고개 돌리기 (이동 안 함) |
| 휠 | 오페라글라스 줌 (FOV) |
| 0 | 자유 카메라 (우클릭 + WASDQE, Shift 빠르게) |
| Space / ← → | 일시정지 / 5초 이동 |
| [ ] | 노출 |
| R | 무대 바닥 반사(SSR) 토글 |
| H | 헤이즈 토글 |
| B | 머리 흔들림(손떨림) 토글 |
| F5 | 셰이더 다시 읽기 (저장하면 1초 안에 자동으로도 됨) |
| P | 스크린샷 → `out/` |

창 제목에 `fps`와 `cpu ms`(파이썬 쪽 프레임 비용)가 표시된다.

## 구조

```
app.py              루프: 입력 -> 시계 -> world.update(ctx) -> renderer.render
gpu.py              GL 4.5 DSA 래퍼: Buffer(불변 저장소), Ring(영속 매핑 + fence), Program(#include, 핫리로드), Tex, Fbo, MeshPool(MDI)
mathx.py geom.py    numpy 행렬(배치), 절차적 단위 메시
render/pipeline.py  Target, scene_pass(불투명 -> 볼륨 -> 가산), SSR, 블룸, ACES, render_view(다른 카메라)
render/batch.py     인스턴스 묶음 -> glMultiDrawElementsIndirect 1회
scene/venue.py      json -> 아레나/무대/트러스/스탠드 (3만 인스턴스 = 드로우 1번) + 관객 위치 + 카메라
scene/fixtures.py   무빙헤드 69대: 프리셋(벡터 함수) -> 라이트 SSBO + 볼류메트릭 빔
scene/performers.py 13본 스켈레톤, 무브 라이브러리, 포메이션(동선), glTF 교체
scene/audience.py   1.8만 관객: GPU compute 스프링 + 펜라이트 리본
scene/screen.py     IMAG 카메라 + VJ 셰이더 + LED 픽셀 + 스크린 반사광
scene/effects.py    레이저, 은테이프/컨페티/스파크 파티클, 블라인더
scene/props.py      glTF 소품 배치 (data/props.json)
show/show.py        큐시트 -> at(t) (섹션, 에너지, 큐)
show/synth.py       데모곡 합성 (구조는 큐시트에서 읽음)
audio/scene.py      OpenAL: PA 좌우 음원, 관객 이벤트, EFX 리버브
audio/crowd_synth.py  함성/박수/콜 합성
gltf.py             glTF 2.0 리더(스켈레톤, 애니메이션, 휴머노이드, 컨스트레인트), GLB 라이터(스킨 포함)
idolgen.py          자작 아이돌 생성기 -> 스킨드 GLB
render/skinned.py   GPU 스키닝 (팔레트 SSBO + MDI), render/textures.py 텍스처 배열
scene/retarget.py   댄스 -> 휴머노이드 리타깃 + VRM 노드 컨스트레인트
shaders/            *.glsl (common.glsl의 구조체 == render/structs.py의 dtype)
data/               venue_arena.json, show_demo.json, props.json
```

## 새 공연 만들기

`data/show_<이름>.json`을 복사해 고치고 `uv run live --show <이름>`.
큐는 **변화분만** 적는다 (앞 큐를 이어받음). 주요 키:

| 키 | 값 |
|---|---|
| `light` | `searching` `fan` `fan_up` `sweep` `ballyhoo` `crossfan` `focus_center` |
| `palette` / `wash` / `strip` | `"#hex"` 목록 또는 `"members"` |
| `speed` `dim` `wash_dim` `follow` `haze` | 0~1 근처 숫자 |
| `penlight` | `"oshi"`(각자 최애색) `"#hex"` `"rainbow"` |
| `penstyle` | `sway` `beat` `beat2` `hold` |
| `laser` / `laser_color` | `null` `fan` `tunnel` / `"#hex"` |
| `screen` | `imag` `vj:stars` `vj:title` `vj:prism` |
| `confetti` | 발사할 마디 번호 |
| `sparks` `strobe_on_bar` `blinder` | true/false |
| `dance` | `pose` `sway` `step` `clap` `wave` `point` `heart` `jump` `spin` `chorus` (생략 시 섹션 기본값) |

멤버의 `"model"`: `"gen"` = 자작 스킨 아이돌(`idolgen.py`, 처음 실행 때 GLB 생성), `"assets/xxx.vrm|glb"` = 외부 모델.
휴머노이드 리그면 댄스가 리타깃되어 춤춘다. 외부 VRM 테스트: `python -m live.tools.fetch_samples` 후 `uv run live --show vrm`.

## 코드 스타일

짧은 이름, 한 줄 처리, 주석은 "왜"만. `pyproject.toml`에 ruff 설정이 있어 `ruff format`으로 언제든 일괄 변경 가능 (예: `indent-style = "tab"`).
