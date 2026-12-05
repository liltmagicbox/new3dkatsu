# idol_concert — 아이돌 라이브 무대 시뮬레이터

관객석에서 바라보는 **고정 시점의 라이브 체험**을 재현하는 3D 엔진. Python + numpy + PyOpenGL(4.5 core) + GLFW + OpenAL.
설계와 단계별 종료 기준은 [`docs/DESIGN.md`](docs/DESIGN.md), 개념 설명은 [`docs/learn/`](docs/learn/).

![laser](docs/shots/laser_arena.png)

## 실행

```bash
uv run live                          # 기본 씬 concert (창 + 소리). 첫 실행 때 곡/관객 소리/아이돌 모델을 생성 (약 20초)
uv run live --scene laser            # 레이저 쇼 (오버처)
uv run live --scene laser --cam 2 --start 26    # 2번 좌석, 26초(첫 드롭 직전)부터
uv run python -m live --scene laser --shot 29 84 --out out/a.png      # 헤드리스 스틸 (같은 t = 같은 그림)
uv run python -m live.tools.record --scene laser --cam 2 --start 25.7 --end 45.7 --out out/clip.mp4   # mp4 (ffmpeg 필요)
uv run python -m live.tools.fetch_samples                           # 무료 glTF/VRM 샘플 -> live/data/assets
```

요구: OpenGL 4.5 드라이버(데스크톱 GPU면 대부분 OK), [uv](https://docs.astral.sh/uv/). 소리 장치가 없으면 오디오만 꺼지고 계속 동작.

## 씬

`live/data/scenes/<이름>.json` = 공연장 + 쇼(큐시트) + 모듈 목록 + 좌석 + 옵션.

| 씬 | 내용 |
|---|---|
| `concert` | 본 공연 86마디: 아이돌 5명, 무빙라이트, 펜라이트, IMAG, 은테이프 |
| `laser` | 오버처 66마디(140 BPM): 레이저 30대 7그룹(트러스·타워·링·무대 끝·발코니), 스트로브, 화염, CO2, 컨페티 → 마지막에 아이돌 등장. 좌석 1–3이 레이저용 |
| `vrm` | concert와 같은 곡, 멤버 2명을 다운로드한 VRM으로 교체 (`fetch_samples` 먼저) |

새 씬: json 하나 복사해서 `show`, `modules`, `cameras`, `options`를 고치면 끝 (코드 수정 없음).

## 조작

| 키 | 동작 |
|---|---|
| 1–9 | 좌석 (씬의 `cameras` → 공연장 `cameras` 순) |
| 우클릭 드래그 / 휠 | 좌석에서 고개 돌리기 / 오페라글라스 줌 |
| 0 | 자유 카메라 (우클릭 + WASDQE, Shift 빠르게) |
| Space / ← → | 일시정지 / 5초 이동 |
| [ ] | 노출 |
| R / H / B | 무대 바닥 반사(SSR) / 헤이즈 / 머리 흔들림 토글 |
| F5 | 셰이더 다시 읽기 (저장하면 1초 안에 자동) |
| P | 스크린샷 → `out/` |

창 제목에 `fps`와 `cpu ms`(파이썬 쪽 프레임 비용)가 표시된다.

## 구조

```
idol_concert/
  pyproject.toml uv.lock README.md
  docs/                 DESIGN.md, learn/ (개념 노트), shots/, video/
  live/
    app.py              루프: 입력 -> 시계 -> world.update(ctx) -> renderer.render
    scenes/             씬 레지스트리: 이름 -> 모듈 클래스, data/scenes/*.json 로드
    core/               기반 (게임 내용 없음)
      gpu.py              GL 4.5 DSA: Buffer, Ring(영속 매핑 + fence), Program(#include, 핫리로드), Tex, Fbo, MeshPool(MDI)
      mathx.py geom.py    numpy 행렬(배치), 절차적 단위 메시
      window.py camera.py imgio.py paths.py   창/입력, 좌석 카메라, PNG, 모든 경로
    render/             그리는 방법
      pipeline.py         Target, scene_pass(불투명 -> 볼륨 -> 가산), SSR, 블룸, ACES, render_view(다른 카메라)
      batch.py skinned.py textures.py shadows.py structs.py
    world/              공연장: venue.py(json -> 3만 인스턴스, 드로우 1번) materials.py world.py(모듈 묶음)
    stage/              무대 장비와 특효
      fixtures.py         무빙헤드 69대 + 볼류메트릭 빔
      lasers.py           레이저 리그 + 패턴 10종 + 벽 히트 점
      strobes.py blinders.py stagefx.py(LED 띠)
      particles.py        은테이프/컨페티/스파크/화염/CO2 (GPU)
      screen.py           LED 월: IMAG 카메라 + VJ + 스크린 반사광
    people/             사람
      performers.py       동선, 댄스, 스킨 모델 / audience.py 관객 + 펜라이트 (GPU)
      retarget.py springs.py   댄스 리타깃 + VRM 컨스트레인트 / 머리카락·스커트 물리
    assets/             gltf.py(리더/라이터) idolgen.py(자작 아이돌) props.py(소품)
    show/               show.py(큐시트 -> at(t)) clock.py synth.py(곡 합성)
    audio/              scene.py(OpenAL: PA, 관객, 리버브) crowd_synth.py
    tools/              record.py(mp4) fetch_samples.py
    shaders/            common/ mesh/ stage/ crowd/ fx/ post/   (common/common.glsl 구조체 == render/structs.py dtype)
    data/               venues/ shows/ scenes/ props.json
                        music/ (내 곡 wav), assets/ (다운로드 모델), generated/ (합성 곡·생성 모델) <- git 제외
```

새 장비/효과를 넣는 법: `stage/`에 클래스 하나(`init/update/lights/opaque/volume/additive` 중 필요한 것만) → `scenes/__init__.py`의 `MODULES`에 이름 등록 → 씬 json `modules`에 추가.

## 큐시트 (data/shows/*.json)

큐는 **변화분만** 적는다 (앞 큐를 이어받음). 주요 키:

| 키 | 값 |
|---|---|
| `light` | `searching` `fan` `fan_up` `sweep` `ballyhoo` `crossfan` `flower` `focus_center` |
| `palette` / `wash` / `strip` | `"#hex"` 목록 또는 `"members"` |
| `speed` `dim` `wash_dim` `follow` `haze` | 0~1 근처 숫자 |
| `laser` | `"fan"` (모든 그룹) 또는 `[["liquid_sky", "front_truss"], ["crossfire", "balcony"], ...]` |
| | 패턴: `fan sheet liquid_sky tunnel cone scan wave starburst crossfire rain` |
| | 그룹: `front_truss stage_floor back_truss towers ring stage_edge balcony` (venues/arena.json `lasers`) |
| `laser_color` | `"#hex"` / 목록 / `"rainbow"` / `"members"` |
| `laser_speed` `laser_pulse` `laser_chase` | 속도 / 박자 플래시 / 순차 점멸 |
| `strobe` / `strobe_mode` | Hz (0=끔) / `sync` `random` |
| `flames` / `co2` | `true` `"half"` `"bar"` / `true` `"beat"` |
| `confetti` / `sparks` | 발사 마디 / true |
| `penlight` / `penstyle` | `"oshi"` `"#hex"` `"rainbow"` / `sway` `beat` `beat2` `hold` |
| `screen` / `screen_side` | `imag` `vj:stars` `vj:title` `vj:prism` `vj:tunnel` / 옆 스크린 `imag` `vj` |
| `dance` | `pose` `sway` `step` `clap` `wave` `point` `heart` `jump` `spin` `chorus` (생략 시 섹션 기본값) |

곡: `song.file`에 `data/music/` 안의 wav를 주면 그 곡을 쓰고, 없으면 섹션 구조대로 numpy로 합성한다.
멤버 `"model"`: `"gen"` = 자작 스킨 아이돌, `"assets/xxx.vrm|glb"` = 외부 모델 (휴머노이드면 댄스가 리타깃되어 춤춤).

## 코드 스타일

짧은 이름, 한 줄 처리, 주석은 "왜"만. `pyproject.toml`에 ruff 설정이 있어 `ruff format`으로 언제든 일괄 변경 가능 (예: `indent-style = "tab"`).
