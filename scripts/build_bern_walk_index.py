#!/usr/bin/env python3
"""Build unified geo-indexed walk manifest & Bern 1:1 sector grid from walked.be + ch-bern map."""

from __future__ import annotations

import json
import math
from collections import defaultdict
from pathlib import Path

BASE = Path("/home/user/.gemini/antigravity/scratch/drivesim-bern-1to1")
META = BASE / "metadata"

# DriveSim unified UTM 32N world frame (matching ch-bern/map.json)
ORIGIN_E = 528000.0
ORIGIN_N = 5678000.0

# WGS84 ellipsoid constants for exact WGS84 -> UTM 32N (EPSG:25832) projection
WGS84_A = 6378137.0
WGS84_F = 1.0 / 298.257223563
WGS84_E2 = WGS84_F * (2.0 - WGS84_F)
WGS84_EP2 = WGS84_E2 / (1.0 - WGS84_E2)
UTM_K0 = 0.9996
UTM_LON0 = math.radians(9.0)  # Zone 32N central meridian


def wgs84_to_utm32(lat_deg: float, lon_deg: float) -> tuple[float, float]:
    """Convert WGS84 (lat, lon) degrees to UTM Zone 32N (easting, northing) in meters."""
    lat = math.radians(lat_deg)
    lon = math.radians(lon_deg)
    sin_lat = math.sin(lat)
    cos_lat = math.cos(lat)
    tan_lat = math.tan(lat)

    n = WGS84_A / math.sqrt(1.0 - WGS84_E2 * sin_lat * sin_lat)
    t = tan_lat * tan_lat
    c = WGS84_EP2 * cos_lat * cos_lat
    a_val = cos_lat * (lon - UTM_LON0)

    e2 = WGS84_E2
    e4 = e2 * e2
    e6 = e4 * e2
    m = WGS84_A * (
        (1.0 - e2 / 4.0 - 3.0 * e4 / 64.0 - 5.0 * e6 / 256.0) * lat
        - (3.0 * e2 / 8.0 + 3.0 * e4 / 32.0 + 45.0 * e6 / 1024.0) * math.sin(2.0 * lat)
        + (15.0 * e4 / 256.0 + 45.0 * e6 / 1024.0) * math.sin(4.0 * lat)
        - (35.0 * e6 / 3072.0) * math.sin(6.0 * lat)
    )

    easting = 500000.0 + UTM_K0 * n * (
        a_val
        + (1.0 - t + c) * (a_val**3) / 6.0
        + (5.0 - 18.0 * t + t * t + 72.0 * c - 58.0 * WGS84_EP2) * (a_val**5) / 120.0
    )
    northing = UTM_K0 * (
        m
        + n
        * tan_lat
        * (
            (a_val**2) / 2.0
            + (5.0 - t + 9.0 * c + 4.0 * c * c) * (a_val**4) / 24.0
            + (61.0 - 58.0 * t + t * t + 600.0 * c - 330.0 * WGS84_EP2) * (a_val**6) / 720.0
        )
    )
    return easting, northing


def wgs84_to_world(lat_deg: float, lon_deg: float) -> tuple[float, float]:
    """Convert WGS84 (lat, lon) to DriveSim world (wx East, wz South) in meters."""
    e, n = wgs84_to_utm32(lat_deg, lon_deg)
    return e - ORIGIN_E, ORIGIN_N - n


def extract_coords(geom: dict) -> list[tuple[float, float]]:
    """Return list of (lat, lon) pairs from a GeoJSON LineString or MultiLineString."""
    gtype = geom.get("type")
    coords = geom.get("coordinates", [])
    pts: list[tuple[float, float]] = []
    if gtype == "LineString":
        for c in coords:
            pts.append((float(c[1]), float(c[0])))
    elif gtype == "MultiLineString":
        for line in coords:
            for c in line:
                pts.append((float(c[1]), float(c[0])))
    return pts


def main() -> None:
    walks_raw = json.loads((META / "walks_firestore.json").read_text(encoding="utf-8"))["documents"]
    geo = json.loads((META / "walked.geojson").read_text(encoding="utf-8"))

    # Group GeoJSON features by walk number (preserving file order for multi-segment walks)
    geo_by_num: dict[int, list[dict]] = defaultdict(list)
    for feat in geo.get("features", []):
        props = feat.get("properties", {})
        num = int(props["number"])
        geo_by_num[num].append(feat)

    # Bern UNESCO Old Town center (Zytglogge: 46.94798, 7.44775)
    zyt_x, zyt_z = wgs84_to_world(46.94798, 7.44775)
    print(f"Zytglogge world coords: wx={zyt_x:.2f}, wz={zyt_z:.2f}, tile=({int(math.floor((zyt_x+200000)/500))}, {int(math.floor((zyt_z+200000)/500))})")

    walks_out = []
    all_tiles = set()
    for doc in walks_raw:
        fields = doc.get("fields", {})
        row = {k: list(v.values())[0] for k, v in fields.items()}
        num = int(row["number"])
        tags = []
        raw_tags = row.get("tags")
        if isinstance(raw_tags, dict):
            for val in raw_tags.get("values", []):
                tags.append(list(val.values())[0])
        is_reversed = "reversed" in tags

        # Concatenate segments for this walk
        pts_ll: list[tuple[float, float]] = []
        for feat in geo_by_num.get(num, []):
            pts_ll.extend(extract_coords(feat["geometry"]))
        if is_reversed:
            pts_ll.reverse()

        pts_world = [wgs84_to_world(lat, lon) for lat, lon in pts_ll]
        # Compute cumulative arc length in meters
        cum_m = [0.0]
        for i in range(1, len(pts_world)):
            dx = pts_world[i][0] - pts_world[i - 1][0]
            dz = pts_world[i][1] - pts_world[i - 1][1]
            cum_m.append(cum_m[-1] + math.hypot(dx, dz))
        total_m = cum_m[-1] if cum_m else 0.0

        min_dist_zyt = min(
            (math.hypot(wx - zyt_x, wz - zyt_z) for wx, wz in pts_world),
            default=999999.0,
        )
        tiles = sorted({(int(math.floor((wx + 200000.0) / 500.0)), int(math.floor((wz + 200000.0) / 500.0))) for wx, wz in pts_world})
        for t in tiles:
            all_tiles.add(t)

        cx = sum(p[0] for p in pts_world) / max(1, len(pts_world))
        cz = sum(p[1] for p in pts_world) / max(1, len(pts_world))

        walks_out.append({
            "number": num,
            "name": row.get("name", f"Walk {num}"),
            "date": row.get("date", ""),
            "video_slug": row["video_slug"],
            "youtube_url": f"https://www.youtube.com/watch?v={row['video_slug']}",
            "video_length_s": int(float(row.get("video_length", 0) or 0)),
            "reversed": is_reversed,
            "tags": tags,
            "gps_vertices": len(pts_world),
            "track_length_m": round(total_m, 1),
            "center_world": [round(cx, 2), round(cz, 2)],
            "min_dist_to_zytglogge_m": round(min_dist_zyt, 1),
            "tiles": tiles,
            "track_ll": [[round(lat, 6), round(lon, 6)] for lat, lon in pts_ll],
            "track_world": [[round(wx, 2), round(wz, 2)] for wx, wz in pts_world],
            "cum_m": [round(d, 2) for d in cum_m],
        })

    walks_out.sort(key=lambda w: w["number"])

    # Priority order: Old Town / downtown Bern walks (closest to Zytglogge) first!
    priority_nums = [
        w["number"] for w in sorted(walks_out, key=lambda w: (w["min_dist_to_zytglogge_m"], w["number"]))
    ]

    summary = {
        "city": "Bern, Switzerland",
        "region_id": "ch-bern",
        "origin_utm32": [ORIGIN_E, ORIGIN_N],
        "zytglogge_world": [round(zyt_x, 2), round(zyt_z, 2)],
        "total_walks": len(walks_out),
        "total_video_hours": round(sum(w["video_length_s"] for w in walks_out) / 3600.0, 2),
        "total_track_km": round(sum(w["track_length_m"] for w in walks_out) / 1000.0, 2),
        "unique_500m_tiles": len(all_tiles),
        "tile_bounds": [
            min(t[0] for t in all_tiles),
            min(t[1] for t in all_tiles),
            max(t[0] for t in all_tiles),
            max(t[1] for t in all_tiles),
        ],
        "priority_order_from_altstadt": priority_nums,
        "walks": walks_out,
    }

    out_path = META / "bern_walks_index.json"
    out_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"Wrote {out_path} ({out_path.stat().st_size / 1024:.1f} KiB)")
    print(f"Total walks: {summary['total_walks']}, hours: {summary['total_video_hours']}h, track: {summary['total_track_km']} km, 500m tiles: {summary['unique_500m_tiles']}")
    print("Top 15 priority walks (closest to Altstadt / Zytglogge):")
    by_num = {w["number"]: w for w in walks_out}
    for n in priority_nums[:15]:
        w = by_num[n]
        print(f"  Walk {n:3d} | slug={w['video_slug']} | {w['video_length_s']:4d}s | {w['track_length_m']:6.0f}m | dist_zyt={w['min_dist_to_zytglogge_m']:6.1f}m | tiles={len(w['tiles'])}")


if __name__ == "__main__":
    main()
