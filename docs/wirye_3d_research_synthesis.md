# 위례 3D 프로젝트 심층 문헌 조사 및 아키텍처 종합 보고서

> **문서 안내 및 확정 범위 구분**
> - 작성 기준일: 2026-12-30 (`README.md` 2026-12-29 기준 반영)
> - 본 보고서는 `README.md`의 **"목표"**와 **"정해진 것"**만을 프로젝트 **확정 사항**으로 다룹니다.
> - `README.md`의 "지금 기울어 있는 방향", "아직 정하지 않은 것", 제안 섹션 및 본 문서에서 새로 제시하는 웹·모바일 확장 전략은 모두 **문헌 근거 기반 권고안**이며, 팀(특히 뼈대 담당 친구분)과의 협의를 거쳐 채택 여부를 결정합니다.
> - 뼈대 제작은 친구분 담당이므로, 관련 항목은 강제 지침이 아니라 **사전 협의 기준과 참고용 기술 함정**으로 정리했습니다.
> - 코딩·IT·그래픽스 배경지식이 없는 분도 편하게 읽을 수 있도록, 영문 기술 용어는 원문을 유지하되 쉬운 한국어 풀이를 괄호나 짧은 문장으로 함께 적었습니다.

---

## 1. 핵심 요약 (Executive Summary)

본 보고서는 위례신도시(약 6.76㎢) 준실사 3D 재현 프로젝트의 성공 가능성을 높이고 시행착오를 줄이기 위해 5개 기술 트랙의 문헌 조사 결과와 `seoul-flight` 오픈소스 구축 사례를 교차 분석한 결과입니다. **프로젝트의 성패를 가를 가장 중요한 발견 5가지**는 다음과 같습니다.

1. **국토지리정보원 "공개 DEM(디지털 표고 모델, 땅의 높낮이를 숫자로 담은 격자 지도)"의 90m 격자 함정**
   - 일반 인터넷에서 바로 내려받을 수 있는 공개 DEM은 한 칸이 **90m × 90m** 크기로 매우 듬성듬성해, 큰 산과 평야만 파악할 수 있고 위례의 실제 도로 경사나 보도 단차를 표현할 수 없습니다.
   - 정밀한 5m·1m DEM(항공 LiDAR 기반)은 국가 보안상 "공개제한 공간정보"로 묶여 일반 즉시 다운로드가 어렵습니다.
   - **권고 대안:** 1:1,000 또는 1:5,000 **수치지형도**(전자 지형도)의 등고선과 표고점(높이 점)으로 QGIS(무료 지도 편집 프로그램)에서 **TIN**(불규칙 삼각망, 점들을 삼각형으로 이어 땅의 울퉁불퉁함을 만드는 방식)을 생성해 고해상도 DEM으로 변환하거나, 외부 지형 타일(AWS Terrain Tiles 등)과 비교·검증해야 합니다.

2. **위례신도시 3개 지자체 분할로 인한 경계 위상(Topology) 오류**
   - 위례신도시는 **서울 송파구, 경기 성남시(수정구), 경기 하남시** 3개 지자체에 걸쳐 있습니다.
   - 지자체별로 지도 관리 주체와 갱신 시기가 달라, 경계선 부근에서 도로·단지·공원이 미세하게 어긋나거나 겹치고 빠지는 **위상(Topology, 도형끼리의 연결 관계)** 오류가 자주 발생합니다.
   - **권고 대안:** 행정구역 대신 **큰 도로 기준으로 34개 구역을 나눈 현재 확정 결정(2026-12-29)**이 매우 타당합니다. 뼈대 합치기 단계에서 지자체 경계 구간의 중복·누락·좌표 어긋남을 별도로 점검하는 것이 안전합니다.

3. **RTX 3050(4GB VRAM) 환경에서 Nanite·GPU Lightmass·Lumen 사용의 높은 위험성**
   - **VRAM**(그래픽카드 전용 고속 메모리)이 **4GB**인 노트북급 RTX 3050에서는 Unreal Engine 5(UE5)의 최신 기능인 **Nanite**(폴리곤을 자동으로 아주 잘게 쪼개 그리는 기술)와 **Lumen**(실시간 빛 반사 기술)이 오히려 심각한 프레임 저하와 멈춤 현상을 유발합니다.
   - 특히 전체 도시(World Partition)를 한꺼번에 **GPU Lightmass**(그래픽카드로 그림자·빛을 미리 구워 이미지로 저장하는 기능)로 구우면 메모리 부족(OOM) 또는 드라이버 강제 종료(`D3D Device Lost`)가 발생하기 쉽습니다.
   - **권고 대안:** **전통적 LOD(거리에 따라 모델 세밀도를 2~3단계로 바꾸는 방식) + HISM**(같은 부품을 한 번에 묶어 빠르게 그리는 기능)을 기본으로 채택하고, 구역(칸) 단위로만 CPU/분리 베이킹하며 **텍스처 스트리밍 풀(이미지용 VRAM 상한)을 2GB로 고정**하는 생존 전략이 필수입니다.

4. **Blender → Unreal Engine 전환 시 Normal Map(요철 지도) 반전 및 축·단위 함정**
   - Blender는 표면에 울퉁불퉁함을 주는 **Normal Map**(빛의 반사 방향을 색상으로 기록해 가짜 입체감을 내는 이미지)을 **OpenGL(+Y)** 방식으로 해석하지만, Unreal Engine은 **DirectX(-Y)** 방식을 사용합니다.
   - 그대로 가져오면 튀어나와야 할 벽돌이나 창틀이 **움푹 들어가 보이는 현상**이 생깁니다. 반드시 Unreal에서 **`Flip Green Channel`(초록색 채널 뒤집기)** 옵션을 확인하고 육안 검증해야 합니다.
   - 또한 단위(Blender `1m` vs Unreal `1cm`)는 Blender에서 억지로 바꾸지 말고 `1m`를 유지한 채 내보내기 전 **`Ctrl + A > All Transforms`(크기·회전값 초기화 확정)**를 적용해야 합니다.

5. **Blender 원본 하나로 PC + 웹·모바일을 동시 구동하는 "서버비 0원" 통합 아키텍처 (확장 권고안)**
   - UE5의 웹 빌드(HTML5) 공식 지원은 중단되었고, **Pixel Streaming**(클라우드 서버에서 UE5를 대신 돌리고 영상만 스마트폰으로 보내는 방식)은 동시 접속자 1명당 시간당 `$0.70~$2.50+`의 GPU 서버비와 영상 전송비가 발생해 장기 2인 프로젝트에 맞지 않습니다.
   - **권고 대안:** **Blender 원본(`.blend`) 하나를 단일 진실 공급원(Single Source of Truth, 모든 결과물의 유일한 기준 원본)**으로 삼아 ① Blender 고품질 렌더, ② Unreal Engine PC 실시간(RTX 3050 4GB), ③ **Three.js**(웹 브라우저에서 3D를 그리는 라이브러리) + **NASA AMMOS `3DTilesRendererJS`**(거대 도시 3D 타일을 자동으로 나눠 불러오는 오픈소스 도구) + **OGC 3D Tiles**(대용량 3D 지리정보 표준 형식) + **glTF/KTX2** 정적 웹 뷰어(서버비 사실상 0원), ④ 핵심 명소 3~5곳에 대한 **3D Gaussian Splatting(`.spz`)**(사진을 3D 점 구름처럼 압축해 실사처럼 보여 주는 기술) 하이브리드 구조를 권고합니다.

---

## 2. 트랙별 심층 문헌 발견 정리 (트랙 1~5)

### 트랙 1: 한국 공공 GIS · 위례신도시 특화 데이터

> **용어 풀이:** **GIS**(지리정보시스템, 지도와 위치·건물 속성을 함께 다루는 기술), **EPSG:5186**(한국 중부지역을 평면 좌표로 나타내는 공식 좌표계 표준, 단위는 미터), **Floating-point precision error**(부동소수점 정밀도 오류, 숫자가 너무 크면 컴퓨터가 소수점 아래 계산을 놓쳐 화면이 떨리거나 도형이 깨지는 현상), **Raycast**(가상의 광선을 쏴서 지형 표면과 만나는 높이를 찾는 기법).

| 구분 | 핵심 내용 |
|---|---|
| **핵심 기법** | - `GIS건물통합정보` 바닥 다각형과 높이(`A16`/`HEIGHT`) 속성 활용<br>- 1:1,000 또는 1:5,000 수치지형도 등고선·표고점 → QGIS **TIN** → 고해상도 DEM 보간<br>- **Local Origin Shift**(기준점 평행이동): EPSG:5186의 큰 좌표값을 대상지 중심 `(0, 0)`으로 옮겨 저장<br>- 높이 누락 시 5단계 보완(실측 높이 → 층수×층고 → 외부 OSM 높이 → 연면적÷바닥면적 → 기본값) + 이상치 제거<br>- 경사지 들뜸 방지를 위해 건물 피벗(기준점)을 바닥에 두고 지형 최솟값 기준 지하 기초 연장(**Skirt/Foundation**, 건물 아래로 치마처럼 벽을 조금 더 내려 공중에 뜨지 않게 하는 처리) |
| **숨은 함정** | - 국토지리정보원 **공개 DEM은 90m 격자**라 도로 경사·인도 단차 표현 불가 (5m·1m DEM은 공개제한 공간정보)<br>- `VWorld`(국토교통부 3D 지도 서비스) CityGML/OBJ 3D 건물은 Blender 직행 불가(QGIS/FME 변환 필요), 대규모 반출·상업 이용 시 규정 확인 필요<br>- EPSG:5186 좌표(X=200,000대, Y=500,000대) 그대로 입력 시 Blender/Unreal 떨림(Jittering) 및 깨짐<br>- 타원체고(위성 기준 높이)와 수준원점(해수면 기준 높이) 기준면 차이로 건물·지형 높이 불일치<br>- **송파구·성남시(수정구)·하남시** 3개 지자체 분할 경계의 중복·누락·단절·위상 오류 |
| **위례 3D 적용 포인트** | - 친구분(뼈대 담당)과 **공개 DEM 실제 해상도 확인** 및 수치지형도 등고선 기반 TIN 제작 가능 여부 선제 협의<br>- 프로젝트 기준 원점 1곳을 `(0, 0, 0)`으로 확정하고 실제 EPSG:5186 좌표와 기준 높이를 `README.md`에 기록<br>- 행정구역 경계 대신 확정된 **34개 큰 도로 기준 구역**으로 관리하되, 3개 지자체 경계 도로·단지 부근 중복/빈틈 체크리스트 별도 운용 |

---

### 트랙 2: 사진 기반 준실사 & Blender → Unreal 변환

> **용어 풀이:** **De-lighting**(탈조명, 사진에 찍힌 햇빛·그림자·반사를 지워 중립적인 원래 색감만 남기는 작업), **Albedo / Base Color**(빛이나 그림자가 섞이지 않은 물체 고유 색상 이미지), **AO Map**(Ambient Occlusion, 틈새나 구석에 생기는 은은한 어두움을 미리 기록한 이미지), **Interior Mapping / Parallax Windows**(유리창 뒤에 실제 방을 만들지 않고 착시 계산으로 3D 실내 깊이감을 보여 주는 기법), **MikkTSpace**(Blender와 Unreal이 공통으로 쓰는 표면 방향 계산 표준), **Tangent Space**(물체 표면을 기준으로 요철 방향을 계산하는 좌표 방식).

| 구분 | 핵심 내용 |
|---|---|
| **핵심 기법** | - **촬영 예방:** 흐린 날(Overcast) 촬영 + **CPL(원형 편광) 필터**로 유리창·유광 외벽 반사 억제<br>- **무료 De-lighting:** **Agisoft De-Lighter**(밝은 곳에 노란 브러시, 그림자 곳에 파란 브러시를 칠해 중립색 생성) + **Krita / GIMP**(국소 그림자·얼룩 보정)<br>- **이중 음영(Double-Shading) 방지:** 그림자를 지운 Base Color에 Blender에서 구운 Normal Map + AO Map을 조합<br>- **가짜 실내 깊이감(Interior Mapping):** UE5는 `Material Custom Node/Function` + `Texture2D Array`(방 사진 묶음) + HISM `Per-Instance Custom Data`(창문별 난수)로 다양한 방·블라인드·야간 조명 구현. 웹(Three.js)은 `three-fenestra` + `InstancedMesh` + `roomSeed` + 4×4 아틀라스 + 원거리 단순 틴트 LOD 적용<br>- **정적 건물 표준 포맷:** **glTF/GLB**(Khronos 개방형 3D 표준, PBR 재질 내장·탄젠트 처리 깔끔·웹과 포맷 공유 가능) 우선, 특수 충돌체(`UCX_` 접두사)나 애니메이션은 **FBX** 활용 |
| **숨은 함정** | - 사진 속 그림자를 안 지우고 Unreal 조명을 켜면 그림자가 두 번 겹쳐 어색해짐<br>- Blender(오른손 Z-Up, `1m`) vs Unreal(왼손 Z-Up, `+X Forward`, `1cm`) 불일치 → `Ctrl + A > All Transforms` 미적용 시 노멀맵·충돌체 뒤틀림<br>- **Normal Map 반전:** Blender OpenGL(+Y) vs Unreal DirectX(-Y) → 미교정 시 요철이 반대로 뒤집힘<br>- Normal Map 베이킹 이후 메시 삼각화(Triangulation) 구조를 바꾸면 요철 음영이 깨짐 |
| **위례 3D 적용 포인트** | - `README.md`의 "흐린 날 촬영·그림자 제거·유리 별도 제작·내부 어둡게 처리" 방향을 기술적으로 뒷받침: 첫 시험 상가부터 **Agisoft De-Lighter**와 **CPL 필터** 테스트 권고<br>- Unreal 임포트 시 glTF 자동 변환을 과신하지 말고, 벽돌·창틀 모서리에서 **`Flip Green Channel` 여부를 눈으로 반드시 확인**<br>- FBX를 쓸 경우 `Tangent Space` 체크, 모든 모델은 Blender에서 `1m` 단위 유지 + `All Transforms` 적용 후 내보내기<br>- 상가·아파트 고층부 창문은 실제 실내를 모델링하지 않고 **Interior Mapping**을 도입해 제작 시간과 VRAM을 동시에 절감 |

---

### 트랙 3: RTX 3050 (4GB VRAM) 대규모 도시 UE5 최적화

> **용어 풀이:** **World Partition**(거대한 맵을 바둑판 칸으로 나눠 플레이어 주변만 불러오는 UE5 기능), **HLOD**(Hierarchical Level of Detail, 멀리 있는 여러 건물을 하나의 단순한 덩어리와 한 장의 이미지로 합쳐 그리는 기능), **Draw Call**(중앙처리장치 CPU가 그래픽카드 GPU에 "이 물체 그려라"라고 명령하는 횟수, 많을수록 느려짐), **OOM**(Out of Memory, 메모리 부족으로 프로그램이 꺼지는 현상), **Visibility Buffer / VRAM Thrashing**(화면에 보일 삼각형을 미리 기록하는 버퍼가 4GB를 넘쳐, 느린 일반 메모리로 데이터를 계속 주고받느라 화면이 뚝뚝 끊기는 현상), **SSR**(Screen Space Reflection, 화면에 보이는 범위만 가볍게 반사시키는 기법), **VSM**(Virtual Shadow Maps, 고해상도 실시간 그림자 기술로 VRAM 소모가 큼).

| 구분 | 핵심 내용 |
|---|---|
| **핵심 기법** | - **전통적 LOD(2~3단계) + HISM 채택:** 메모리 사용량이 정적이고 예측 가능(3.5GB 이하 통제 용이), Draw Call을 크게 줄여 RTX 3050급에서 **30~45 FPS** 안정 유지<br>- **Bake What You See:** 맵 전체가 아니라 현재 불러온 소수 칸(셀)만 분리해 빛·그림자 베이킹<br>- **라이트맵(빛 지도) 해상도 제한:** 배경 소품 `32~64`, 주요 건물 `128~256`, `Statistics > Lightmap Information`으로 로드 구역 합계 **1.5GB 미만** 유지<br>- **CPU Lightmass 폴백:** GPU Lightmass 크래시 시 시스템 RAM(16~32GB)을 쓰는 CPU 방식으로 전환<br>- **Texture Streaming Pool 고정:** `Config/DefaultEngine.ini`의 `[SystemSettings]`에 `r.Streaming.PoolSize=2048` 설정(4GB 중 2GB를 텍스처에 할당, 나머지 2GB는 화면·형상용 확보)<br>- **HLOD 제한:** HLOD 텍스처 아틀라스(묶음 이미지) 최대 크기를 `2048` 이하로 제한하고 셀 단위 스트리밍 설정 |
| **숨은 함정** | - 4GB VRAM에서 **World Partition 전체를 GPU Lightmass로 한 번에 구우면** 광선추적 구조+버퍼 때문에 즉시 OOM / `D3D Device Lost` 발생<br>- **Nanite 위험:** VisBuffer·컬링 고정 오버헤드가 크고 밀집 도시에서 VRAM Thrashing 발생, 전통적 구운 라이트맵과 호환되지 않음<br>- **Lumen 및 VSM**은 4GB VRAM 예산을 단숨에 초과<br>- (`README.md` 인용 보고) UE 5.8.1 + World Partition 환경에서 구운 조명 설정이 자동으로 풀리는 사용자 보고 존재 |
| **위례 3D 적용 포인트** | - `README.md`의 "Lumen 끄고 구운 조명 먼저 시험" 방향을 문헌으로 강력히 지지: **Nanite·Lumen·VSM Off**, **전통적 LOD + HISM**, `r.Streaming.PoolSize=2048`을 기본 세팅으로 권고<br>- 에디터에서 `Stat Streaming`, `Stat RHI`, GPU 프로파일러(`Ctrl+Shift+,`)를 켜 두고 상시 모니터링<br>- 첫 시험 구역(1~2칸)에서 World Partition 구운 조명 유지 여부(5.8.1 이슈 포함)를 먼저 검증하고, 문제 시 소규모 레벨 분리 또는 경량 동적 조명 + SSR 조합으로 전환 검토 |

---

### 트랙 4: 소규모 팀 실제 도시 재현 포스트모템 & 협업 · MCP 실무

> **용어 풀이:** **Modular Kit**(레고 블록처럼 규격을 맞춰 조합하는 반복 건축 부품 세트), **Trim Sheet**(창틀·몰딩·처마 같은 여러 장식 띠를 한 장의 텍스처에 모아 넣어 Draw Call을 줄이는 기법), **Texel Density**(물체 크기 대비 텍스처 화소 밀도, 예: `5.12 px/cm`처럼 통일해야 어떤 벽은 선명하고 어떤 벽은 흐릿해지지 않음), **Hero Building**(플레이어 시선을 사로잡는 핵심 랜드마크 건물로, 고유하게 공들여 제작), **Blockout / Graybox**(세부 장식 없이 회색 상자만으로 크기·높이·도로 폭을 먼저 확인하는 가조립 단계), **Non-manifold**(비다양체, 종이 한 장처럼 두께가 없거나 면이 꼬여 3D 엔진이 안팎을 구분하지 못하는 오류), **MCP**(Model Context Protocol, AI 도구가 Blender·Unreal을 직접 조작하게 해 주는 연결 표준).

| 구분 | 핵심 내용 |
|---|---|
| **핵심 기법** | - **번아웃 방지 = 모듈러 킷 + 트림 시트:** 2m/4m 격자와 층고 규격을 통일해 반복 부품 약 20종(벽·창틀·난간·기둥·실외기 등)으로 다수 건물 조립<br>- **초기 텍셀 밀도 확정:** 예) `5.12 px/cm` 및 트림 시트 배치 구조를 제작 초기에 확정<br>- **반복감 해소:** **Hero Building**(위례 중앙타워·트램 광장 등)만 고유 제작하고, 일반 건물은 마스터 머티리얼(색조 변형 + **Vertex Painting**(꼭짓점에 칠해 얼룩·물때를 섞는 기법) + 데칼(스티커처럼 덧씌우는 얼룩·보수 자국))로 변주<br>- **그레이박스(Blockout) 선행:** 전체 높이와 도로 폭 검증을 끝내고 나서 디테일 진입<br>- **대용량 바이너리 협업 VCS 대안:** **Diversion**(클라우드 게임 VCS, Soft Locking 지원), **Perforce Helix Core**(5명 무료, 업계 표준 파일 잠금), **Anchorpoint**(GitHub 코드 + NAS/S3 호환 MinIO 대용량 분리 + 잠금), **Unity Version Control**(구 Plastic SCM, 3인 이하 무료) |
| **숨은 함정** | - 모든 건물을 100% 고유 모델링하면 소규모 팀은 거의 확실히 중도 번아웃<br>- 텍셀 밀도와 트림 시트를 중간에 바꾸면 기존 건물 전체 UV(텍스처를 펼친 도면) 재작업 지옥 발생<br>- **Git LFS** 무료 한도(저장 10GiB, 월 전송 10GiB)는 3D 도시 프로젝트에서 빠르게 소진<br>- **Blender/Unreal MCP 한계:** ① AI는 화면을 직접 '보지' 못하고 좌표·계층 텍스트만 처리(미적 판단·조명 감각 부족), ② AI 생성 메시는 토폴로지 꼬임·Non-manifold 오류가 잦아 라이트맵 전 수동 정리 필수, ③ 로컬에서 코드를 실행하므로 **원격/LAN 개방 금지(보안 위험)**, ④ 엔진 버전 업데이트 시 커뮤니티 MCP 호환성 깨짐 |
| **위례 3D 적용 포인트** | - `README.md`의 "부품 재사용·단순한 곳과 자세한 곳 구분" 철학과 완벽히 일치: 첫 시험 상가 제작 시 **위례용 2m/4m 격자·텍셀 밀도·공용 트림 시트** 초안을 함께 확정<br>- MCP는 **반복 자동화**(수천 개 이름 규칙 정리, GIS 기반 그레이박스 배치, 마스터 머티리얼 일괄 할당, 폴리곤/UV 누락 검사)에만 집중하고, 미적 판단·최종 메시 정리는 사람이 직접 수행 + 로컬 격리 환경 유지<br>- 협업 보관은 초기에는 **GitHub(코드·문서) + 클라우드/외장하드(대용량 `.blend`·사진원본)** 단순 분리를 유지하되, 파일 충돌·용량이 커지면 **Diversion** 또는 **Perforce Helix Core** 전환 검토 |

---

### 트랙 5: 스마트폰(모바일) + 웹 브라우저 구동 전략

> **용어 풀이:** **Pixel Streaming**(클라우드 서버 PC에서 게임을 실행하고 영상 화면만 실시간 전송하는 기술), **WebRTC**(브라우저에서 초저지연 영상·음성을 주고받는 통신 표준), **glTF-Transform**(glTF 3D 파일을 자동 최적화·압축하는 CLI 도구), **Meshopt / Draco**(3D 도형 좌표 데이터를 작게 압축하는 기술), **KTX2 / Basis Universal(ETC1S/UASTC)**(파일이 작을 뿐 아니라 GPU 메모리 안에서도 압축된 채로 유지되는 텍스처 형식), **Jetsam**(iOS Safari에서 메모리를 많이 쓰는 브라우저 탭을 애플 운영체제가 예고 없이 강제 종료하는 기능), **SSE**(Screen-Space Error, 화면에서 오차가 몇 픽셀 이상 보일 때 더 정밀한 타일을 불러올지 정하는 기준), **3DGS(`.spz`)**(3D Gaussian Splatting, 수많은 타원형 색 점을 겹쳐 사진처럼 실사 장면을 재현하는 기술의 고압축 파일 형식).

| 방식 | 핵심 장점 | 치명적 한계 / 주의점 | 위례 3D 적합도 |
|---|---|---|---|
| **A. UE5 Pixel Streaming** (클라우드 GPU) | 모바일 성능 무관, PC급 UE5 그래픽(Lumen/Nanite 포함) 30~60fps 송출 | 동시 접속자 1명당 GPU 서버 `$0.70~$2.50+/시간` + WebRTC 트래픽 `$0.05~$0.09/GB`. 100명 동접=서버 100대. 지연·배터리·데이터 소모 극심 | **부적합** (2인 장기 프로젝트 비용 폭탄) |
| **B. 정적 웹 3D 뷰어** (Three.js + `3DTilesRendererJS` + OGC 3D Tiles + glTF/KTX2) | **서버비 사실상 0원**(GitHub Pages / Cloudflare Pages / Vercel 등 정적 호스팅), 동접 무제한, 지연 0, 스마트폰 즉시 접속 | iOS Safari 메모리 제한(Jetsam) 대응 필수, PC UE5만큼의 무거운 조명·반사는 단순화 필요 | **매우 적합 (권고 핵심)** |
| **C. 3DGS(`.spz`) 하이브리드** | 10~30MB 압축 파일로 정적 호스팅(비용 0원), 실사에 매우 가까운 시각 품질 | 모바일 안정 30~60fps 기준 **100만~200만 스플랫 이하** 제한, 충돌·게임 로직·낮/밤 조명 변경 불가 | **부분 보완 최적** (핵심 명소 3~5곳 포털) |
| **D. UE5 모바일 네이티브 앱** | 앱 설치형 단독 실행 가능 | 앱스토어 배포·용량·Mobile Forward Renderer 별도 최적화 부담 과중 (참고로 UE5 HTML5 웹 빌드는 공식 지원 중단) | **비권고** (유지보수 이중 부담) |

- **위례 3D 적용 포인트:** 현재 `README.md`의 확정 목표는 PC(Blender 렌더 + Unreal 실시간)이지만, 가족·친구·외부인에게 링크 하나로 위례를 보여 주려면 **방식 B(6.76㎢ 전체 자유 이동) + 방식 C(위례중앙광장·휴먼링 산책로·트램역 등 포토 스팟 3~5곳 실사 포털)** 확장 로드맵이 비용 대비 효과가 압도적으로 높습니다.

---

## 3. seoul-flight vs. 위례 3D 비교 분석

사용자 공유 사례인 `seoul-flight`는 서울 광역 도시를 웹에서 가볍게 띄우는 데 매우 뛰어난 실전 파이프라인입니다. **그대로 가져올 검증된 지혜**와 **위례 3D(Blender 준실사 → Unreal + 웹·모바일)에 맞게 바꿔야 할 지점**을 분리하면 다음과 같습니다.

| 비교 항목 | `seoul-flight` 사례 | 위례 3D 대응 전략 (그대로 가져올 것 vs 바꿀 것) |
|---|---|---|
| **공간 범위 · 목적** | 서울 광역 비행 체험(웹 브라우저 실시간) | **바꾸기:** 위례 약 6.76㎢ 눈높이 준실사 산책 + 사진 기반 디테일(Blender 렌더 → Unreal 실시간 → 웹·모바일 확장 권고) |
| **건물 원천 자료** | VWorld GIS건물통합정보 + BBBike Seoul(`Seoul.osm.pbf`)로 누락 5,841동 `--osm-fill` 보완 | **그대로 가져오기:** GIS건물통합정보를 주력으로 쓰되, 누락 건물은 Overture Maps/OSM으로 자동 보완하는 전략 채택 |
| **대용량 파일 처리** | 1GB+ `.shp`/`.dbf`를 4,096건씩 스트리밍, CP949/UTF-8 한글 인코딩 자동 판별, 1㎡ 미만·빈 도형·중복·단지 경계선 제거 | **그대로 가져오기:** 친구분이 뼈대 데이터를 전처리할 때 위 정제 규칙(한글 인코딩, 1㎡ 미만·중복·단지 경계선 제거)을 체크리스트로 활용 |
| **좌표 원점 · 지형** | EPSG:5186·5174 → 롯데월드타워 단일 원점 변환. 경사지 바닥 최솟값(`base`) 처리. AWS Terrain Tiles(줌 13 Terrarium) | **부분 채택 + 보강:** 단일 원점 변환과 `base` 최솟값 들뜸 방지는 **그대로 가져오기**. 지형은 광역용 줌 13 타일만 믿지 말고, 위례 눈높이 도로 경사를 위해 **수치지형도 등고선 TIN DEM**과 정밀 비교 필수 |
| **높이 추정 규칙** | 5단계 폴백(① `A16` → ② 층수×층고 → ③ OSM → ④ 연면적÷바닥면적 → ⑤ 용도·면적 기본값 약 21%) + 이상치 필터 | **그대로 가져오기:** 뼈대 제작 시 높이 누락·이상치(연면적 < 바닥면적 등) 자동 보정 규칙으로 매우 훌륭하며, **추정된 건물은 플래그(표시)로 따로 구분** |
| **타일 크기 · 저장 포맷** | 256m 타일, 2,048m(8×8) `.bin`(1/32m 정수), `far.bin`(1/16m). 건물 인덱스 난수 씨앗 고정 | **부분 채택 + 바꾸기:** `README.md`의 **200~250m 칸** 개념 및 "난수 씨앗 고정으로 LOD 전환 시 외형 일관성 유지" 지혜는 **그대로 가져오기**. 다만 위례는 사진·UV·재질이 핵심이므로 자체 `.bin` 대신 **`.blend` 원본 + `.glb` / OGC 3D Tiles(`tileset.json`) + KTX2** 표준 포맷 사용 |
| **건물 외형 · 재질** | Procedural Tokyo(MIT) 기반 절차적 메시 + 셰이더 창문 + Poly Haven(CC0) + three-geospatial 하늘 | **바꾸기:** 먼 배경/단순 구역은 절차적 규칙·Poly Haven을 그대로 활용하되, 근거리(0~15m)·주요 상가는 **직접 촬영 + De-lighting 사진·개별 모듈러 킷·Interior Mapping**으로 준실사화 |
| **웹 스트리밍 · 로딩** | 3단계 LOD(≤900m / ≤3,000m / >3,000m, 충돌 ≤600m) + Web Worker(`earcut` 삼각분할, 프레임당 5MB GPU 업로드 제한) | **그대로 가져오기(철학) + 업그레이드:** 3단계 LOD와 프레임당 업로드 제한 철학은 계승하되, **Three.js + `3DTilesRendererJS` + `glTF-Transform`(Meshopt/KTX2)** 기반으로 표준화해 iOS Safari 메모리 안전성 확보 |

---

## 4. 친구분(뼈대 담당)과의 인계 기준 및 `README.md` 미정 항목별 근거 가이드

아래 표는 `README.md`의 **"아직 정하지 않은 것"** 11개 항목 전체를 빠짐없이 다루며, 각 항목에 대해 문헌 근거 기반의 권고 선택지와 이유를 정리한 것입니다. 확정 사항이 아니므로 친구분과 논의 후 결정 내용을 `README.md`의 "정해진 것"으로 옮겨 기록하시면 됩니다.

| `README.md` 미정 항목 | 문헌 근거 기반 권고 선택지 | 추천 이유 및 친구분(뼈대) 협의 포인트 |
|---|---|---|
| **1. 뼈대의 범위** | **건물 + 도로·지형·녹지 경계까지 단순 덩어리로 포함** (세부 보도턱·가로수는 제외) | 건물만 넘기면 경사지에서 들뜸·묻힘 검증이 불가능하고 그레이박스 도로 폭을 확인할 수 없음. 트랙 4 교훈상 **그레이박스 단계에서 전체 높이와 도로 폭을 먼저 검증**해야 수개월의 재작업을 막음. |
| **2. 원점 좌표** | **위례 중심부(예: 22번 구역 내 기준점 1곳)를 `(0, 0, 0)`으로 설정하고 실제 EPSG:5186 X/Y/Z 값 문서화** | `EPSG:5186` 원래 좌표(20만·50만 단위)를 그대로 쓰면 부동소수점 정밀도 오류(화면 떨림·깨짐) 발생. **모든 구역·칸이 동일한 단일 원점을 공유**해야 나중에 조각이 어긋나지 않음. |
| **3. 뼈대 인계 기준** | - 좌표계: **EPSG:5186** 통일 후 원점 평행이동<br>- 단위/축: **1단위 = 1m, Z-Up, +Y 북쪽(Blender)**<br>- 형식: 원본 **`.blend`**, 전달 **`.glb`** (특수 충돌 필요 시 `.fbx`)<br>- 식별자: **`bldg_고유번호`** + 구역/학교 번호 + 높이 추정 여부 표시 | `bldg_고유번호`가 있어야 나중에 뼈대를 갱신해도 사진·디테일 연결이 안 깨짐. **glTF/GLB**는 Blender→Unreal과 향후 웹·모바일 파이프라인이 같은 표준을 공유할 수 있어 효율적. 높이 보간은 `seoul-flight` 5단계 규칙 참고. |
| **4. 뼈대에 쓸 자료** | - 건물: **GIS건물통합정보** (+ 누락 시 **Overture Maps/OSM** 보완)<br>- 지형: **국토지리정보원 공개 DEM(90m)의 해상도 한계 확인 후, 1:1,000·1:5,000 수치지형도 등고선·표고점 기반 TIN DEM** 우선 검토 (보조로 AWS Terrain Tiles 비교) | 공개 DEM(90m)은 도로 경사를 담지 못함. 5m·1m DEM은 공개제한이라 즉시 다운로드가 어려우므로, **수치지형도 → QGIS TIN 보간**이 현실적 정석. VWorld CityGML은 변환·반출 규정 확인 후 보조 참고용으로만 사용. |
| **5. 경계 도로의 소속** | **도로만 따로 분리 묶음(독립 레이어/컬렉션)으로 관리** | 송파·성남·하남 3개 지자체가 겹치는 경계부에서 도로 중복·누락 위상 오류가 가장 많이 발생함. 도로를 별도 묶음으로 두면 34개 구역 어디를 고쳐도 경계 도로가 겹치거나 사라지지 않음. |
| **6. 파일 보관 방법** | - **단기(1~2단계):** 코드·문서·경량 데이터는 **GitHub**, 대용량 `.blend`·사진원본·렌더는 **클라우드/외장하드**(상대 경로 분리)<br>- **중기(충돌·용량 증가 시):** **Diversion** 또는 **Perforce Helix Core**(5명 무료, 파일 잠금) 전환 검토 | GitHub 일반 파일 100MB 제한 및 Git LFS 무료 한도(저장 10GiB, 전송 월 10GiB)는 3D 도시 프로젝트에서 금방 소진됨. `.blend`/`.uasset`은 병합이 불가능하므로 **한 번에 한 명만 수정(파일 잠금)** 규칙이 필수. |
| **7. 성능 기준** | **RTX 3050(4GB VRAM, 노트북)에서 1080p 중간 옵션 30fps 이상**, VRAM 상한 **3.5GB 이하**, 로드 구역 라이트맵 **1.5GB 미만** (추가 권고: 웹·모바일은 `renderer.info.memory.textures` **200~300MB 이하**) | 트랙 3 벤치마크 기준 **전통적 LOD(2~3단계) + HISM** + `r.Streaming.PoolSize=2048` + Lumen/Nanite/VSM Off 세팅 시 RTX 3050에서 30~45 FPS 달성이 가능함이 확인됨. |
| **8. 시작 구역** | **22번 구역(위례중앙광장·중앙타워)** (`README.md` 제안과 동일) | 독립 상가·단지 내 상가·아파트·광장이 한데 모여 있어, 모듈러 킷·Hero Building·경사·웹 3DGS 포토 스팟 시험을 한 번에 검증하기 가장 적합. 나머지 33개 구역은 단순 블록으로 유지. |
| **9. 첫 작업 대상** | **3~5층 규모의 네모반듯한 상가 1동 + 그 앞 거리(0~15m 구간)** (`README.md` 제안과 동일) | 처음부터 중앙타워 같은 Hero Building을 잡으면 번아웃 위험이 큼. 평면 상가 1동으로 `촬영 → De-lighting → 모듈러/텍셀 밀도 → Blender → Unreal(노멀맵·라이트맵) → 웹 glTF/KTX2` **전 구간 파이프라인**과 작업 시간을 먼저 측정해야 함. |
| **10. 최종 형태** | **1단계: 1인칭/자유 산책 → 2단계(확장): 웹·모바일 뷰어 및 핵심 명소 3DGS 포털 → 3단계(선택): 운전·행인·미션** | `README.md` 확정 사항("1인칭·3인칭 구동 방식은 나중에 정함")을 존중하면서, **산책 모드**를 먼저 완성해야 RTX 3050 메모리·성능과 제작 시간 예산을 통제할 수 있음. |
| **11. 역할 분담** | **친구분: 뼈대(GIS 정제·원점·지형·단순 건물·경계 점검)** / **나: 촬영·De-lighting·모듈러 킷·Blender 준실사·Unreal 최적화·웹 변환 검증** (단, 상가 1동 시험 후 공수 재협의) | 트랙 4 소규모 팀 사례상 초반에 파이프라인 검증(나)과 공간 정합성(친구분) 책임을 분리하되, `.blend` 동시 수정 금지 규칙과 파일 인계 검수 기준을 문서로 합의하는 것이 충돌을 막는 지름길. |

> **친구분께 정중히 공유할 수 있는 GIS 함정 요약 3줄:**
> 1. 공개 DEM(90m)은 너무 거칠어서 도로 경사가 안 나옵니다. 다운로드 후 격자 간격부터 확인하고 필요 시 수치지형도 등고선(TIN)으로 바꾸는 것을 검토해 주세요.
> 2. 송파·성남·하남 3개 지자체 데이터를 합칠 때 경계 도로·건물 중복과 빈틈이 잘 생기니, 도로를 별도 묶음으로 두고 `1㎡ 미만/중복/단지 경계선`을 걸러 주시면 큰 도움이 됩니다.
> 3. `EPSG:5186` 좌표를 원점 `(0, 0)`으로 평행이동해 주시고, 건물 이름에 `bldg_고유번호`와 높이 추정 여부를 남겨 주시면 추후 뼈대를 다시 받아도 사진·디테일을 그대로 이어 붙일 수 있습니다.

---

## 5. 멀티 플랫폼 전략: RTX 3050 (4GB) PC + 웹·모바일 동시 구동 로드맵

현재 `README.md`의 확정 목표는 **Blender 렌더 → Unreal Engine 실시간(RTX 3050 / RTX 4060)**입니다. 여기에 더해 **별도 재제작이나 클라우드 GPU 비용 폭탄 없이** 스마트폰과 웹 브라우저에서도 위례를 열어 볼 수 있도록, **단일 진실 공급원(Single Source of Truth)** 기반의 4갈래 출력 아키텍처를 권고안으로 제안합니다.

```mermaid
flowchart TD
    A["원천 자료 (GIS건물통합정보, 수치지형도 TIN DEM, OSM, 직접 촬영 사진, Poly Haven CC0)"] --> B["전처리 및 뼈대 (QGIS, EPSG:5186 -> 원점 0,0,0, bldg_고유번호)"]
    B --> C["Blender 단일 원본 (Single Source of Truth: .blend, 모듈러 킷, 트림 시트, De-lighting 텍스처)"]

    C --> D["갈래 1: Blender 고품질 렌더 (정지 사진 및 짧은 영상, 준실사 중간 결과물)"]
    C --> E["갈래 2: Unreal Engine 5 PC (RTX 3050 4GB 최적화, 전통 LOD + HISM, 구운 조명)"]
    C --> F["갈래 3: glTF-Transform 자동 압축 파이프라인 (Meshopt/Draco + KTX2/Basis Universal)"]
    C --> G["갈래 4: 핵심 명소 3DGS 캡처 (사진 또는 Blender 다각도 렌더 -> .spz 압축)"]

    F --> H["OGC 3D Tiles 변환 (tileset.json, 200~250m 칸 단위 계층 타일)"]
    H --> I["정적 웹 호스팅 (GitHub Pages, Cloudflare Pages, Vercel - 서버비 0원)"]
    I --> J["Three.js + NASA AMMOS 3DTilesRendererJS (PC 및 모바일 웹 전체 구역 탐색)"]

    G --> K["핵심 포토 스팟 3~5곳 (중앙광장, 휴먼링, 트램역 - 모바일 100만~200만 스플랫 이하)"]
    K --> J

    E --> L["최종 목표: PC 직접 돌아다니는 위례 (1080p 30fps+, VRAM 3.5GB 이하)"]
```

### 갈래별 핵심 역할과 구현 포인트

1. **Blender 단일 원본 (Single Source of Truth)**
   - 실시간용·웹용을 처음부터 따로 만들지 않습니다. 모든 고품질 형상, `bldg_고유번호`, UV, De-lighting된 Base Color, 구운 Normal Map/AO Map을 `.blend` 원본에 보관하고, **모든 내보내기와 품질 낮추기는 사본에서만** 수행합니다.
2. **갈래 1 — Blender 고품질 렌더 (중간 결과물)**
   - 정해 둔 시간대(이른 아침, 해 질 녘, 비 온 뒤 등)에 맞춰 1920×1080 기준 사진을 렌더링해 실제 사진과 나란히 비교하고("멈추는 기준"), 완성 영상과 스틸 컷을 남깁니다.
3. **갈래 2 — Unreal Engine 5 PC (RTX 3050 4GB VRAM 생존 세팅)**
   - `.glb`(정적 건물 기본) / `.fbx`(특수 콜리전 `UCX_` 필요 시)로 반입 후 **Normal Map `Flip Green Channel`** 육안 점검.
   - **Nanite / Lumen / VSM Off**, **전통적 LOD(2~3단계) + HISM**, `r.Streaming.PoolSize=2048`, HLOD 아틀라스 `2048` 이하, **Bake What You See**(소수 칸 분리) 또는 CPU Lightmass 폴백으로 **30~45 FPS** 확보.
4. **갈래 3 — 정적 웹·모바일 뷰어 (Three.js + `3DTilesRendererJS` + OGC 3D Tiles + glTF/KTX2)**
   - **변환 흐름:** Blender 사본 `.glb` → **`glTF-Transform`** 자동 스크립트로 **Meshopt 또는 Draco**(형상 압축) + **KTX2 / Basis Universal (`ETC1S`/`UASTC`)**(GPU 압축 텍스처) 적용 → **OGC 3D Tiles(`tileset.json`)** 구조로 칸 단위 타일링.
   - **배포:** **GitHub Pages, Cloudflare Pages, Vercel** 같은 정적 파일 호스팅에 올려 **서버비 사실상 0원**, 동시 접속자 수 제한 없음, 영상 지연 0 달성.
   - **시각 품질 보강:** 고층 창문은 `three-fenestra` + `InstancedMesh` + `roomSeed` 기반 가짜 실내 깊이감(4×4 아틀라스)을 쓰되, 먼 거리에서는 단순 틴트 재질로 전환해 모바일 GPU 부하(Overdraw, 같은 픽셀을 여러 번 칠해 느려지는 현상)를 줄입니다.
5. **갈래 4 — 핵심 명소 3D Gaussian Splatting (`.spz`) 하이브리드 포털**
   - 6.76㎢ 전체를 3DGS로 덮으면 용량·발열·충돌 미지원 문제가 커집니다. 대신 전체 지도는 갈래 3으로 가볍게 탐색하고, **"위례중앙광장", "휴먼링 산책로", "트램역" 같은 대표 포토 스팟 3~5곳**만 `10~30MB` 수준 `.spz` 파일로 압축해 **포털 버튼 클릭 시 실사 시점 체험**으로 연결합니다.
   - 모바일 브라우저에서 30~60fps를 지키기 위해 스팟당 **100만~200만 스플랫(Splats) 이하**로 엄격히 제한합니다.

### iOS Safari (모바일 웹) 메모리 생존 전략

애플 iOS Safari는 탭 하나가 메모리를 일정 수준 이상 쓰면 **WebKit Jetsam**이 예고 없이 탭을 강제 새로고침·종료합니다. 아래 5가지 규칙은 모바일 구동 시 선택이 아니라 **필수 생존 수칙**입니다.

- **KTX2 / Basis Universal 압축 강제:** 일반 JPG/PNG 파일은 디스크 용량이 작아도 GPU 메모리에 올라갈 때 압축이 풀려 **2K 이미지 1장당 16~22MB VRAM**을 먹습니다. KTX2로 바꿔 GPU 내부에서도 압축 상태를 유지해야 합니다.
- **화면 밖 타일 즉시 해제(`dispose()`):** 시야에서 벗어나거나 멀어진 타일은 `geometry.dispose()`, `material.dispose()`, `texture.dispose()`를 호출해 즉시 메모리를 반납하고, `3DTilesRendererJS`의 `LRUCache`(최근에 쓴 타일 보관 한도)를 보수적으로 제한합니다.
- **해상도 배율(`pixelRatio`) 제한:** `renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2))`를 적용하고, 저사양·구형 기기는 `1`로 낮춰 발열과 픽셀 계산량을 절감합니다.
- **모바일 SSE 임계치 완화:** PC보다 Screen-Space Error(화면 오차 허용치)를 느슨하게 잡아 한 단계 낮은 LOD 타일을 우선 표시합니다.
- **실시간 텍스처 메모리 감시:** 개발 중 `renderer.info.memory.textures` 수치를 상시 추적해 **모바일 총합 200~300MB 이하**를 유지합니다.

---

## 6. 첫 시험 상가(Pilot) 착수 전 실행 체크리스트

"22번 구역(위례중앙광장·중앙타워) 내 3~5층 네모반듯한 상가 1동과 그 앞 거리"를 권고안 기준 첫 시험 대상으로 가정한 실행 점검표입니다.

### A. 친구분(뼈대 담당) 사전 협의 · 확인 체크리스트

- [ ] **공개 DEM 해상도 확인:** 국토지리정보원 공개 DEM 실제 격자 간격(90m 예상)을 내려받아 확인하고, 도로 경사가 부족할 경우 **1:1,000 / 1:5,000 수치지형도 등고선·표고점 → QGIS TIN DEM** 전환 여부 협의
- [ ] **3개 지자체 경계 점검:** 송파구·성남시(수정구)·하남시 경계 구간에서 건물·도로 중복, 빈틈, 좌표 어긋남(위상 오류) 여부 확인
- [ ] **경계 도로 분리 & 전처리 정제:** 도로를 독립 묶음(레이어)으로 둘지 결정하고, 한글 인코딩(CP949/UTF-8), `1㎡ 미만`·빈 도형·중복·단지 경계선 제거 적용
- [ ] **원점 좌표 확정 및 문서화:** 전체 프로젝트 공용 원점 1곳을 `(0, 0, 0)`으로 평행이동(Local Origin Shift)하고, 실제 EPSG:5186 X/Y/Z 좌표를 `README.md`에 기록
- [ ] **단위·축·식별자 규격 합의:** Blender `1단위 = 1m`, Z-Up, `+Y 북쪽` 기준, 건물 오브젝트 이름 `bldg_고유번호`, 구역/학교 번호, 높이 추정 여부(5단계 보간 결과) 플래그 포함 여부 확인
- [ ] **경사지 들뜸 방지 기준:** 건물 바닥 피벗 배치 및 지형 최솟값(`base`) 기준 지하 기초 연장(Skirt/Foundation) 방식 협의
- [ ] **인계 파일 검증:** 원본 `.blend`와 전달용 `.glb` 저장 후 ① `bldg_고유번호` 유지 ② 높이 누락·이상치 없음 ③ 실제 거리·북쪽 방향 일치 확인

### B. 나(촬영 · Blender · Unreal · 웹 검증) 실행 체크리스트

- [ ] **촬영 준비 및 개인정보 보호:** 흐린 날(Overcast) 일정 확인, **CPL(원형 편광) 필터** 준비, 출입문 크기 실측 줄자 챙김, 촬영 앱 0.1 파일명 규칙(`구역-건물-면-순서`) 점검 및 현장 GPS·나침반 시험
- [ ] **개인정보 비식별화:** 공개 저장소·공유 폴더에 올리기 전 **얼굴·차 번호판 가리기 + EXIF(위치 정보) 삭제** 확인
- [ ] **De-lighting 및 재질 표준 확정:** 시험 상가 1층 외벽 사진에 **Agisoft De-Lighter**(또는 Krita/GIMP) 적용 시험, 초기 **텍셀 밀도**(예: `5.12 px/cm`), `2m/4m` 모듈러 격자 및 **트림 시트** 레이아웃 초안 확정
- [ ] **Blender 원본·내보내기 점검:** `1m` 단위 유지 + `Ctrl + A > All Transforms` 적용, 절차적 재질 텍스처 베이킹 완료, 상가 1동 작업 소요 시간 기록(1년 일정 재산정 기준)
- [ ] **Unreal Engine 4GB VRAM 검증:** `.glb` 임포트 후 벽돌·창틀에서 **Normal Map `Flip Green Channel` 육안 검증**, `Nanite`/`Lumen`/`VSM` Off, `r.Streaming.PoolSize=2048` 설정, `Bake What You See` 및 World Partition 구운 조명 유지 여부(UE 5.8.1 이슈 포함) 테스트, RTX 3050에서 `1080p 30fps+` 및 VRAM `3.5GB 이하` 확인
- [ ] **웹·모바일 파이프라인 검증(확장 시험):** 같은 상가 1동 `.glb` 사본을 `glTF-Transform`(Meshopt + KTX2)으로 변환해 Three.js에서 띄워 보고, 실제 스마트폰(특히 iOS Safari)에서 `dispose()`·`pixelRatio`·텍스처 메모리(`200~300MB 이하`) 확인
- [ ] **협업·보안 환경 점검:** `.blend` 동시 수정 금지 규칙 및 클라우드 백업 경로 확인, Blender MCP / Unreal MCP 사용 시 **로컬 격리 환경** 유지(원격/LAN 포트 개방 금지) 및 AI 생성 메시 수동 토폴로지 점검

---

## 7. 참고 키워드 및 주요 출처 정리

향후 추가 조사나 팀원 공유 시 바로 찾아볼 수 있도록 공식 도메인·도구명·검색 키워드 중심으로 정리했습니다.

### 공공 GIS · 지형 · 지도 자료
- **국토교통부 GIS건물통합정보 / 공공데이터포털:** `data.go.kr` (공공누리 제1유형, 출처 표시 필수)
- **국토지리정보원 공개 DEM 및 수치지형도 / 국토정보플랫폼:** `data.go.kr`, `map.ngii.go.kr` (공개 DEM 90m 격자 vs 공개제한 5m·1m DEM, 1:1,000·1:5,000 수치지형도 등고선)
- **VWorld (브이월드 3D 건물모델 CityGML/OBJ):** `vworld.kr`
- **Overture Maps / OpenStreetMap / BBBike Extracts:** `overturemaps.org`, `openstreetmap.org`, `download.bbbike.org` (ODbL, 출처 표시 및 동일 조건 공유)
- **AWS Terrain Tiles (Terrarium):** `registry.opendata.aws` (광역 지형 높이 비교 참고)
- **QGIS:** `qgis.org` (좌표계 변환 `EPSG:5186`, Local Origin Shift, 등고선 TIN DEM 생성)

### 3D 제작 · 사진 보정 · 재질 · 오픈소스 사례
- **Poly Haven (CC0 무료 재질·HDRI):** `polyhaven.com`
- **Agisoft De-Lighter:** `agisoft.com` (무료 단독 실행 탈조명 도구)
- **Krita / GIMP:** `krita.org`, `gimp.org` (무료 평면 사진 보정)
- **Blender & glTF 표준:** `blender.org`, `khronos.org/gltf`
- **seoul-flight 참고 기반 오픈소스:** `three-geospatial` (MIT), `Procedural Tokyo` (MIT), `earcut`
- **협업 VCS 대안:** Diversion (`diversion.dev`), Perforce Helix Core (`perforce.com`), Anchorpoint (`anchorpoint.app`), Unity Version Control (`unity.com`), Git LFS 문서 (`docs.github.com`)

### Unreal Engine · 웹 3D · 모바일 · 3DGS 도구 및 문서
- **Unreal Engine 공식 문서 & 포럼:** `dev.epicgames.com`, `forums.unrealengine.com` (World Partition, HLOD, HISM, Lightmass, `r.Streaming.PoolSize`, UE 5.8.1 World Partition 구운 조명 이슈)
- **Three.js / NASA AMMOS `3DTilesRendererJS`:** `threejs.org`, `github.com/NASA-AMMOS/3DTilesRendererJS`
- **OGC 3D Tiles 표준:** `ogc.org`
- **glTF-Transform / Basis Universal (KTX2) / Meshopt / Draco:** `gltf-transform.dev`, `github.com/BinomialLLC/basis_universal`, `meshoptimizer.org`, `google.github.io/draco`
- **Interior Mapping (웹):** `three-fenestra`
- **3D Gaussian Splatting (`.spz`):** Niantic `spz` 압축 포맷, Spark 웹 뷰어 관련 문서

### 심화 검색 추천 키워드
- `QGIS 수치지형도 등고선 TIN DEM EPSG:5186 원점 이동`
- `Agisoft De-Lighter albedo workflow overcast CPL filter`
- `Unreal Engine Interior Mapping Texture2D Array HISM Per-Instance Custom Data`
- `Blender glTF Unreal Normal Map Flip Green Channel MikkTSpace`
- `UE5 4GB VRAM World Partition r.Streaming.PoolSize Bake What You See CPU Lightmass`
- `Modular Kit Trim Sheet Texel Density 5.12 px/cm urban environment`
- `3DTilesRendererJS KTX2 Basis Universal iOS Safari Jetsam LRUCache dispose`
- `3D Gaussian Splatting spz mobile web splat budget`
