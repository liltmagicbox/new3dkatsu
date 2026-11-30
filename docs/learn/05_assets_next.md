# 05. 에셋 파이프라인과 다음 단계

> 코드: `live/gltf.py`, `scene/props.py`, `scene/performers.py`, `tools/fetch_samples.py`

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

## 지금 할 수 있는 것
- `data/props.json`에 glb 배치 (높이 맞춤, yaw).
- 멤버에 `"model"` → 그 멤버가 glTF로 교체, 동선/방향/점프를 따라감 (팔다리 애니메이션은 아직).
- 텍스처는 아직 셰이딩에 안 쓰고, **평균색을 base color에** 곱한다 (재질 기반 방향 유지).
- `write_glb()`: 절차 메시를 GLB로 내보내 Blender에서 열 수 있다.

## 리소스를 나중에 줄 때 권장 형식
- 출연자: glTF/GLB 또는 VRM(=glTF 확장). 휴머노이드 본 이름이 있으면 `BONES` 13본에 매핑해 지금의 무브 라이브러리를 그대로 리타깃할 수 있다.
- 곡: wav + BPM/마디/섹션을 show json에. (`song.file`만 바꾸면 됨)
- 공연장: venue json 숫자 조정, 또는 glb를 props로.

## 남은 로드맵 (제안)
1. GPU 스키닝 + glTF 애니메이션 재생 → 리타깃(13본 ↔ VRM humanoid).
2. 자동 노출(눈 적응): 휘도 mip + 1×1 적응 텍스처, GPU에서만.
3. 텍스처: bindless 또는 텍스처 배열(AZDO 방식) + 노멀맵.
4. 관객: 파동/콜 동작, LOD(먼 관객은 펜라이트만).
5. 큐 편집 도구: 타임라인 UI 또는 핫리로드 되는 show json.
6. 오디오: HRTF, 음속 지연, 섹션별 관객 반응 강도.
