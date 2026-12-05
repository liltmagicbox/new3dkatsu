# 02. 데이터 구조 — SoA, 벡터 시스템, GPU 상주 상태

> 코드: `stage/fixtures.py`, `people/performers.py`, `people/audience.py`, `shaders/crowd/crowd_sim.comp`

## 규칙: 파이썬 루프는 "엔티티 수"가 아니라 "시스템 수"만큼
| 대상 | 개수 | 어디서 | 루프 |
|---|---|---|---|
| 공연장 인스턴스 | 3만 | 초기화 numpy | 없음 (meshgrid, broadcast) |
| 무빙헤드 | 69 | CPU numpy | 없음. 프리셋 = (N,3) 방향을 내는 함수 |
| 출연자 뼈 | 5×13 | CPU numpy | **뼈 13개**만 돈다 (계층 순서 때문), 멤버 축은 벡터 |
| 출연자 파츠 | ~140 | CPU numpy | 없음. `W[perf, bone] @ local` 배치 행렬곱 1번 |
| 관객 | 1.8만 | **GPU compute** | 없음 |
| 파티클 | 1.5만 | **GPU compute** | 없음 |

## SoA (Structure of Arrays)
"무빙헤드 객체 69개" 대신 "열 69칸짜리 배열 여러 개": `pos[N,3] dir[N,3] col[N,3] inten[N] kind[N] rig[N] ...`
- 연산이 열 단위라 numpy 한 줄이 곧 SIMD 루프다: `s.dir = norm(s.dir + (target - s.dir) * k)` 는 69대 동시.
- 조건은 `np.where`, 그룹은 마스크: `s.inten[s.kind == 'wash'] = ...`

## 시스템 = 함수
`update(ctx)`가 테이블 전체를 한 번에 갱신한다. `ctx = (t, dt, beat, cue, ...)`만 입력이라 **같은 t면 같은 상태**(스프링처럼 이력에 의존하는 것은 warmup으로 재현).
모듈 인터페이스(`world/world.py`): `init / update / simulate / prepass / opaque / volume / additive / lights / spill / history`

## GPU 상주 상태: CPU는 초기값만
관객은 SSBO(`Fan` 구조체 128B × 1.8만)에 산다. CPU는 처음에 성향(반응 지연, 진폭, 열정, 최애색, 셔츠)만 넣고 끝.
매 프레임 `crowd/crowd_sim.comp`가 상태를 갱신하고 `Pose`(손/펜라이트 끝 좌표)를 쓴다 →
같은 버퍼를 `crowd/crowd.vert`(몸, 팔)와 `crowd/pen.vert`(펜라이트)가 그대로 읽는다. **CPU 왕복 0**.
`glMemoryBarrier(GL_SHADER_STORAGE_BARRIER_BIT)`가 compute 쓰기와 vertex 읽기 사이의 순서를 보장한다.

## FK를 벡터로 (performers.fk)
```python
for i, (name, parent, off) in enumerate(BONES):          # 13번
    L = trs(off, rz(a[:, i, 2]) @ rx(a[:, i, 0]) @ ry(a[:, i, 1]))   # (P,4,4) 멤버 전원
    W[:, i] = root @ L if parent < 0 else W[:, parent] @ L
```
부모가 먼저 계산돼야 하는 의존성만 루프로 남기고, 나머지 축은 전부 배열.

## 스타일을 바꾸고 싶다면
테이블을 dict-of-arrays → numpy structured array → 진짜 ECS(아키타입) 순으로 확장할 수 있다. 지금은 모듈마다 자기 SoA를 들고 있다.
