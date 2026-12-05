# live — 아이돌 라이브 시뮬레이터 설계

> 목표: **관객석에서 무대를 바라보는 고정 시점**의 품질을 끌어올려, "이런 무대를 보고 싶다"는 라이브 경험을 반복 재현한다.
> 클로즈업/뮤비 연출이 아니라 *객석 체험* 이 1순위.

저작권: 특정 작품(아이카츠 등)의 캐릭터·곡·무대 디자인을 복제하지 않는다. 장르적 요소(펜라이트, 花道, 센터 스테이지, LED 스크린, 무빙라이트, 레이저)만 쓴다. 곡은 numpy로 합성한 데모곡, 모델은 절차적 생성(이후 사용자 제공 glTF/VRM으로 교체 가능한 구조).

---

## 1. 종료 기준 제안

"어디까지"가 모호한 문제는 **마일스톤마다 눈으로 확인 가능한 합격 조건**을 두는 것으로 푼다. 모든 마일스톤은 `tools/shot.py`로 헤드리스 스크린샷을 남겨 `docs/shots/`에 기록한다.

| M | 내용 | 합격 조건 (Exit) |
|---|------|-----------------|
| M0 | 기반: uv 프로젝트, GLFW 창, GL 4.5 DSA 래퍼, numpy 수학, 셰이더 핫리로드, 헤드리스 캡처 | `uv run live` 창이 뜨고, `shot.py`가 PNG를 저장 |
| M1 | 공연장·무대·花道·센터스테이지·트러스, PBR(GGX), HDR + ACES 톤매핑, MDI 정적 드로우 | 객석 시점 스크린샷에서 무대 구조가 재질감 있게 보임 |
| M2 | 무빙라이트(픽스처 테이블), 라이트 SSBO, 헤이즈 볼류메트릭 빔, 블룸 | 32개 이상 빔이 연기 속에 보임, 무대 바닥에 스팟 |
| M3 | 데모곡 합성, OpenAL 재생, 오디오 시계, 큐시트(JSON) → 조명 프리셋 | 곡 섹션마다 조명이 바뀌고, 박자에 맞춰 움직임 |
| M4 | 관객 + 펜라이트 (compute, 스프링-댐퍼, 개인차) | 2만 명 펜라이트 바다가 곡 색에 맞춰 흔들림 |
| M5 | 출연자(절차적 아이돌 피규어), 동선(포메이션), 박자 댄스, 팔로우 스팟 | 5인이 포메이션 이동, 花道 워킹 |
| M6 | LED 대형 스크린: IMAG 카메라 렌더→텍스처, LED 픽셀 셰이더, 스크린 반사광 | 스크린에 실시간 클로즈업이 뜨고 주변을 물들임 |
| M7 | 레이저 팬, 컨페티(compute 파티클) | 후렴에 레이저+컨페티 |
| M8 | 품질 패스: 좌석 카메라 프리셋, 노출, 문서 | "보고 싶은 무대" 스크린샷 세트 |
| M9 | 오디오 공간화: PA 스피커 소스, 관객 함성, EFX 리버브 | 좌석 위치에 따라 소리가 달라짐 |
| M10 | 에셋 파이프라인: glTF(정적+스킨) 로더, 텍스처 | 외부 모델로 출연자 교체 |

**결과 (2026-12-01 세션):** M0–M10 구현 완료 — 아래 상태 표 참고. 스크린샷 `docs/shots/`, 영상 `docs/video/`, 개념 설명 `docs/learn/`.

| M | 상태 | 확인 방법 |
|---|---|---|
| M0 | ✅ | `uv run live`, `python -m live --shot T` |
| M1 | ✅ | 공연장 3만 인스턴스 = MDI 1회 (`[venue]` 로그) |
| M2 | ✅ | `docs/shots/m2_beams.png` |
| M3 | ✅ | `docs/shots/m3_sections.png` (섹션별 조명) |
| M4 | ✅ | `docs/shots/m4_penlight_sea.png` (1.8만 명, 2.4만 펜라이트) |
| M5 | ✅ | `docs/shots/m5_performers.png`, `m5_runway.png` |
| M6 | ✅ | `docs/shots/m6_imag.png`, `m6_screens_stand.png` |
| M7 | ✅ | `docs/shots/m7_confetti_front.png`, `m7_confetti_lasers.png` |
| M8 | ✅ | 좌석 9개, 시선/줌, SSR, 좌석별 노출, 팔로우 스팟 그림자. 남은 것: 자동노출 |
| M9 | ✅ | 좌석별 음량/밸런스 차이 측정 (learn/04) |
| M10 | ✅ | glTF 리더/라이터, props, 멤버 모델 교체 |
| M11 | ✅ | GPU 스키닝, glTF 애니메이션, 댄스 리타깃(VRM/자작), VRM 컨스트레인트, 텍스처 배열, 자작 스킨 아이돌 (`docs/shots/m11_*`) |
| M12 | ✅ | 스프링 본(머리카락·스커트, VRMC_springBone), 포즈 계산 프레임당 1회 (`docs/video/demo_idols_springs.mp4`) |
| M13 | ✅ | 구조 재편(`idol_concert/` 독립 폴더, 도메인별 패키지, 씬 시스템) + 레이저 쇼 씬(레이저 30대·패턴 10종·히트 점, 스트로브, 화염, CO2) (`docs/shots/laser_*`, `docs/video/laser_drop.mp4`) |

---

## 2. 기술 스택

- **uv** — 의존성/실행 (`uv run live`, `uv run python -m live.tools.shot`)
- **Python 3.11+**, **numpy** — 모든 CPU 연산은 배열 단위 (SoA). 파이썬 for 루프는 "엔티티 수"가 아닌 "시스템 수"만큼만 돈다.
- **PyOpenGL + glfw** — OpenGL **4.5 Core** (DSA, compute, SSBO, MDI, persistent mapped buffer). 4.6 기능은 쓰지 않음(맥/구형 대비 아님, llvmpipe 테스트 대비).
- **PyOpenAL** — 재생 + 3D 소스. EFX 리버브는 ctypes로 확장 함수 로드(M9).
- Numba 미사용. 무거운 대량 연산은 **GPU compute**로, 중간 규모는 **numpy 벡터화**로.

## 3. 데이터 구조 — "ECS 비슷한" SoA

```
Table (컬럼 = numpy 배열, 행 = 엔티티)
  fixtures : pos[N,3] pan[N] tilt[N] color[N,3] intensity[N] zoom[N] group[N]
  performers: pos[P,3] yaw[P] color[P,3] move[P] ...
  bones    : world[B,4,4] (performer*bone)
  audience : GPU 전용 (SSBO) — CPU는 초기 좌석 배치만 만든다
```

- **System** = `def sys_xxx(t, beat, table, show)` : 테이블 전체를 한 번에 갱신하는 벡터 함수.
- **GPU 미러**: 매 프레임 바뀌는 데이터는 persistent-mapped 링 버퍼(3프레임)에 `np.ndarray` 뷰로 바로 쓴다 → `glBufferSubData` 호출 없음.
- **GPU 전용 시뮬레이션**: 관객·펜라이트·파티클. 상태(SSBO)를 compute가 갱신하고, 같은 SSBO를 vertex shader가 그대로 읽는다(CPU 왕복 없음).

### AZDO 요소 (Approaching Zero Driver Overhead)
| 기법 | 쓰는 곳 |
|---|---|
| DSA (`glCreate*`, `glNamed*`) | 모든 GL 객체 — bind-to-edit 제거 |
| 불변 저장소 `glNamedBufferStorage` | 모든 버퍼 |
| Persistent + coherent map, fence 링 | 프레임별 동적 데이터 |
| 메시 풀 (하나의 VBO/EBO) + `glMultiDrawElementsIndirect` | 정적 무대 전체 = 1 드로우 |
| 인스턴스 인덱스 트릭 (divisor=1 속성 + baseInstance) | MDI에서 인스턴스별 SSBO 조회 (`gl_DrawID` 없이 4.5 호환) |
| SSBO 재질/인스턴스/라이트 테이블 | 유니폼 대신 |
| Compute shader | 관객/펜라이트/파티클 |

## 4. 좌표계와 공연장

- **Y-up, 오른손, 단위 m.** 무대 앞 끝 = z=0, 객석은 +z 방향, 스크린은 -z.
- 아레나 플로어 y=0, 메인 스테이지 데크 y=1.5.
- 메인 스테이지 폭 28m × 깊이 12m, 花道(런웨이) 폭 3m가 z=0→30, 센터 스테이지 원형 r=4 at z=32.
- 플로어 블록(좌석 격자) + 양옆·뒤 계단식 스탠드.
- 모든 수치는 `live/data/venues/arena.json`에서 조정.

## 5. 렌더 파이프라인 (프레임 순서)

```
 [compute] audience/penlight sim → [compute] particles
 [pass] IMAG 카메라 → screen_tex (FBO, 저해상도 HDR)
 [pass] 메인 HDR (RGBA16F + depth)
        ├ 불투명: 정적 무대(MDI), 픽스처, 출연자, 관객 몸통 — PBR + 라이트 SSBO 루프
        ├ LED 스크린: screen_tex × LED 픽셀 마스크 (fwidth 기반 LOD로 모아레 억제)
        ├ 가산: 볼류메트릭 빔(콘 메시 + 레이 마칭, 깊이 클립)
        ├ 가산: 레이저, 펜라이트(HDR 발광), 컨페티
 [post] 블룸(다운/업 샘플 체인) → 노출 → ACES → sRGB → 비네트/그레인
```

### 조명 모델
- PBR: Cook-Torrance GGX + Smith + Schlick. metallic/roughness/emissive 재질 SSBO.
- 광원: 스팟(무빙헤드, 팔로우 스팟), 포인트. 라이트 SSBO 루프(≤128). 필요 시 타일 컬링 compute(M8+).
- 스크린 반사광: screen_tex 최저 mip 평균색을 넓은 면광원 근사(포인트 3개)로.
- 공연장은 기본적으로 어둡다: ambient ≈ 0. 빛은 거의 전부 무대 장비에서 온다 — 그래서 "라이브 같아" 보인다.

### 볼류메트릭 빔 (헤이즈)
콘 메시를 가산 블렌딩으로 그리고, 프래그먼트에서 **시선 레이 ∩ 콘** 구간을 해석적으로 구한 뒤 씬 깊이로 클립, 8~16 스텝 마칭하며
`산란 = haze × I(거리역제곱) × 원뿔 감쇠 × HG 위상함수` 를 적분한다. 헤이즈 농도는 큐로 제어.

## 6. 쇼 데이터 (큐시트)

`live/data/shows/demo.json` — 곡·섹션·포메이션·큐를 **마디(bar) 단위**로 기술. 런타임은 `np.interp`/`searchsorted`로 벡터 평가.

```json
{ "song": {"file":"demo_song.wav","bpm":128,"offset":0.0},
  "sections":[{"bar":0,"name":"intro","energy":0.3}, ...],
  "cues":[{"bar":8,"light":"fan","color":"member","penlight":"#ff4fa0","laser":null,"screen":"imag"}],
  "formations":[{"bar":0,"pos":[[-6,-4],[-3,-4],[0,-4],[3,-4],[6,-4]]}] }
```

시계: 재생 중엔 OpenAL `AL_SEC_OFFSET`이 마스터, 헤드리스/무음 땐 `perf_counter`. 모든 시스템은 `(t, beat, bar, phase)`만 받는다 → **같은 t면 같은 그림** (스크린샷 재현성).

## 7. 관객·펜라이트 — "기계적이지 않게"

한 사람 = 상태 벡터. compute에서 매 프레임:
1. 목표 각도 = 스타일 파형(박자 위상 − 개인 반응지연) × 개인 진폭 × 섹션 에너지 + 저주파 노이즈
2. **스프링-댐퍼 적분**으로 실제 각도가 목표를 따라감 → 오버슈트·관성·늦음이 자연 발생
3. 스타일: 상하(박자), 좌우 스웨이(발라드), 손 들기(클랩), 휴식(일부 랜덤)
4. 색: 큐가 정한 색 + 일부 "틀린 색/늦게 바꾸는 사람" 확률

단계적 고도화: M4 기본 → 이후 군중 파동(이웃 전파), 콜 타이밍 반응.

## 8. 카메라

- **좌석 프리셋**(1~6키): 아레나 앞열, 플로어 중앙, 花道 옆, 스탠드 1층, 스탠드 2층 끝, 센터 스테이지 뒤.
- 정지 시점 + 아주 약한 머리 흔들림(옵션), 자유 비행 디버그 카메라(0키).
- IMAG(방송) 카메라: 스크린용, 큐로 대상/구도 전환.

## 9. 디렉터리 (2026-12-05 재편)

저장소 안의 `idol_concert/` 폴더 하나가 독립 프로젝트 (복사만 하면 어디서든 `uv run live`).
의존 방향은 아래로만: `app → scenes → stage/people/world → render → core`, `assets`/`show`/`audio`는 옆에서 데이터 제공.

```
idol_concert/
  pyproject.toml uv.lock README.md docs/
  live/
    app.py            루프, CLI (--scene --shot --cam --start)
    scenes/           씬 레지스트리 (이름 -> 모듈 클래스), data/scenes/*.json
    core/             gpu mathx geom window camera imgio paths     (프로젝트 내용 모름)
    render/           pipeline batch skinned textures shadows structs
    world/            venue materials world
    stage/            fixtures lasers strobes blinders stagefx particles screen
    people/           performers audience retarget springs
    assets/           gltf idolgen props
    show/ audio/ tools/
    shaders/          common/ mesh/ stage/ crowd/ fx/ post/
    data/             venues/ shows/ scenes/ props.json | music/ assets/ generated/ (git 제외)
```

## 10. 코드 스타일
- 저장소 기존 스타일을 따른다: 짧은 이름, 한 줄 처리 선호, 주석은 "왜"를 짧게.
- 4칸 들여쓰기, 줄 길이 제한 느슨(140). `ruff` 설정을 넣어 두어 나중에 `ruff format`/탭 전환 등 일괄 변경 가능.

## 11. 열린 질문 (기본값으로 진행 중)
1. 목표 GPU / OS — 기본: Windows + 데스크톱 GPU, GL 4.5.
2. 출연자 수 — 기본 5인 (멤버 컬러: 핑크/블루/옐로/퍼플/그린).
3. 공연장 규모 — 기본 아레나 ~2만 석.
4. 곡 — 기본 128 BPM 데모곡 ~2분 (王道進行 코드).
5. 이후 제공할 리소스 형식 — 기본 glTF 2.0 (VRM은 glTF 확장이므로 같은 경로).
