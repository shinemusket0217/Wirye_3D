import test from 'node:test';
import assert from 'node:assert/strict';
import { to5186, distance, offset, turn, dirLabel, parseOrigin } from '../app/src/main/assets/www/geo.js';

test('EPSG:5186 기준값', () => {
  // pyproj 3.x 결과와 비교
  const ref = [
    [37.4785, 127.142, 212560.0157, 542127.3768],
    [37.46, 127.16, 214155.6195, 540076.6783],
    [37.5, 127.12, 210611.0553, 544510.8880],
    [35.1, 129.0, 382366.5923, 280019.6530],
  ];
  for (const [lat, lon, e, n] of ref) {
    const p = to5186(lat, lon);
    assert.ok(Math.hypot(p.e - e, p.n - n) < 0.005, `${lat},${lon}: ${p.e},${p.n} / ${e},${n}`);
  }
  const o = to5186(38, 127);
  assert.ok(Math.abs(o.e - 200000) < 1e-6 && Math.abs(o.n - 600000) < 1e-6);
});
test('방향', () => {
  assert.equal(turn(350, 10), 20);
  assert.equal(turn(10, 350), -20);
  assert.equal(dirLabel(45), '북동');
  assert.equal(dirLabel(52), '북동52도');
  const a = { lat: 37.4785, lon: 127.142 };
  assert.ok(Math.abs(distance(a, offset(a, 60, 100)) - 100) < 0.2);
});
test('기준점 입력', () => {
  assert.ok(parseOrigin('37.4785', '127.142').e > 212000);
  assert.deepEqual(parseOrigin('212500', '542100'), { e: 212500, n: 542100 });
  assert.equal(parseOrigin('', '127'), null);
  assert.equal(parseOrigin('0', '0'), null);
});
