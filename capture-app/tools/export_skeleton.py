"""뼈대 .blend에서 대상 건물 주변만 잘라 촬영 앱용 .glb로 내보냅니다.

원본 .blend는 읽기만 하고 저장하지 않습니다. PC 안에서만 돌립니다.

  blender -b 뼈대.blend --python export_skeleton.py -- --out 뼈대_중앙타워.glb \
      --lat 37.47336 --lon 127.14271 --radius 350 --target 중앙타워
"""
import argparse
import math
import os
import sys

import bpy
import numpy as np

DEFAULT_ORIGIN = (212560.0, 541470.0)  # 연습 뼈대의 임시 원점 (EPSG:5186)


def to5186(lat, lon):
    a, f = 6378137.0, 1 / 298.257222101
    e2 = f * (2 - f)
    ep2 = e2 / (1 - e2)

    def arc(p):
        return a * ((1 - e2 / 4 - 3 * e2**2 / 64 - 5 * e2**3 / 256) * p
                    - (3 * e2 / 8 + 3 * e2**2 / 32 + 45 * e2**3 / 1024) * math.sin(2 * p)
                    + (15 * e2**2 / 256 + 45 * e2**3 / 1024) * math.sin(4 * p)
                    - 35 * e2**3 / 3072 * math.sin(6 * p))
    p = math.radians(lat)
    s, c, t = math.sin(p), math.cos(p), math.tan(p)**2
    n, k = a / math.sqrt(1 - e2 * s * s), ep2 * c * c
    x = math.radians(lon - 127) * c
    return (200000 + n * (x + (1 - t + k) * x**3 / 6 + (5 - 18 * t + t * t + 72 * k - 58 * ep2) * x**5 / 120),
            600000 + arc(p) - arc(math.radians(38))
            + n * math.tan(p) * (x * x / 2 + (5 - t + 9 * k + 4 * k * k) * x**4 / 24))


def triangles(obj, graph):
    """화면에 보이는 모양을 월드 좌표 삼각형으로 꺼냅니다."""
    ev = obj.evaluated_get(graph)
    me = ev.to_mesh()
    try:
        me.calc_loop_triangles()
        v = np.empty(len(me.vertices) * 3, np.float32)
        me.vertices.foreach_get('co', v)
        t = np.empty(len(me.loop_triangles) * 3, np.int32)
        me.loop_triangles.foreach_get('vertices', t)
    finally:
        ev.to_mesh_clear()
    m = np.array(obj.matrix_world, np.float64)
    return v.reshape(-1, 3) @ m[:3, :3].T + m[:3, 3], t.reshape(-1, 3)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True)
    ap.add_argument('--lat', type=float, required=True)
    ap.add_argument('--lon', type=float, required=True)
    ap.add_argument('--radius', type=float, default=350)
    ap.add_argument('--target', default='', help='색으로 강조할 오브젝트나 컬렉션 이름의 일부')
    args = ap.parse_args(sys.argv[sys.argv.index('--') + 1:])

    src = bpy.context.scene
    stored = src.get('원점_EPSG5186')
    origin = tuple(float(x) for x in stored)[:2] if stored is not None else DEFAULT_ORIGIN
    print(f"원점 EPSG:5186 {origin} ({'파일에 적힌 값' if stored is not None else '기본값'})")
    e, n = to5186(args.lat, args.lon)
    center = np.array([e - origin[0], n - origin[1]])

    out = bpy.data.scenes.new('촬영앱')
    out['wirye_origin_e'], out['wirye_origin_n'] = origin
    graph = bpy.context.evaluated_depsgraph_get()
    rest_v, rest_t, base, count, targets, buildings = [], [], 0, 0, 0, 0

    def add(name, v, t, target=False):
        me = bpy.data.meshes.new(name)
        me.from_pydata(v.tolist(), [], t.tolist())
        ob = bpy.data.objects.new(name, me)
        if target:
            ob['wirye_target'] = 1
        out.collection.objects.link(ob)

    for ob in list(src.objects):
        if ob.type != 'MESH' or not ob.visible_get():  # 숨긴 옛 상자는 뺍니다
            continue
        v, t = triangles(ob, graph)
        if not len(t):
            continue
        mid = (v[:, :2].min(0) + v[:, :2].max(0)) / 2
        size = (v[:, :2].max(0) - v[:, :2].min(0)).max()
        if size > args.radius:  # 땅이나 도로처럼 넓은 것은 범위 안의 면만 남깁니다
            far = np.hypot(*(v[t][:, :, :2].mean(1) - center).T)
            t = t[far <= args.radius]
        elif np.hypot(*(mid - center)) > args.radius:
            continue
        if not len(t):
            continue
        used, t = np.unique(t, return_inverse=True)
        v, t = v[used], t.reshape(-1, 3)
        count += len(t)
        # '구역22_위례중앙광장·중앙타워'처럼 구역 이름에 든 건물명은 강조 기준에서 뺍니다
        names = [ob.name] + [c.name for c in ob.users_collection if not c.name.startswith('구역')]
        target = bool(args.target) and any(args.target in x for x in names)
        if target or ob.name.startswith('bldg_'):
            add(ob.name, v, t, target)
            targets += target
            buildings += 1
        else:  # 땅, 도로, 나무 등은 하나로 합쳐 폰의 부담을 줄입니다
            rest_v.append(v)
            rest_t.append(t + base)
            base += len(v)
    if rest_v:
        add('주변', np.concatenate(rest_v), np.concatenate(rest_t))
    if not count:
        sys.exit('범위 안에 아무것도 없습니다. 위치와 원점을 확인하세요.')

    bpy.context.window.scene = out
    bpy.ops.export_scene.gltf(
        filepath=os.path.abspath(args.out), export_format='GLB', use_active_scene=True, export_extras=True,
        export_yup=True, export_materials='NONE', export_animations=False, export_draco_mesh_compression_enable=False)
    print(f'건물 {buildings}개(강조 {targets}개), 삼각형 {count:,}개, {os.path.getsize(args.out) / 1e6:.1f}MB')
    if args.target and not targets:
        print(f"주의: 이름에 '{args.target}'이 들어간 오브젝트가 없어 강조하지 못했습니다.")


main()
