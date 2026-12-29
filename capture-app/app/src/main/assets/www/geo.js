// 좌표와 방향 계산. 화면과 무관한 함수만 둡니다.
const D = Math.PI / 180;
const A = 6378137, F = 1 / 298.257222101, E2 = F * (2 - F), EP2 = E2 / (1 - E2);
const LAT0 = 38 * D, LON0 = 127 * D, FE = 200000, FN = 600000; // EPSG:5186

const arc = p => A * ((1 - E2 / 4 - 3 * E2 ** 2 / 64 - 5 * E2 ** 3 / 256) * p
  - (3 * E2 / 8 + 3 * E2 ** 2 / 32 + 45 * E2 ** 3 / 1024) * Math.sin(2 * p)
  + (15 * E2 ** 2 / 256 + 45 * E2 ** 3 / 1024) * Math.sin(4 * p)
  - (35 * E2 ** 3 / 3072) * Math.sin(6 * p));

/** 위경도 → EPSG:5186 (동쪽 e, 북쪽 n, 단위 m) */
export function to5186(lat, lon) {
  const p = lat * D, s = Math.sin(p), c = Math.cos(p), t = Math.tan(p) ** 2;
  const N = A / Math.sqrt(1 - E2 * s * s), C = EP2 * c * c, a = (lon * D - LON0) * c;
  return {
    e: FE + N * (a + (1 - t + C) * a ** 3 / 6 + (5 - 18 * t + t * t + 72 * C - 58 * EP2) * a ** 5 / 120),
    n: FN + arc(p) - arc(LAT0) + N * Math.tan(p) * (a * a / 2 + (5 - t + 9 * C + 4 * C * C) * a ** 4 / 24
      + (61 - 58 * t + t * t + 600 * C - 330 * EP2) * a ** 6 / 720),
  };
}

export function distance(a, b) {
  const x = (b.lon - a.lon) * D * Math.cos((a.lat + b.lat) / 2 * D), y = (b.lat - a.lat) * D;
  return Math.hypot(x, y) * 6371008.8;
}

/** 한 점에서 방위각 deg 방향으로 m미터 떨어진 점 */
export const offset = (p, deg, m) => ({
  lat: p.lat + m * Math.cos(deg * D) / 111195,
  lon: p.lon + m * Math.sin(deg * D) / (111195 * Math.cos(p.lat * D)),
});

export const norm = d => ((d % 360) + 360) % 360;
/** from에서 to까지 돌아야 할 각도. 양수면 오른쪽 */
export const turn = (from, to) => norm(to - from + 180) - 180;

export const COMPASS = ['북', '북동', '동', '남동', '남', '남서', '서', '북서'];
export const compass = d => COMPASS[Math.round(norm(d) / 45) % 8];
export const dirLabel = d => (d % 45 === 0 ? compass(d) : `${compass(d)}${Math.round(d)}도`);

/** 원점 입력 해석: 위경도 또는 EPSG:5186 */
export function parseOrigin(first, second) {
  const a = Number(first), b = Number(second);
  if (![a, b].every(Number.isFinite) || String(first).trim() === '' || String(second).trim() === '') return null;
  if (a >= 33 && a <= 39 && b >= 124 && b <= 132) return to5186(a, b);
  if (a > 50000 && a < 500000 && b > 100000 && b < 800000) return { e: a, n: b };
  return null;
}
