# 위례 작업 구역

위례를 큰길 기준으로 나눈 작업·촬영 구역 34개(1~34)와 학교 18곳(학1~학18)입니다. 구역 번호와 이름은 이 프로젝트에서 붙인 것이고, 아직 초안입니다.

![위례 구역 지도](위례_덩어리_지도.png)

| 파일 | 내용 |
|---|---|
| `위례_덩어리_지도.png` | 구역과 학교를 선으로 나눈 지도 |
| `위례_덩어리_경계.geojson` | 구역 34개의 경계 |
| `위례_덩어리_목록.csv` | 구역별 면적, 아파트 동 수, 상가 수 등 |
| `위례_학교_경계.geojson` | 학교 18곳의 부지 경계 |
| `위례_학교_목록.csv` | 학교별 부지 면적, 건물 수, 층수 |

## 쓸 때 주의할 점

- 경계 파일의 좌표계는 WGS84(EPSG:4326, 경도·위도)입니다. 뼈대에 맞춰 쓰려면 뼈대와 같은 좌표계로 변환해야 합니다.
- **바깥 경계는 법정 경계가 아닙니다.** 위례선 노선도에 색칠된 지구를 좌표에 맞춰 옮긴 것이며, 면적은 약 6.70㎢입니다(고시 면적 약 6.76㎢).
- 상가는 점포 수가 아니라 건물 수입니다. 용도가 적히지 않은 건물이 115동 있어 실제로는 더 많을 수 있습니다.
- 공사 중이거나 최근에 지은 건물은 빠졌을 수 있습니다. 산빛초(학1)는 건물 자료가 없고, 위례솔초(학3)는 본관이 빠져 있습니다.

## 출처와 이용 조건

© OpenStreetMap contributors, Overture Maps Foundation

- 건물, 도로, 단지 자료: [Overture Maps](https://overturemaps.org) 2026-12-16.0 (OpenStreetMap 자료 포함, 2026-12-29에 받음)
- 바깥 경계 참고: [서울시 위례선 노선도](https://mediahub.seoul.go.kr/uploads/mediahub/2022/07/KNjCtoioUzCIYrgrRDtzMMlviEPcVyLU.jpg)

이 폴더의 경계와 목록 데이터는 [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/)로 제공합니다. 원본 자료가 ODbL이기 때문입니다. 자료나 지도를 다른 곳에 공개할 때는 위 출처를 함께 표시하고, 고친 데이터를 공개할 때도 같은 조건으로 제공해야 합니다. 자세한 내용은 [OpenStreetMap 저작권 안내](https://www.openstreetmap.org/copyright)와 [Overture 출처 표시 안내](https://docs.overturemaps.org/attribution/)를 참고하세요.
