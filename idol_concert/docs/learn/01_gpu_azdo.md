# 01. GPU에 일을 넘기는 법 — DSA, AZDO, MDI

> 코드: `live/core/gpu.py`, `live/render/batch.py`, `live/render/pipeline.py`

## 왜 Python에서 특히 중요한가
PyOpenGL의 GL 호출 1번은 C에서보다 수십~수백 배 비싸다 (인자 변환, 래퍼). 그래서 **호출 횟수 자체를 줄이는 것**이 성능의 전부다.
AZDO(Approaching Zero Driver Overhead)는 원래 C++ 드라이버 오버헤드를 줄이려는 기법 묶음인데, Python에서는 효과가 더 크다.
이 프로젝트는 프레임당 Python 함수 호출이 약 7,600개(IMAG 화면 포함), 갱신 로직이 약 0.8ms다.

## 1) DSA (Direct State Access, GL 4.5)
옛 방식: `glBindBuffer(...)` 후 `glBufferData(...)` — "바인드해서 편집". 상태가 전역이라 실수(다른 곳에서 바꾼 바인딩)가 잦다.
DSA: `glNamedBufferStorage(id, ...)`, `glTextureParameteri(id, ...)` — 객체 id에 직접 쓴다. → `core/gpu.py`의 모든 클래스.

## 2) 불변 저장소 `glNamedBufferStorage`
크기를 한 번 정하면 못 바꾼다. 대신 드라이버가 메모리를 최적 배치하고, 아래의 영속 매핑이 가능해진다. → `Buffer`

## 3) 영속 매핑 링 버퍼 (`Ring`)
```
[ slot0 | slot1 | slot2 ]   CPU는 slot i에 쓰고, GPU는 i-1, i-2를 읽는 중
```
- `GL_MAP_PERSISTENT_BIT | GL_MAP_COHERENT_BIT`로 한 번 매핑 → 그 메모리를 `np.ndarray` 뷰로 만든다 (`np.ctypeslib.as_array`).
- 매 프레임 데이터(라이트, 인스턴스, 프레임 UBO)를 그 뷰에 **numpy로 직접 쓴다**. `glBufferSubData` 복사 없음.
- 프레임 끝에 `glFenceSync`, 같은 슬롯을 다시 쓰기 전에 `glClientWaitSync` → GPU가 아직 읽는 메모리를 덮어쓰지 않는다.
- 바인딩은 `glBindBufferRange(target, binding, buf, offset, size)` — 오프셋 정렬 256바이트.

## 4) 메시 풀 + Multi-Draw-Indirect
- 모든 메시를 VBO 하나, EBO 하나에 이어 붙인다. 메시 = `(firstIndex, count, baseVertex)` 숫자 3개.
- 그리기 명령도 데이터다: `DrawElementsIndirectCommand {count, instanceCount, firstIndex, baseVertex, baseInstance}` 배열(`gpu.CMD`).
- `glMultiDrawElementsIndirect` 1번 = 명령 배열 전체 실행. 공연장(3만 인스턴스, 26종 메시)이 **드로우 콜 1번**.

### 인스턴스 인덱스 트릭 (gl_DrawID 없이)
MDI에서 셰이더가 "지금 몇 번째 인스턴스인지" 알아야 SSBO에서 행렬을 꺼낸다.
GL 4.6의 `gl_DrawID`/`gl_BaseInstance` 대신: 속성 7번에 `[0,1,2,...]` 버퍼를 **divisor 1**로 연결.
MDI의 `baseInstance`가 이 속성의 시작점을 옮겨주므로 `a_inst = baseInstance + gl_InstanceID`가 된다. → `MeshPool.build`, `shaders/mesh/mesh.vert`

## 5) 데이터는 SSBO 테이블
인스턴스(행렬, 틴트, 재질 id), 재질, 라이트, 관객, 파티클 모두 `std430` SSBO.
`shaders/common/common.glsl`의 struct ↔ `render/structs.py`의 numpy dtype이 **바이트 단위로 같아야** 한다. vec4/mat4만 쓰면 패딩 문제가 없다.

## 6) 정규 행렬 없이 법선 변환
`M = T·R·S`라면 법선 행렬 = `R·S⁻¹` = `mat3(M) * (n / s²)` (s² = 각 열 길이의 제곱). `inverse()` 없음. → `mesh/mesh.vert`

## 7) Reverse-Z
`glClipControl(LOWER_LEFT, ZERO_TO_ONE)` + 무한 원근 행렬(near→1, far→0) + `GL_GREATER`.
float 깊이의 정밀도가 0 근처에 몰려 있는 것을 먼 거리 쪽에 쓰게 된다. 100m 홀에서 z-fighting이 사라진다. → `core/mathx.perspective`
선형 거리 복원은 `near / depth` 한 줄 (`common.glsl: lin_depth`).

## 함정 노트 (실제로 밟은 것)
- `glClear`는 `glDepthMask`를 따른다. 어떤 패스가 depth mask를 끈 채로 끝나면 다음 프레임 깊이가 안 지워진다 → 첫 프레임만 정상. (`scene_pass`에서 클리어 전에 depth state를 세팅)
- 깊이 텍스처를 읽는 패스(볼륨 빔, SSR)는 그 깊이가 **붙어있지 않은** FBO에 그린다 (피드백 루프 방지). → `Target.nodepth`
- PyOpenGL은 기본으로 호출마다 `glGetError`를 한다. `OpenGL.ERROR_CHECKING=False`(기본) / 디버그 땐 `LIVE_GL_CHECK=1`.
