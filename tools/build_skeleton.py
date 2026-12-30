"""
위례 3D 뼈대 자동 생성 스크립트 (tools/build_skeleton.py)

입력 (data/raw/):
  - buildings/seoul/*.shp, buildings/gyeonggi/*.shp (국토교통부 GIS건물통합정보, EPSG:5186)
  - terrain/*/*.zip (국토지리정보원 1:1,000 수치지형도 SHP, EPSG:5186)
  - zones/위례_덩어리_경계.geojson, zones/위례_학교_경계.geojson (WGS84 -> EPSG:5186)

출력 (data/build/):
  - wirye_terrain.glb          : 위례 전체 1:1,000 등고선+표고점 기반 3D 지형 (5m 격자)
  - wirye_roads.glb            : 위례 전체 1:1,000 실제 도로 경계면 (별도 레이어, 지형 위 +0.25m)
  - wirye_buildings_all.glb    : 위례 34개 구역 전체 건물 뼈대 (구역별 노드 분리)
  - wirye_skeleton_all.glb     : 지형 + 도로 + 전체 건물 합본 (한 번에 미리보기용)
  - wirye_zone22_pilot.glb     : 22번 구역(위례중앙광장) 개별 건물(bldg_고유번호) + 도로 + 지형 시험판
  - wirye_buildings_meta.csv   : 건물 고유번호, 구역, 학교, 건물명, 동명, 용도, 높이, 추정 여부 표
  - terrain_grid.npz           : 지형 높이 격자 캐시

좌표계 규칙:
  - 원점 (0, 0, 0) = EPSG:5186 X=212886.83, Y=541907.05, Z=0.0 (해발고도 m 유지)
  - glTF 출력은 Khronos 표준 Y-Up (x=East, y=Up, z=-North) -> Blender/Unreal/Three.js 자동 정합
"""

import csv
import io
import json
import math
import pathlib
import time
import zipfile

import mapbox_earcut as earcut
import numpy as np
import shapefile
import trimesh
from pyproj import Transformer
from scipy.interpolate import LinearNDInterpolator, NearestNDInterpolator
from scipy.ndimage import gaussian_filter
from shapely.geometry import Point, Polygon, shape
from shapely.ops import unary_union
from shapely.prepared import prep
from shapely.strtree import STRtree

# ---------------------------------------------------------------------------
# 1. 프로젝트 원점 및 설정 (EPSG:5186, 단위: m)
# ---------------------------------------------------------------------------
ORIGIN_X = 212886.83
ORIGIN_Y = 541907.05
ORIGIN_Z = 0.0

TERRAIN_BUFFER_M = 200.0   # 위례 경계 바깥 여유 폭 (m)
TERRAIN_GRID_STEP = 5.0    # 지형 격자 간격 (m)
SKIRT_DEPTH_M = 2.5        # 경사지 들뜸 방지용 지하 기초 깊이 (m)

OUT_DIR = pathlib.Path("data/build")
OUT_DIR.mkdir(parents=True, exist_ok=True)


def to_gltf_xyz(east: np.ndarray, north: np.ndarray, up: np.ndarray) -> np.ndarray:
    """EPSG:5186 로컬 좌표(East, North, Up)를 glTF 표준(X=East, Y=Up, Z=-North)으로 변환."""
    return np.column_stack((east, up, -north))


# ---------------------------------------------------------------------------
# 2. 구역(34개) 및 학교(18곳) 경계 불러오기 (WGS84 -> EPSG:5186)
# ---------------------------------------------------------------------------
def load_zones():
    transformer = Transformer.from_crs("EPSG:4326", "EPSG:5186", always_xy=True)

    def transform_geom(geom_dict):
        g = shape(geom_dict)
        if g.geom_type == "Polygon":
            ext = [transformer.transform(x, y) for x, y in g.exterior.coords]
            ints = [[transformer.transform(x, y) for x, y in r.coords] for r in g.interiors]
            return Polygon(ext, ints)
        elif g.geom_type == "MultiPolygon":
            polys = []
            for p in g.geoms:
                ext = [transformer.transform(x, y) for x, y in p.exterior.coords]
                ints = [[transformer.transform(x, y) for x, y in r.coords] for r in p.interiors]
                polys.append(Polygon(ext, ints))
            return unary_union(polys)
        return g

    zones = []
    with open("zones/위례_덩어리_경계.geojson", encoding="utf-8") as f:
        for feat in json.load(f)["features"]:
            poly = transform_geom(feat["geometry"])
            props = feat["properties"]
            zones.append({
                "id": int(props["번호"]),
                "name": props.get("이름", ""),
                "poly": poly,
                "prep": prep(poly),
            })

    schools = []
    with open("zones/위례_학교_경계.geojson", encoding="utf-8") as f:
        for feat in json.load(f)["features"]:
            poly = transform_geom(feat["geometry"])
            props = feat["properties"]
            sid = props.get("번호") or props.get("id") or ""
            sname = props.get("이름") or props.get("학교명") or ""
            schools.append({
                "id": str(sid),
                "name": str(sname),
                "poly": poly,
                "prep": prep(poly),
            })

    wirye_union = unary_union([z["poly"] for z in zones]).buffer(15.0)
    minx, miny, maxx, maxy = wirye_union.bounds
    return zones, schools, prep(wirye_union), (minx, miny, maxx, maxy)


# ---------------------------------------------------------------------------
# 3. 1:1,000 수치지형도 등고선(F001) + 표고점(F002) -> 5m 격자 지형 생성
# ---------------------------------------------------------------------------
def build_terrain(bounds):
    t0 = time.time()
    minx, miny, maxx, maxy = bounds
    b_minx, b_miny = minx - TERRAIN_BUFFER_M, miny - TERRAIN_BUFFER_M
    b_maxx, b_maxy = maxx + TERRAIN_BUFFER_M, maxy + TERRAIN_BUFFER_M

    all_zips = sorted(pathlib.Path("data/raw/terrain").rglob("*.zip"))
    # 최상위 원본 압축파일(songpa_1000.zip 등)은 제외하고 하위 폴더 도엽 zip만 사용
    tile_zips = [p for p in all_zips if p.parent != pathlib.Path("data/raw/terrain")]

    pts_x, pts_y, pts_z = [], [], []
    topo_bldgs = []   # (geom, floors, name, label, purpose, kind)
    road_polys = []   # 1:1,000 실제 도로 경계면 (N1A_A0010000)
    matched_tiles = 0

    for zp in tile_zips:
        with zipfile.ZipFile(zp, "r") as zf:
            names = set(zf.namelist())
            # 빠른 경계 검사를 위해 F001 또는 A001 헤더 bbox 확인
            check_layer = None
            for cand in ("N1L_F0010000.shp", "N1P_F0020000.shp", "N1A_A0010000.shp"):
                if cand in names:
                    check_layer = cand
                    break
            if not check_layer:
                continue

            sf_check = shapefile.Reader(shp=io.BytesIO(zf.read(check_layer)))
            bx0, by0, bx1, by1 = sf_check.bbox
            if bx1 < b_minx or bx0 > b_maxx or by1 < b_miny or by0 > b_maxy:
                continue

            matched_tiles += 1

            # 0) 1:1,000 건물 레이어 (N1A_B0010000) — 층수·명칭 보완 및 누락 건물 채우기용
            if "N1A_B0010000.shp" in names and "N1A_B0010000.dbf" in names:
                sf_b = shapefile.Reader(
                    shp=io.BytesIO(zf.read("N1A_B0010000.shp")),
                    dbf=io.BytesIO(zf.read("N1A_B0010000.dbf")),
                    encoding="cp949",
                )
                bfnames = [f[0] for f in sf_b.fields[1:]]
                for sr in sf_b.iterShapeRecords():
                    if not sr.shape.points:
                        continue
                    rec = dict(zip(bfnames, sr.record))
                    flr = int(rec.get("층수") or 0)
                    bname = str(rec.get("명칭") or "").strip()
                    blabel = str(rec.get("주기") or "").strip()
                    bpurp = str(rec.get("용도") or "").strip()
                    bkind = str(rec.get("종류") or "").strip()
                    ufid = str(rec.get("UFID") or "").strip()
                    try:
                        g = shape(sr.shape.__geo_interface__)
                        if not g.is_valid:
                            g = g.buffer(0)
                        if not g.is_empty and g.area >= 4.0:
                            topo_bldgs.append((g, flr, bname, blabel, bpurp, bkind, ufid))
                    except Exception:
                        pass

            # 0-2) 1:1,000 도로 경계면 (N1A_A0010000)
            if "N1A_A0010000.shp" in names:
                sf_r = shapefile.Reader(shp=io.BytesIO(zf.read("N1A_A0010000.shp")))
                for shp in sf_r.iterShapes():
                    if not shp.points or shp.shapeType not in (5, 15, 25):
                        continue
                    rx0, ry0, rx1, ry1 = shp.bbox
                    if rx1 < minx or rx0 > maxx or ry1 < miny or ry0 > maxy:
                        continue
                    try:
                        g = shape(shp.__geo_interface__)
                        if not g.is_valid:
                            g = g.buffer(0)
                        if not g.is_empty and g.area >= 2.0:
                            g = g.simplify(0.4, preserve_topology=True)
                            if g.geom_type == "Polygon":
                                road_polys.append(g)
                            elif g.geom_type == "MultiPolygon":
                                road_polys.extend([p for p in g.geoms if p.area >= 2.0])
                    except Exception:
                        pass

            # 1) 등고선 (N1L_F0010000)
            if "N1L_F0010000.shp" in names and "N1L_F0010000.dbf" in names:
                sf = shapefile.Reader(
                    shp=io.BytesIO(zf.read("N1L_F0010000.shp")),
                    dbf=io.BytesIO(zf.read("N1L_F0010000.dbf")),
                    encoding="cp949",
                )
                fnames = [f[0] for f in sf.fields[1:]]
                z_idx = fnames.index("등고수치") if "등고수치" in fnames else 1
                for sr in sf.iterShapeRecords():
                    val = sr.record[z_idx]
                    if val is None or val <= 0 or val > 500:
                        continue
                    pts = sr.shape.points
                    # 너무 촘촘한 정점은 2개씩 건너뛰어 보간 속도 최적화
                    step = 2 if len(pts) > 20 else 1
                    for px, py in pts[::step]:
                        if b_minx <= px <= b_maxx and b_miny <= py <= b_maxy:
                            pts_x.append(px)
                            pts_y.append(py)
                            pts_z.append(float(val))

            # 2) 표고점 (N1P_F0020000)
            if "N1P_F0020000.shp" in names and "N1P_F0020000.dbf" in names:
                sf = shapefile.Reader(
                    shp=io.BytesIO(zf.read("N1P_F0020000.shp")),
                    dbf=io.BytesIO(zf.read("N1P_F0020000.dbf")),
                    encoding="cp949",
                )
                fnames = [f[0] for f in sf.fields[1:]]
                z_idx = fnames.index("수치") if "수치" in fnames else 0
                for sr in sf.iterShapeRecords():
                    val = sr.record[z_idx]
                    if val is None or val <= 0 or val > 500 or not sr.shape.points:
                        continue
                    px, py = sr.shape.points[0]
                    if b_minx <= px <= b_maxx and b_miny <= py <= b_maxy:
                        pts_x.append(px)
                        pts_y.append(py)
                        pts_z.append(float(val))

    print(f"[지형] 위례 영역 매칭 도엽: {matched_tiles}/{len(tile_zips)}개, 수집 높이점: {len(pts_z):,}개 ({time.time()-t0:.1f}s)")

    # 중복 좌표 제거 (0.5m 단위 그리드 평균)
    arr_x = np.asarray(pts_x, dtype=np.float64)
    arr_y = np.asarray(pts_y, dtype=np.float64)
    arr_z = np.asarray(pts_z, dtype=np.float64)
    keys = np.round(arr_x * 2).astype(np.int64) * 10_000_000 + np.round(arr_y * 2).astype(np.int64)
    _, uniq_idx = np.unique(keys, return_index=True)
    arr_x, arr_y, arr_z = arr_x[uniq_idx], arr_y[uniq_idx], arr_z[uniq_idx]
    print(f"[지형] 중복 제거 후 높이점: {len(arr_z):,}개 (해발고도 {arr_z.min():.1f}m ~ {arr_z.max():.1f}m)")

    # 5m 정규 격자 보간 (Linear + 가장자리 Nearest 채움)
    gx = np.arange(b_minx, b_maxx + TERRAIN_GRID_STEP, TERRAIN_GRID_STEP)
    gy = np.arange(b_miny, b_maxy + TERRAIN_GRID_STEP, TERRAIN_GRID_STEP)
    XX, YY = np.meshgrid(gx, gy)  # shape (ny, nx)

    pts_2d = np.column_stack((arr_x, arr_y))
    lin = LinearNDInterpolator(pts_2d, arr_z)
    ZZ = lin(XX, YY)
    nan_mask = np.isnan(ZZ)
    if np.any(nan_mask):
        near = NearestNDInterpolator(pts_2d, arr_z)
        ZZ[nan_mask] = near(XX[nan_mask], YY[nan_mask])
        # 도엽 빈 경계에서 수직 절벽이 생기지 않도록 NaN 영역을 부드럽게 확산(Laplacian smoothing)
        for _ in range(80):
            padded = np.pad(ZZ, 1, mode="edge")
            avg = 0.25 * (padded[:-2, 1:-1] + padded[2:, 1:-1] + padded[1:-1, :-2] + padded[1:-1, 2:])
            ZZ[nan_mask] = avg[nan_mask]
    # 도엽 경계 미세 단차 제거를 위한 가벼운 가우시안 스무딩 (sigma=1.5 = 7.5m 반경)
    ZZ = gaussian_filter(ZZ, sigma=1.5)

    np.savez_compressed(
        OUT_DIR / "terrain_grid.npz",
        gx=gx, gy=gy, ZZ=ZZ.astype(np.float32),
        origin_x=ORIGIN_X, origin_y=ORIGIN_Y, origin_z=ORIGIN_Z,
    )

    # 지형 3D 메시 생성
    ny, nx = ZZ.shape
    verts = to_gltf_xyz(
        (XX - ORIGIN_X).ravel(),
        (YY - ORIGIN_Y).ravel(),
        (ZZ - ORIGIN_Z).ravel(),
    ).astype(np.float32)

    idx = np.arange(ny * nx, dtype=np.int32).reshape(ny, nx)
    v00 = idx[:-1, :-1].ravel()
    v10 = idx[:-1, 1:].ravel()
    v01 = idx[1:, :-1].ravel()
    v11 = idx[1:, 1:].ravel()
    # glTF Y-Up에서 위쪽(+Y)을 향하는 반시계(CCW) 삼각형 순서
    f1 = np.column_stack((v00, v10, v11))
    f2 = np.column_stack((v00, v11, v01))
    faces = np.vstack((f1, f2))

    terrain_mesh = trimesh.Trimesh(vertices=verts, faces=faces, process=False)
    terrain_mesh.visual = trimesh.visual.ColorVisuals(
        mesh=terrain_mesh,
        face_colors=np.tile(np.array([150, 165, 145, 255], dtype=np.uint8), (len(faces), 1)),
    )
    terrain_mesh.export(OUT_DIR / "wirye_terrain.glb")
    print(f"[지형] wirye_terrain.glb 저장 완료 ({nx}x{ny} 격자, 삼각형 {len(faces):,}개, 1:1000 건물참조 {len(topo_bldgs):,}건, 도로 {len(road_polys):,}면, {time.time()-t0:.1f}s)")
    return gx, gy, ZZ, terrain_mesh, topo_bldgs, road_polys


def build_roads_mesh(road_polys, gx, gy, ZZ, clip_bounds=None, z_offset=0.40):
    """1:1,000 도로 다각형을 지형 위에 얹은 3D 메시 생성."""
    vs, fs = [], []
    v_off = 0
    for poly in road_polys:
        if clip_bounds is not None:
            bx0, by0, bx1, by1 = poly.bounds
            if bx1 < clip_bounds[0] or bx0 > clip_bounds[2] or by1 < clip_bounds[1] or by0 > clip_bounds[3]:
                continue
        if not poly.exterior.is_ccw:
            ext = list(poly.exterior.coords)[:-1][::-1]
        else:
            ext = list(poly.exterior.coords)[:-1]
        if len(ext) < 3:
            continue
        rings = [ext]
        for hole in poly.interiors:
            h = list(hole.coords)[:-1]
            if len(h) >= 3:
                if hole.is_ccw:
                    h = h[::-1]
                rings.append(h)
        ring_ends, pts_2d = [], []
        for r in rings:
            pts_2d.extend(r)
            ring_ends.append(len(pts_2d))
        pts_2d = np.asarray(pts_2d, dtype=np.float64)
        try:
            tris = earcut.triangulate_float64(pts_2d, np.asarray(ring_ends, dtype=np.uint32))
        except Exception:
            continue
        if len(tris) < 3:
            continue
        g_zs = sample_ground_z(gx, gy, ZZ, pts_2d[:, 0], pts_2d[:, 1]) + z_offset
        v = to_gltf_xyz(pts_2d[:, 0] - ORIGIN_X, pts_2d[:, 1] - ORIGIN_Y, g_zs - ORIGIN_Z).astype(np.float32)
        f = tris.reshape(-1, 3).astype(np.int32) + v_off
        vs.append(v)
        fs.append(f)
        v_off += len(v)

    if not vs:
        return None
    m = trimesh.Trimesh(vertices=np.vstack(vs), faces=np.vstack(fs), process=False)
    m.visual = trimesh.visual.ColorVisuals(
        mesh=m,
        face_colors=np.tile(np.array([58, 63, 72, 255], dtype=np.uint8), (len(m.faces), 1)),
    )
    return m


def sample_ground_z(gx, gy, ZZ, xs, ys):
    """격자 지형에서 임의의 (x, y) 점들의 해발고도를 빠르게 이중선형 보간."""
    step = gx[1] - gx[0]
    fx = np.clip((xs - gx[0]) / step, 0, len(gx) - 1.0001)
    fy = np.clip((ys - gy[0]) / step, 0, len(gy) - 1.0001)
    ix = fx.astype(np.int32)
    iy = fy.astype(np.int32)
    dx = fx - ix
    dy = fy - iy
    z00 = ZZ[iy, ix]
    z10 = ZZ[iy, ix + 1]
    z01 = ZZ[iy + 1, ix]
    z11 = ZZ[iy + 1, ix + 1]
    return (z00 * (1 - dx) * (1 - dy) + z10 * dx * (1 - dy) +
            z01 * (1 - dx) * dy + z11 * dx * dy)


# ---------------------------------------------------------------------------
# 4. 건물 높이 5단계 결정 (seoul-flight 규칙 참고)
# ---------------------------------------------------------------------------
def estimate_height(rec, area_m2, topo_flr=0, topo_purp=""):
    a16 = float(rec.get("A16") or 0.0)   # 실제 높이(m)
    a26 = int(rec.get("A26") or 0)       # 지상층수
    a14 = float(rec.get("A14") or 0.0)   # 연면적(m²)
    purpose = str(rec.get("A9") or "") or topo_purp

    def floor_h(p):
        if "공동주택" in p or "아파트" in p:
            return 3.0
        if "교육" in p or "학교" in p or "판매" in p or "근린" in p or "상가" in p:
            return 3.7
        return 3.3

    # 1단계: 국토부 실측 높이 (A16)
    if 2.0 <= a16 <= 250.0:
        return a16, "A16_실측", False

    # 2단계: GIS건물통합정보 층수 × 용도별 층고
    if 1 <= a26 <= 80:
        return a26 * floor_h(purpose), "A26_층수추정", True

    # 3단계: 1:1,000 수치지형도 실제 층수 × 용도별 층고
    if 1 <= topo_flr <= 80:
        return topo_flr * floor_h(purpose), "수치지형도_층수", True

    # 4단계: 연면적 ÷ 바닥면적 역산 (이상치 제외)
    if a14 >= area_m2 * 0.8 and area_m2 > 5.0:
        est_floors = a14 / area_m2
        if 1.0 <= est_floors <= 60.0:
            return est_floors * 3.3, "A14_연면적역산", True

    # 5단계: 용도 기반 기본값
    if "공동주택" in purpose or "아파트" in purpose:
        return 18.0, "용도기본값", True
    if "단독주택" in purpose or "주택" in purpose:
        return 6.5, "용도기본값", True
    if "근린" in purpose or "상가" in purpose or "판매" in purpose:
        return 10.5, "용도기본값", True
    return 9.0, "전체기본값", True


# ---------------------------------------------------------------------------
# 5. 다각형 -> 3D 압출 메시 생성 (earcut + 경사지 지하 기초 연장)
# ---------------------------------------------------------------------------
def extrude_polygon(poly: Polygon, z_bottom: float, z_top: float):
    # 외곽선(CCW) 및 구멍(CW) 정리
    if not poly.exterior.is_ccw:
        ext = list(poly.exterior.coords)[:-1][::-1]
    else:
        ext = list(poly.exterior.coords)[:-1]
    if len(ext) < 3:
        return None

    rings = [ext]
    for hole in poly.interiors:
        h = list(hole.coords)[:-1]
        if len(h) >= 3:
            if hole.is_ccw:
                h = h[::-1]
            rings.append(h)

    # 2D 정점 배열 + earcut 지붕 삼각분할
    ring_ends = []
    pts_2d = []
    for r in rings:
        pts_2d.extend(r)
        ring_ends.append(len(pts_2d))
    pts_2d = np.asarray(pts_2d, dtype=np.float64)
    n = len(pts_2d)

    try:
        roof_tris = earcut.triangulate_float64(pts_2d, np.asarray(ring_ends, dtype=np.uint32))
    except Exception:
        return None
    if len(roof_tris) < 3:
        return None
    roof_faces = roof_tris.reshape(-1, 3).astype(np.int32)

    east = pts_2d[:, 0] - ORIGIN_X
    north = pts_2d[:, 1] - ORIGIN_Y

    # 지붕 정점 (0 .. n-1) + 바닥 정점 (n .. 2n-1)
    top_v = to_gltf_xyz(east, north, np.full(n, z_top - ORIGIN_Z))
    bot_v = to_gltf_xyz(east, north, np.full(n, z_bottom - ORIGIN_Z))
    verts = np.vstack((top_v, bot_v)).astype(np.float32)

    # 벽면 삼각형 (각 링의 변마다 2개)
    wall_faces = []
    offset = 0
    for r in rings:
        m = len(r)
        for i in range(m):
            i0 = offset + i
            i1 = offset + (i + 1) % m
            b0 = n + i0
            b1 = n + i1
            # glTF Y-Up 바깥쪽 법선 방향
            wall_faces.append((i0, b0, b1))
            wall_faces.append((i0, b1, i1))
        offset += m

    all_faces = np.vstack((roof_faces, np.asarray(wall_faces, dtype=np.int32)))
    return verts, all_faces


def build_buildings(zones, schools, wirye_prep, bounds, gx, gy, ZZ, terrain_mesh, topo_bldgs, road_polys):
    t0 = time.time()
    minx, miny, maxx, maxy = bounds
    shp_files = sorted(pathlib.Path("data/raw/buildings").rglob("*.shp"))
    print(f"[건물] SHP 파일 {len(shp_files)}개 스캔 시작...")

    # 1:1,000 건물 공간 인덱스 구축
    topo_geoms = [tb[0] for tb in topo_bldgs]
    topo_tree = STRtree(topo_geoms) if topo_geoms else None
    topo_matched_cnt = 0
    existing_geoms = []    # 누락 건물 자동 채우기(Fill) 중복 검사용

    seen_ids = set()
    zone_meshes = {}       # zone_id -> list of (verts, faces, color)
    pilot_scene = trimesh.Scene()
    meta_rows = []

    skipped_dup = 0
    skipped_small = 0
    est_count = 0

    for shp_path in shp_files:
        sf = shapefile.Reader(str(shp_path), encoding="cp949")
        fnames = [f[0] for f in sf.fields[1:]]
        for sr in sf.iterShapeRecords():
            shp = sr.shape
            if not shp.points or shp.shapeType not in (5, 15, 25):
                continue
            bx0, by0, bx1, by1 = shp.bbox
            if bx1 < minx or bx0 > maxx or by1 < miny or by0 > maxy:
                continue

            rec = dict(zip(fnames, sr.record))
            bldg_id = str(rec.get("A21") or rec.get("A1") or rec.get("A0")).strip()
            if bldg_id in seen_ids:
                skipped_dup += 1
                continue

            try:
                geom = shape(shp.__geo_interface__)
            except Exception:
                continue
            if not geom.is_valid:
                geom = geom.buffer(0)
            if geom.is_empty or geom.area < 1.0:
                skipped_small += 1
                continue

            centroid = geom.centroid
            if not wirye_prep.contains(centroid):
                continue

            seen_ids.add(bldg_id)

            # 구역(1~34) 및 학교(학1~학18) 매칭
            zone_id = 0
            for z in zones:
                if z["prep"].contains(centroid):
                    zone_id = z["id"]
                    break
            school_id = ""
            for sc in schools:
                if sc["prep"].contains(centroid):
                    school_id = sc["id"]
                    break

            # 1:1,000 수치지형도 건물에서 층수·명칭·용도 교차 매칭
            topo_flr, topo_name, topo_label, topo_purp = 0, "", "", ""
            if topo_tree is not None:
                best_inter = 0.0
                for idx in topo_tree.query(geom):
                    tg, tflr, tname, tlabel, tpurp, tkind, _tufid = topo_bldgs[idx]
                    inter = geom.intersection(tg).area
                    if inter > best_inter:
                        best_inter = inter
                        topo_flr, topo_name, topo_label, topo_purp = tflr, tname, tlabel, (tpurp or tkind)
                if best_inter > 1.0 and topo_flr > 0:
                    topo_matched_cnt += 1

            height_m, h_src, is_est = estimate_height(rec, geom.area, topo_flr, topo_purp)
            if is_est:
                est_count += 1

            # Polygon / MultiPolygon 분해
            polys = list(geom.geoms) if geom.geom_type == "MultiPolygon" else [geom]
            all_ext_pts = np.vstack([np.asarray(p.exterior.coords) for p in polys])
            g_zs = sample_ground_z(gx, gy, ZZ, all_ext_pts[:, 0], all_ext_pts[:, 1])
            z_min_g = float(np.min(g_zs))
            z_mean_g = float(np.mean(g_zs))
            z_bottom = z_min_g - SKIRT_DEPTH_M
            z_top = z_mean_g + height_m

            # 용도별 구분 색상 (시각 확인용)
            purpose = str(rec.get("A9") or "").strip() or topo_purp
            bname_final = str(rec.get("A24") or "").strip() or topo_name
            dname_final = str(rec.get("A25") or "").strip() or topo_label
            floors_final = int(rec.get("A26") or 0) or topo_flr
            if zone_id == 22:
                color = [235, 195, 130, 255]     # 22번 구역 강조 (따뜻한 베이지)
            elif school_id or "교육" in purpose:
                color = [140, 185, 225, 255]     # 학교 (하늘색)
            elif "공동주택" in purpose:
                color = [215, 215, 220, 255]     # 아파트 (밝은 회색)
            elif "근린" in purpose or "판매" in purpose or "업무" in purpose:
                color = [210, 180, 165, 255]     # 상가/업무 (연한 테라코타)
            else:
                color = [190, 190, 195, 255]     # 기타

            bldg_parts_v = []
            bldg_parts_f = []
            v_off = 0
            for p in polys:
                if p.area < 1.0:
                    continue
                res = extrude_polygon(p, z_bottom, z_top)
                if res is None:
                    continue
                v, f = res
                bldg_parts_v.append(v)
                bldg_parts_f.append(f + v_off)
                v_off += len(v)

            if not bldg_parts_v:
                continue

            bv = np.vstack(bldg_parts_v)
            bf = np.vstack(bldg_parts_f)
            existing_geoms.append(geom)
            zone_meshes.setdefault(zone_id, []).append((bv, bf, color))

            # 22번 구역(위례중앙광장)은 개별 건물 오브젝트(bldg_고유번호)로 분리 저장
            if zone_id == 22:
                m = trimesh.Trimesh(vertices=bv, faces=bf, process=False)
                m.visual = trimesh.visual.ColorVisuals(
                    mesh=m,
                    face_colors=np.tile(np.array(color, dtype=np.uint8), (len(bf), 1)),
                )
                pilot_scene.add_geometry(m, node_name=f"bldg_{bldg_id}")

            meta_rows.append({
                "object_name": f"bldg_{bldg_id}",
                "zone_id": zone_id,
                "school_id": school_id,
                "building_name": bname_final,
                "dong_name": dname_final,
                "purpose": purpose,
                "floors_above": floors_final,
                "height_m": round(height_m, 2),
                "height_source": h_src,
                "height_estimated": is_est,
                "ground_z_m": round(z_mean_g, 2),
                "area_m2": round(geom.area, 1),
                "local_x": round(centroid.x - ORIGIN_X, 2),
                "local_y": round(centroid.y - ORIGIN_Y, 2),
            })

        sf.close()

    # GIS건물통합정보에서 누락된 신축 건물 등을 1:1,000 수치지형도(N1A_B0010000)로 자동 채우기(Fill)
    existing_tree = STRtree(existing_geoms) if existing_geoms else None
    topo_added = 0
    seen_topo_ufid = set()
    for tg, tflr, tname, tlabel, tpurp, tkind, tufid in topo_bldgs:
        if tkind in ("무벽건물", "가건물") or tg.area < 12.0:
            continue
        if tufid and tufid in seen_topo_ufid:
            continue
        c = tg.centroid
        if not wirye_prep.contains(c):
            continue
        # 이미 GIS건물통합정보에 있는 건물과 20% 이상 겹치면 건너뜀
        if existing_tree is not None:
            overlapped = False
            for idx in existing_tree.query(tg):
                if tg.intersection(existing_geoms[idx]).area > tg.area * 0.20:
                    overlapped = True
                    break
            if overlapped:
                continue
        if tufid:
            seen_topo_ufid.add(tufid)

        zone_id = 0
        for z in zones:
            if z["prep"].contains(c):
                zone_id = z["id"]
                break
        school_id = ""
        for sc in schools:
            if sc["prep"].contains(c):
                school_id = sc["id"]
                break

        purpose = tpurp or tkind
        height_m, h_src, is_est = estimate_height({}, tg.area, tflr, purpose)
        polys = list(tg.geoms) if tg.geom_type == "MultiPolygon" else [tg]
        all_ext_pts = np.vstack([np.asarray(p.exterior.coords) for p in polys])
        g_zs = sample_ground_z(gx, gy, ZZ, all_ext_pts[:, 0], all_ext_pts[:, 1])
        z_bottom = float(np.min(g_zs)) - SKIRT_DEPTH_M
        z_mean_g = float(np.mean(g_zs))
        z_top = z_mean_g + height_m

        if zone_id == 22:
            color = [235, 195, 130, 255]
        elif school_id or "교육" in purpose or "학교" in purpose:
            color = [140, 185, 225, 255]
        elif "공동주택" in purpose or "아파트" in purpose or "주택" in purpose:
            color = [215, 215, 220, 255]
        elif "근린" in purpose or "판매" in purpose or "업무" in purpose:
            color = [210, 180, 165, 255]
        else:
            color = [190, 190, 195, 255]

        parts_v, parts_f, v_off = [], [], 0
        for p in polys:
            if p.area < 4.0:
                continue
            res = extrude_polygon(p, z_bottom, z_top)
            if res is None:
                continue
            v, f = res
            parts_v.append(v)
            parts_f.append(f + v_off)
            v_off += len(v)
        if not parts_v:
            continue

        bv, bf = np.vstack(parts_v), np.vstack(parts_f)
        zone_meshes.setdefault(zone_id, []).append((bv, bf, color))
        obj_name = f"bldg_topo_{tufid[-12:] if tufid else topo_added}"
        if zone_id == 22:
            m = trimesh.Trimesh(vertices=bv, faces=bf, process=False)
            m.visual = trimesh.visual.ColorVisuals(
                mesh=m,
                face_colors=np.tile(np.array(color, dtype=np.uint8), (len(bf), 1)),
            )
            pilot_scene.add_geometry(m, node_name=obj_name)

        meta_rows.append({
            "object_name": obj_name,
            "zone_id": zone_id,
            "school_id": school_id,
            "building_name": tname,
            "dong_name": tlabel,
            "purpose": purpose,
            "floors_above": tflr,
            "height_m": round(height_m, 2),
            "height_source": f"1000보충_{h_src}",
            "height_estimated": is_est,
            "ground_z_m": round(z_mean_g, 2),
            "area_m2": round(tg.area, 1),
            "local_x": round(c.x - ORIGIN_X, 2),
            "local_y": round(c.y - ORIGIN_Y, 2),
        })
        topo_added += 1

    print(
        f"[건물] 위례 총 {len(meta_rows):,}동 추출 완료 "
        f"(GIS {len(existing_geoms):,}동 + 1:1000 누락보충 {topo_added:,}동, 중복 제외 {skipped_dup:,}건, {time.time()-t0:.1f}s)"
    )

    # 도로 메시 생성 (전체 + 22번 구역)
    roads_mesh = build_roads_mesh(road_polys, gx, gy, ZZ)
    if roads_mesh is not None:
        roads_mesh.export(OUT_DIR / "wirye_roads.glb")
        print(f"[도로] wirye_roads.glb 저장 완료 (삼각형 {len(roads_mesh.faces):,}개)")

    # 구역별 통합 메시 Scene 저장
    all_bldg_scene = trimesh.Scene()
    combined_scene = trimesh.Scene()
    combined_scene.add_geometry(terrain_mesh, node_name="wirye_terrain")
    if roads_mesh is not None:
        combined_scene.add_geometry(roads_mesh, node_name="wirye_roads")

    for zid in sorted(zone_meshes.keys()):
        items = zone_meshes[zid]
        vs, fs, cs = [], [], []
        off = 0
        for bv, bf, col in items:
            vs.append(bv)
            fs.append(bf + off)
            cs.append(np.tile(np.array(col, dtype=np.uint8), (len(bf), 1)))
            off += len(bv)
        zm = trimesh.Trimesh(vertices=np.vstack(vs), faces=np.vstack(fs), process=False)
        zm.visual = trimesh.visual.ColorVisuals(mesh=zm, face_colors=np.vstack(cs))
        node = f"zone_{zid:02d}" if zid > 0 else "zone_00_border"
        all_bldg_scene.add_geometry(zm, node_name=node)
        combined_scene.add_geometry(zm, node_name=node)

    all_bldg_scene.export(OUT_DIR / "wirye_buildings_all.glb")
    combined_scene.export(OUT_DIR / "wirye_skeleton_all.glb")

    # 22번 구역 시험판: 22번 구역 주변 지형만 잘라 함께 포함
    z22 = next(z for z in zones if z["id"] == 22)
    z22_bx0, z22_by0, z22_bx1, z22_by1 = z22["poly"].buffer(120.0).bounds
    ix0 = max(0, int((z22_bx0 - gx[0]) / TERRAIN_GRID_STEP))
    ix1 = min(len(gx) - 1, int((z22_bx1 - gx[0]) / TERRAIN_GRID_STEP) + 1)
    iy0 = max(0, int((z22_by0 - gy[0]) / TERRAIN_GRID_STEP))
    iy1 = min(len(gy) - 1, int((z22_by1 - gy[0]) / TERRAIN_GRID_STEP) + 1)
    sub_gx = gx[ix0:ix1 + 1]
    sub_gy = gy[iy0:iy1 + 1]
    sub_ZZ = ZZ[iy0:iy1 + 1, ix0:ix1 + 1]
    sXX, sYY = np.meshgrid(sub_gx, sub_gy)
    s_ny, s_nx = sub_ZZ.shape
    s_verts = to_gltf_xyz((sXX - ORIGIN_X).ravel(), (sYY - ORIGIN_Y).ravel(), (sub_ZZ - ORIGIN_Z).ravel()).astype(np.float32)
    s_idx = np.arange(s_ny * s_nx, dtype=np.int32).reshape(s_ny, s_nx)
    s_faces = np.vstack((
        np.column_stack((s_idx[:-1, :-1].ravel(), s_idx[:-1, 1:].ravel(), s_idx[1:, 1:].ravel())),
        np.column_stack((s_idx[:-1, :-1].ravel(), s_idx[1:, 1:].ravel(), s_idx[1:, :-1].ravel())),
    ))
    z22_terrain = trimesh.Trimesh(vertices=s_verts, faces=s_faces, process=False)
    z22_terrain.visual = trimesh.visual.ColorVisuals(
        mesh=z22_terrain,
        face_colors=np.tile(np.array([150, 165, 145, 255], dtype=np.uint8), (len(s_faces), 1)),
    )
    pilot_scene.add_geometry(z22_terrain, node_name="zone22_terrain")
    z22_roads = build_roads_mesh(road_polys, gx, gy, ZZ, clip_bounds=(z22_bx0, z22_by0, z22_bx1, z22_by1))
    if z22_roads is not None:
        pilot_scene.add_geometry(z22_roads, node_name="zone22_roads")
    pilot_scene.export(OUT_DIR / "wirye_zone22_pilot.glb")

    # 메타데이터 CSV 저장
    csv_path = OUT_DIR / "wirye_buildings_meta.csv"
    with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=list(meta_rows[0].keys()))
        writer.writeheader()
        writer.writerows(meta_rows)

    print(f"[완료] 생성된 파일:")
    for fn in ("wirye_terrain.glb", "wirye_roads.glb", "wirye_buildings_all.glb", "wirye_skeleton_all.glb", "wirye_zone22_pilot.glb", "wirye_buildings_meta.csv"):
        p = OUT_DIR / fn
        if p.exists():
            print(f"  - {p} ({p.stat().st_size / 1024 / 1024:.2f} MB)")


def main():
    t_start = time.time()
    zones, schools, wirye_prep, bounds = load_zones()
    print(f"구역 {len(zones)}개, 학교 {len(schools)}곳 경계 로드 완료")
    gx, gy, ZZ, terrain_mesh, topo_bldgs, road_polys = build_terrain(bounds)
    build_buildings(zones, schools, wirye_prep, bounds, gx, gy, ZZ, terrain_mesh, topo_bldgs, road_polys)
    print(f"=== 전체 뼈대 생성 완료 ({time.time() - t_start:.1f}s) ===")


if __name__ == "__main__":
    main()
