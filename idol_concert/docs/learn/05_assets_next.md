# 05. 에셋 파이프라인과 다음 단계

> 코드: `live/assets/gltf.py`, `assets/props.py`, `people/performers.py`, `tools/fetch_samples.py`

## glTF 2.0을 numpy로 읽기
- GLB = 12바이트 헤더 + 청크(JSON, BIN). `.gltf`는 JSON + 외부/base64 버퍼.
- accessor → bufferView → buffer: `np.ndarray(shape, dtype, buffer, offset, strides)` 한 줄로 **인터리브된 데이터도** 뷰로 읽는다.
- 노드 계층: TRS(쿼터니언) 또는 matrix(열 우선!) → 월드 행렬.
- 좌표계가 이 프로젝트와 같다 (Y-up, m, +Z 정면). 변환 불필요.

## 스키닝 메시의 함정
스킨 메시의 정점은 노드 변환이 아니라 **바인드 공간**에 있다 (CesiumMan은 Z-up으로 누워 있음).
제자리 포즈로 세우려면 선형 블렌드 스키닝을 해야 한다:
```
J_i = jointWorld_i @ inverseBind_i
v'  = Σ_k w_k · J[joint_k] @ v        # numpy einsum, 정점 전체를 한 번에
```
이게 그대로 GPU 스키닝 셰이더의 식이다 — 다음 단계는 `jointWorld`를 애니메이션으로 바꾸고 J를 SSBO로 올리는 것.

## GPU 스키닝 (M11) — `render/skinned.py`, `shaders/mesh/skin.vert`
- 스킨 메시는 별도 메시 풀(정점 56B: 위치·법선·UV + **관절 4개(u16) + 가중치 4개**)에 바인드 공간 그대로 올린다.
- 매 프레임 CPU는 **팔레트**만 만든다: `place @ jointWorld @ inverseBind` (관절 수 × 4×4). 링 버퍼 → SSBO(binding 11).
- 정점 셰이더: `S = Σ w_k · pal[base + j_k]`, `world = S · v`. 인스턴스의 `info.y`가 그 모델의 팔레트 시작 위치.
- 모델 하나에 스킨이 여러 개(Seed-san 5개)면 관절 인덱스를 미리 이어붙여 팔레트 하나로 만든다.
- 그림자 패스는 같은 셰이더를 `#define DEPTH_ONLY`로 컴파일한 변형.

## 리타깃 (M11) — `people/retarget.py`
우리 댄스는 13본 오일러 각. 대상 리그(VRM, Mixamo, 자작)는 뼈 축 규칙이 제각각이라 **월드 공간 델타**로 옮긴다:
```
D_k = R_ours_k(지금) · R_ours_k(T포즈)ᵀ            # 우리 뼈가 T포즈에서 얼마나 돌았나 (월드)
R_target_world = D_k · R_target_rest_world          # VRM/Mixamo의 rest = T포즈
```
매핑 안 된 노드(어깨, 손, 손가락, 머리카락)는 부모를 따라간다. 엉덩이 위치는 우리 루트 오프셋(바운스, 스웨이)을 모델 스케일로 나눠 더한다.

## VRM 노드 컨스트레인트 (VRMC_node_constraint)
VRM 모델은 소매·비틀림 보조뼈를 **컨스트레인트**로 움직인다(pixiv 샘플: aim/roll, Seed-san: rotation 복사). 구현 안 하면 소매가 T포즈에 남는다.
- rotation: `dst = dstRest · slerp(I, srcRest⁻¹·src, w)`
- roll: 위 델타에서 축 둘레 비틀림(twist)만 남김 (쿼터니언의 축 성분만 투영)
- aim: rest의 aim 축이 소스 월드 위치를 향하게 (from-to 회전)
- 평가 순서: 위상 정렬 시 **부모뿐 아니라 소스도 먼저** 방문 (`assets/gltf._skeleton`).

## 스프링 본 (M12) — `people/springs.py`
머리카락·스커트의 2차 움직임. VRMC_springBone 1.0과 같은 모델(Verlet):
```
next = cur + (cur - prev)(1 - drag) + restDir·stiffness·dt + gravityDir·gravity·dt
next = head + normalize(next - head)·length          # 뼈 길이 유지
콜라이더(구/캡슐)의 가장 가까운 점에서 밀어내기         # 다리가 스커트를, 머리가 머리카락을 밀어냄
joint 월드 회전 = from_to(restDir, next - head) @ restRot
```
- 벡터화: 체인 **깊이 단계**(3~5번)만 파이썬 루프, 같은 깊이의 모든 체인은 numpy로 한 번에.
- 물리는 **월드 공간**에서 돈다 → 걷기·스핀·점프에 머리카락이 늦게 따라온다. 결과를 다시 모델 공간으로 돌려 팔레트를 만든다.
- 포즈 계산(리타깃 + 스프링)은 `update()`에서 **프레임당 1번**. 그림자·IMAG·메인 패스는 캐시된 팔레트를 그리기만 한다 (예전엔 패스마다 다시 계산했음).
- 자작 아이돌: 트윈테일/포니테일/사이드락 체인 + 스커트 방사형 체인 8개, 콜라이더(머리 구, 가슴·허벅지 캡슐)를 GLB에 `VRMC_springBone`으로 써넣는다 → 외부 VRM과 같은 코드로 돈다.
- 확인값: 스핀 구간에서 트윈테일 끝이 머리 기준 ±15~30cm, 스커트 밑단 ±4~5cm 흔들림, NaN 없음.

## 자작 모델 (idolgen.py)
"직접 만들기": 타원 링을 경로 따라 이어붙인(loft) 몸통/팔다리 + 플리츠 스커트 + 애니 얼굴 + 헤어 5종.
스킨 가중치는 경로를 따라 키프레임으로 주고 보간 → 팔꿈치·무릎·허리가 부드럽게 굽는다. 스커트 아래쪽은 허벅지와 가중치를 나눠 다리를 따라간다.
결과는 **진짜 스킨드 GLB + VRM식 humanBones 맵** → 외부 VRM과 완전히 같은 경로로 로드된다 (Blender로 열어볼 수 있음).

## 지금 할 수 있는 것
- `data/props.json`에 glb 배치 (높이 맞춤, yaw).
- 멤버에 `"model": "gen"` (자작 아이돌) 또는 `"assets/xxx.vrm"` → 휴머노이드면 댄스가 리타깃되어 GPU 스키닝으로 춤춘다. 아니면 정지 포즈로 동선만.
- props에 `"anim": 0` → glTF 애니메이션 재생 (CesiumMan 걷기).
- 텍스처: 에셋 텍스처는 **텍스처 배열 하나**(sRGB, 밉맵)에 넣고 재질이 레이어 번호만 든다 → 드로우마다 바인드 없음. 절차 재질은 여전히 텍스처 없이.
- `write_glb()`: 절차 메시를 GLB로 내보내 Blender에서 열 수 있다.

## 리소스를 나중에 줄 때 권장 형식
- 출연자: glTF/GLB 또는 VRM(=glTF 확장). 휴머노이드 본 이름이 있으면 `BONES` 13본에 매핑해 지금의 무브 라이브러리를 그대로 리타깃할 수 있다.
- 곡: wav + BPM/마디/섹션을 show json에. (`song.file`만 바꾸면 됨)
- 공연장: venue json 숫자 조정, 또는 glb를 props로.

## 남은 로드맵 (제안)
1. 표정(VRM expressions/모프 타깃): 노래 입모양, 윙크. 시선(lookAt)을 IMAG 카메라로.
2. 자동 노출(눈 적응): 휘도 mip + 1×1 적응 텍스처, GPU에서만.
3. 텍스처: bindless 또는 텍스처 배열(AZDO 방식) + 노멀맵.
4. 관객: 파동/콜 동작, LOD(먼 관객은 펜라이트만).
5. 큐 편집 도구: 타임라인 UI 또는 핫리로드 되는 show json.
6. 오디오: HRTF, 음속 지연, 섹션별 관객 반응 강도.
