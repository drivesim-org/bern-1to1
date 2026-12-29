#!/usr/bin/env python3
"""Bespoke 1:1 Hero Architect builder for Bern Tier-1 Sector BN-004:
Nydeggbruecke (1844 monumental 46 m sandstone arch bridge over the Aare),
Untertorbruecke (1461 medieval 3-arch stone bridge), Nydeggkirche (52.1 m
Gothic sandstone church & spire, ID 191170631), and BaerenPark (historic
twin Baerengraben sandstone pits + terraced Aare riverfront bear enclosure).

Strictly follows DriveSim 3.3.6 hard gates (<= 3.45 MiB, buried skirts -1.8 m,
outward normals, planar UVs, 0 baked trees, 0 Cyrillic, tight disjoint masks
clipped strictly inside BN-004 bbox, zero road collision boxes).
"""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

BASE = Path("/home/user/.gemini/antigravity/scratch/drivesim-bern-1to1")
for _p in (
    str(BASE / "scripts"),
    "/home/user/Documents/driving-simulator.blend/models/baunatal_redzone_v300",
    "/home/user/Documents/driving-simulator.blend/models/baunatal_v300",
):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import baunatal_core_fsb_utils as fsb_utils  # noqa: E402
from mapkit.core import MapScene  # noqa: E402
import bern_kit  # noqa: E402
import build_bern_sector_generic as generic  # noqa: E402

fsb_utils.FSB_CACHE = str(BASE / "map_ch_bern" / "tiles_fsb")

SECTOR_ID = "BN-004"
SECTOR_BBOX = [-145600.0, 477250.0, -144900.0, 477700.0]
ANCHOR_XZ = (-145310.0, 477410.0)
HERO_IDS = {"191170631"}


def _loc(scene: MapScene, wx: float, wy: float, wz: float):
    return scene.to_local(wx, wy, wz)


def _add_obox(
    scene: MapScene,
    cx: float,
    cz: float,
    y0: float,
    y1: float,
    len_u: float,
    len_v: float,
    yaw_rad: float,
    mat: str,
    uv_scale: float = 2.4,
    cap_top: bool = True,
    cap_bottom: bool = False,
) -> None:
    c, s = math.cos(yaw_rad), math.sin(yaw_rad)
    hu, hv = len_u * 0.5, len_v * 0.5
    corners = [
        (cx - c * hu + s * hv, cz - s * hu - c * hv),
        (cx - c * hu - s * hv, cz - s * hu + c * hv),
        (cx + c * hu - s * hv, cz + s * hu + c * hv),
        (cx + c * hu + s * hv, cz + s * hu - c * hv),
    ]
    m = scene.mesh
    for i in range(4):
        x0, z0 = corners[i]
        x1, z1 = corners[(i + 1) % 4]
        m.add_quad_auto_uv(_loc(scene, x0, y0, z0), _loc(scene, x1, y0, z1), _loc(scene, x1, y1, z1), _loc(scene, x0, y1, z0), mat, uv_scale=uv_scale)
    if cap_top:
        pts = [_loc(scene, x, y1, z) for x, z in corners]
        uvs = [(0.0, 0.0), (0.0, len_v / uv_scale), (len_u / uv_scale, len_v / uv_scale), (len_u / uv_scale, 0.0)]
        m.add_poly_world(pts, mat, uvs=uvs)
    if cap_bottom:
        pts = [_loc(scene, x, y0, z) for x, z in reversed(corners)]
        uvs = [(0.0, 0.0), (len_u / uv_scale, 0.0), (len_u / uv_scale, len_v / uv_scale), (0.0, len_v / uv_scale)]
        m.add_poly_world(pts, mat, uvs=uvs)


def _add_cylinder(
    scene: MapScene,
    cx: float,
    cz: float,
    y0: float,
    y1: float,
    r0: float,
    r1: float,
    sides: int,
    mat: str,
    uv_scale: float = 2.0,
    cap_top: bool = True,
) -> None:
    ring0, ring1 = [], []
    for k in range(sides):
        ang = -2.0 * math.pi * k / sides
        ca, sa = math.cos(ang), math.sin(ang)
        ring0.append((cx + ca * r0, cz + sa * r0))
        ring1.append((cx + ca * r1, cz + sa * r1))
    m = scene.mesh
    for i in range(sides):
        j = (i + 1) % sides
        m.add_quad_auto_uv(
            _loc(scene, ring0[i][0], y0, ring0[i][1]),
            _loc(scene, ring0[j][0], y0, ring0[j][1]),
            _loc(scene, ring1[j][0], y1, ring1[j][1]),
            _loc(scene, ring1[i][0], y1, ring1[i][1]),
            mat,
            uv_scale=uv_scale,
        )
    if cap_top and r1 > 0.03:
        pts = [_loc(scene, x, y1, z) for x, z in ring1]
        uvs = [((x - cx) / uv_scale, (z - cz) / uv_scale) for x, z in ring1]
        m.add_poly_world(pts, mat, uvs=uvs)


def _add_hipped_roof(
    scene: MapScene,
    cx: float,
    cz: float,
    size_x: float,
    size_z: float,
    y_eave: float,
    y_ridge: float,
    mat: str,
    uv_scale: float = 2.4,
    overhang: float = 0.45,
) -> None:
    hx = size_x * 0.5 + overhang
    hz = size_z * 0.5 + overhang
    m = scene.mesh
    sw = _loc(scene, cx - hx, y_eave, cz + hz)
    se = _loc(scene, cx + hx, y_eave, cz + hz)
    ne = _loc(scene, cx + hx, y_eave, cz - hz)
    nw = _loc(scene, cx - hx, y_eave, cz - hz)
    rl = max(0.15, hx - hz * 0.85) if hx >= hz else 0.15
    rw = _loc(scene, cx - rl, y_ridge, cz)
    re = _loc(scene, cx + rl, y_ridge, cz)
    m.add_quad_auto_uv(sw, se, re, rw, mat, uv_scale=uv_scale)
    m.add_quad_auto_uv(ne, nw, rw, re, mat, uv_scale=uv_scale)
    rh = math.hypot(hz, y_ridge - y_eave)
    tuv = [(0.0, 0.0), (2.0 * hz / uv_scale, 0.0), (hz / uv_scale, rh / uv_scale)]
    m.add_poly_world([se, ne, re], mat, uvs=tuv)
    m.add_poly_world([nw, sw, rw], mat, uvs=tuv)


# ---------------------------------------------------------------------------
# 1. Nydeggkirche (Nydeggasse 6, ID 191170631, 52.1 m Gothic Church & Spire)
# ---------------------------------------------------------------------------

def add_nydeggkirche(scene: MapScene) -> None:
    """Late-Gothic sandstone Nydeggkirche perched dramatically above the Aare gorge
    at the western gateway of Nydeggbruecke (52.1 m spire)."""
    cx, cz = -145388.0, 477368.0
    gy_c = scene.ground_y(cx, cz)
    gy_min = min(gy_c, scene.ground_y(cx + 15.0, cz - 14.0), scene.ground_y(cx - 15.0, cz + 14.0))
    y_base = gy_c
    y_skirt = gy_min - 2.4

    # Heavy sandstone sub-terrace foundation & church nave (26 m x 17 m)
    _add_obox(scene, cx, cz, y_skirt, y_base + 4.5, 27.0, 18.0, 0.0, "BernSandstoneDark", uv_scale=2.4)
    _add_obox(scene, cx, cz, y_base + 4.5, y_base + 18.8, 25.5, 16.5, 0.0, "bern_sandstone_warm", uv_scale=2.6)
    # Gothic exterior buttresses along north & south flanks
    for bx_off in (-10.0, -4.5, 1.0, 6.5, 11.0):
        for side in (-1.0, 1.0):
            _add_obox(scene, cx + bx_off, cz + side * 8.6, y_skirt, y_base + 16.2, 1.15, 1.45, 0.0, "BernSandstoneTrim", uv_scale=1.8)
    # Tall Gothic lancet windows (THA7WindowAtlasDE)
    m = scene.mesh
    for bx_off in (-7.2, -1.8, 3.8, 8.8):
        for side in (-1.0, 1.0):
            wz = cz + side * 8.32
            if side > 0:
                m.add_quad_auto_uv(_loc(scene, cx + bx_off - 0.85, y_base + 6.5, wz), _loc(scene, cx + bx_off + 0.85, y_base + 6.5, wz),
                                   _loc(scene, cx + bx_off + 0.85, y_base + 14.8, wz), _loc(scene, cx + bx_off - 0.85, y_base + 14.8, wz), "THA7WindowAtlasDE", uv_scale=2.2)
            else:
                m.add_quad_auto_uv(_loc(scene, cx + bx_off + 0.85, y_base + 6.5, wz), _loc(scene, cx + bx_off - 0.85, y_base + 6.5, wz),
                                   _loc(scene, cx + bx_off - 0.85, y_base + 14.8, wz), _loc(scene, cx + bx_off + 0.85, y_base + 14.8, wz), "THA7WindowAtlasDE", uv_scale=2.2)

    # Steep terracotta clay Gothic roof
    _add_hipped_roof(scene, cx, cz, 26.0, 17.0, y_base + 18.6, y_base + 27.6, "bern_roof_clay", uv_scale=2.4, overhang=0.55)

    # Soaring Nydeggkirche Belfry Tower & Copper-Tipped Spire reaching 52.1 m!
    tx, tz = cx - 9.2, cz - 1.5
    _add_obox(scene, tx, tz, y_skirt, y_base + 31.5, 7.2, 7.2, 0.0, "bern_sandstone_grey", uv_scale=2.2)
    _add_obox(scene, tx, tz, y_base + 30.8, y_base + 32.0, 7.8, 7.8, 0.0, "BernSandstoneTrim", uv_scale=1.8)
    _add_cylinder(scene, tx, tz, y_base + 32.0, y_base + 38.0, 3.2, 2.9, 8, "bern_sandstone_warm", uv_scale=2.0, cap_top=True)
    _add_cylinder(scene, tx, tz, y_base + 38.0, y_base + 48.5, 3.1, 0.35, 8, "BernCopperPatina", uv_scale=2.0, cap_top=True)
    _add_cylinder(scene, tx, tz, y_base + 48.5, y_base + 52.1, 0.16, 0.04, 6, "BernGoldAccent", cap_top=True)

    scene.masks.append({"minX": -145407.0, "maxX": -145371.0, "minZ": 477350.5, "maxZ": 477386.0})
    scene.collision_boxes.append({"cx": cx, "cz": cz, "hx": 13.0, "hz": 8.5, "minY": y_base - 1.0, "maxY": y_base + 20.0})


# ---------------------------------------------------------------------------
# 2. Nydeggbruecke (1844 Monumental 46 m Cut-Stone Arch over Aare Gorge)
# ---------------------------------------------------------------------------

def add_nydeggbruecke_and_untertorbruecke(scene: MapScene) -> None:
    """Build BOTH iconic bridges spanning the Aare bend at Bern's east entrance:
    - Nydeggbruecke: high-level monumental cut-stone sandstone arch (46 m main span)
      with side relieving arches, river abutments, and sandstone parapets flanking road.
    - Untertorbruecke: medieval 1461 lower 3-arch sandstone bridge with cutwater piers.
    Strictly clears live road asphalt (deck underside sits below live road Y; zero road colliders)."""
    # A. Nydeggbruecke centerline from West abutment (-145370, 477385) -> East abutment (-145232, 477396)
    p0 = (-145370.0, 477385.0)
    p1 = (-145232.0, 477396.0)
    dx, dz = p1[0] - p0[0], p1[1] - p0[1]
    span_total = math.hypot(dx, dz)  # ~138.4 m
    ux, uz = dx / span_total, dz / span_total
    nx, nz = -uz, ux
    yaw = math.atan2(uz, ux)

    # Sample abutment deck elevation vs river valley floor
    y_west = scene.ground_y(p0[0], p0[1])
    y_east = scene.ground_y(p1[0], p1[1])
    y_deck_top = max(y_west, y_east)
    y_river = min(scene.ground_y(-145302.0, 477390.0), y_deck_top - 22.0)

    # Massive cut-stone abutment piers flanking the 46 m central river arch
    for frac in (0.28, 0.72):
        px = p0[0] + dx * frac
        pz = p0[1] + dz * frac
        _add_obox(scene, px, pz, y_river - 3.0, y_deck_top - 0.35, 11.5, 14.8, yaw, "bern_sandstone_grey", uv_scale=2.6)
        _add_obox(scene, px, pz, y_deck_top - 1.2, y_deck_top - 0.35, 12.6, 15.6, yaw, "BernSandstoneTrim", uv_scale=2.0)

    # Monumental 46 m central semicircular cut-stone arch vault (20 voussoir segments, strictly below road!)
    arch_center_s = span_total * 0.50
    arch_half = span_total * 0.22
    arch_spring_y = y_river + 3.2
    arch_crown_y = y_deck_top - 1.4
    n_arch = 16
    for i in range(n_arch):
        t0 = -1.0 + 2.0 * i / n_arch
        t1 = -1.0 + 2.0 * (i + 1) / n_arch
        tm = 0.5 * (t0 + t1)
        s0 = arch_center_s + t0 * arch_half
        s1 = arch_center_s + t1 * arch_half
        sm = 0.5 * (s0 + s1)
        # Parabolic/elliptical arch intrados
        y_intrados = arch_spring_y + (arch_crown_y - arch_spring_y) * math.sqrt(max(0.0, 1.0 - tm * tm))
        seg_l = abs(s1 - s0) + 0.35
        ax, az = p0[0] + ux * sm, p0[1] + uz * sm
        # Arch ring & solid sandstone spandrel up to deck underside (y_deck_top - 0.38)
        _add_obox(scene, ax, az, y_intrados - 1.35, y_intrados + 0.35, seg_l, 14.2, yaw, "BernSandstoneTrim", uv_scale=2.2, cap_bottom=True)
        if y_deck_top - 0.40 > y_intrados + 0.25:
            _add_obox(scene, ax, az, y_intrados + 0.20, y_deck_top - 0.38, seg_l, 13.6, yaw, "bern_sandstone_warm", uv_scale=2.6)

    # Flanking West & East relieving approach viaducts (strictly below deck level)
    for s_start, s_end in [(0.0, span_total * 0.24), (span_total * 0.76, span_total)]:
        sm = 0.5 * (s_start + s_end)
        sl = s_end - s_start
        ax, az = p0[0] + ux * sm, p0[1] + uz * sm
        gy_loc = scene.ground_y(ax, az)
        _add_obox(scene, ax, az, min(gy_loc, y_river) - 2.5, y_deck_top - 0.40, sl, 13.8, yaw, "bern_sandstone_grey", uv_scale=2.6)

    # Sandstone bridge parapets & historic lamp posts strictly outside live roadway (+/- 6.8 m lateral)
    for side in (-1.0, 1.0):
        px_mid = p0[0] + dx * 0.5 + nx * side * 6.85
        pz_mid = p0[1] + dz * 0.5 + nz * side * 6.85
        _add_obox(scene, px_mid, pz_mid, y_deck_top - 0.45, y_deck_top + 0.95, span_total, 0.58, yaw, "BernSandstoneTrim", uv_scale=2.0)
        for k in range(7):
            s_l = span_total * (k + 0.5) / 7.0
            lx = p0[0] + ux * s_l + nx * side * 6.85
            lz = p0[1] + uz * s_l + nz * side * 6.85
            _add_cylinder(scene, lx, lz, y_deck_top + 0.92, y_deck_top + 3.6, 0.11, 0.08, 6, "BernIronBlack", cap_top=True)
            _add_cylinder(scene, lx, lz, y_deck_top + 3.6, y_deck_top + 4.05, 0.22, 0.16, 6, "BernGoldAccent", cap_top=True)

    # B. Untertorbruecke (1461 medieval 3-arch lower sandstone bridge across the Aare)
    u0 = (-145335.0, 477308.0)
    u1 = (-145265.0, 477307.0)
    udx, udz = u1[0] - u0[0], u1[1] - u0[1]
    u_len = math.hypot(udx, udz)  # 70 m
    uux, uuz = udx / u_len, udz / u_len
    unx, unz = -uuz, uux
    uyaw = math.atan2(uuz, uux)
    uy_deck = max(scene.ground_y(u0[0], u0[1]), scene.ground_y(u1[0], u1[1]))
    uy_riv = min(scene.ground_y(-145300.0, 477308.0), uy_deck - 7.5)

    # 2 triangular cutwater river piers + 2 abutments dividing 3 medieval arches
    for frac in (0.04, 0.35, 0.65, 0.96):
        px = u0[0] + udx * frac
        pz = u0[1] + udz * frac
        _add_obox(scene, px, pz, uy_riv - 2.5, uy_deck - 0.30, 4.4, 9.8, uyaw, "BernSandstoneDark", uv_scale=2.2)
    # Three stone arch spans strictly below road surface
    for a0, a1 in [(0.06, 0.33), (0.37, 0.63), (0.67, 0.94)]:
        for k in range(6):
            tf0 = a0 + (a1 - a0) * k / 6.0
            tf1 = a0 + (a1 - a0) * (k + 1) / 6.0
            tfm = 0.5 * (tf0 + tf1)
            local_t = -1.0 + 2.0 * (k + 0.5) / 6.0
            y_in = (uy_riv + 1.4) + (uy_deck - 1.1 - (uy_riv + 1.4)) * math.sqrt(max(0.0, 1.0 - local_t * local_t))
            ax, az = u0[0] + udx * tfm, u0[1] + udz * tfm
            _add_obox(scene, ax, az, y_in - 0.7, uy_deck - 0.32, (tf1 - tf0) * u_len + 0.3, 8.8, uyaw, "bern_sandstone_grey", uv_scale=2.2, cap_bottom=True)
    # Medieval stone parapets on Untertorbruecke
    for side in (-1.0, 1.0):
        px = u0[0] + udx * 0.5 + unx * side * 4.55
        pz = u0[1] + udz * 0.5 + unz * side * 4.55
        _add_obox(scene, px, pz, uy_deck - 0.35, uy_deck + 0.92, u_len, 0.52, uyaw, "BernSandstoneTrim", uv_scale=1.8)


# ---------------------------------------------------------------------------
# 3. BaerenPark & Historic Twin Baerengraben Sandstone Pits
# ---------------------------------------------------------------------------

def add_baerenpark(scene: MapScene) -> None:
    """Build Bern's iconic BaerenPark: historic circular twin sandstone Baerengraben
    pits at Grosser Muristalden + terraced Aare riverside bear slope, viewing balcony,
    and riverside swimming pool."""
    # Historic twin circular Baerengraben sandstone enclosure rings (-145210, 477416)
    for cx_p, cz_p, rad in [(-145214.0, 477416.0, 9.2), (-145198.0, 477424.0, 7.6)]:
        if scene.is_asphalt(cx_p, cz_p):
            continue
        gy = scene.ground_y(cx_p, cz_p)
        # Perimeter circular sandstone wall (16 segments around rim)
        n_seg = 16
        for k in range(n_seg):
            a0 = 2.0 * math.pi * k / n_seg
            a1 = 2.0 * math.pi * (k + 1) / n_seg
            am = 0.5 * (a0 + a1)
            sx = cx_p + math.cos(am) * rad
            sz = cz_p + math.sin(am) * rad
            seg_w = 2.0 * rad * math.sin(math.pi / n_seg) + 0.2
            sgy = scene.ground_y(sx, sz)
            _add_obox(scene, sx, sz, sgy - 2.0, sgy + 1.15, seg_w, 0.65, am + math.pi * 0.5, "bern_sandstone_warm", uv_scale=1.8)
            _add_obox(scene, sx, sz, sgy + 1.15, sgy + 1.32, seg_w + 0.1, 0.80, am + math.pi * 0.5, "BernSandstoneTrim", uv_scale=1.6)
        # Small stone bear pool & central cedar climbing tree post inside pit
        _add_cylinder(scene, cx_p, cz_p, gy - 0.6, gy + 0.08, rad * 0.45, rad * 0.45, 10, "BernWaterAare", cap_top=True)

    # Terraced BaerenPark viewing promenade wall & bear swimming pool descending to Aare (-145230, 477472)
    prom_pts = [
        (-145224.0, 477435.0),
        (-145212.0, 477465.0),
        (-145208.0, 477498.0),
        (-145218.0, 477525.0),
    ]
    for i in range(len(prom_pts) - 1):
        x0, z0 = prom_pts[i]
        x1, z1 = prom_pts[i + 1]
        mx, mz = 0.5 * (x0 + x1), 0.5 * (z0 + z1)
        sl = math.hypot(x1 - x0, z1 - z0)
        yaw = math.atan2(z1 - z0, x1 - x0)
        gy = scene.ground_y(mx, mz)
        _add_obox(scene, mx, mz, gy - 2.4, gy + 0.85, sl + 0.3, 0.72, yaw, "bern_sandstone_grey", uv_scale=2.0)
        _add_obox(scene, mx, mz, gy + 0.85, gy + 1.65, sl + 0.2, 0.10, yaw, "BernIronBlack", uv_scale=1.2)

    # Riverside turquoise bear swimming basin along the Aare shoreline (-145258, 477475)
    bx, bz = -145256.0, 477474.0
    bgy = scene.ground_y(bx, bz)
    if not scene.is_asphalt(bx, bz):
        _add_obox(scene, bx, bz, bgy - 1.8, bgy + 0.35, 11.0, 26.0, math.radians(-12.0), "BernSandstoneDark", uv_scale=2.2)
        _add_obox(scene, bx, bz, bgy + 0.20, bgy + 0.42, 9.2, 24.0, math.radians(-12.0), "BernWaterAare", uv_scale=2.4)


def build_bn004(max_trees: int = 150) -> None:
    tiles = bern_kit.tiles_for_bbox(SECTOR_BBOX, pad=140.0)
    scene = MapScene(name="bn004_hero", tiles=tiles, anchor_xz=ANCHOR_XZ, radius=750.0)
    bern_kit.register_bern_materials(scene)

    add_nydeggkirche(scene)
    add_nydeggbruecke_and_untertorbruecke(scene)
    add_baerenpark(scene)

    hero_entry = bern_kit.export_bern_scene_glb(
        scene,
        block_id="bn004_hero",
        sector_id=SECTOR_ID,
        display_name="BN-004 Hero: Nydeggbruecke, Untertorbruecke, Nydeggkirche & BaerenPark",
        sector_bbox=SECTOR_BBOX,
        max_mib=3.45,
        radius=750.0,
    )
    generic.build_sector(
        SECTOR_ID,
        exclude_building_ids=HERO_IDS,
        extra_entries=[hero_entry],
        max_trees=max_trees,
        register=True,
    )


def main() -> None:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    ap = argparse.ArgumentParser(description="Build BN-004 Nydeggbruecke & BaerenPark hero sector.")
    ap.add_argument("--max-trees", type=int, default=150)
    args = ap.parse_args(argv)
    build_bn004(max_trees=args.max_trees)


if __name__ == "__main__":
    main()
