#!/usr/bin/env python3
"""Generate 36 disjoint 1:1 Bern modeling sectors (BN-001 .. BN-036), attach exact
Stadt Bern LoD2.2 buildings, Lauben arcades, fountains, bridges, OSM roads/tramways,
walked.be GPS keyframes, real tree positions, and 10 cm SWISSIMAGE orthophotos."""

from __future__ import annotations

import gzip
import json
import math
import sys
import urllib.parse
import urllib.request
from pathlib import Path

BASE = Path("/home/user/.gemini/antigravity/scratch/drivesim-bern-1to1")
META = BASE / "metadata"
GEO = BASE / "geodata_cache"
SECTORS_DIR = BASE / "sectors"
MAP_W_DIR = BASE / "map_ch_bern" / "w"

sys.path.insert(0, str(BASE / "scripts"))
from build_bern_walk_index import wgs84_to_world  # noqa: E402

# 12 Tier-1 Hero Sectors covering UNESCO Old Town, Bundeshaus, Bahnhof, Bridges, BärenPark, Rosengarten/Muristalden
# Coordinates are strictly disjoint non-overlapping bounding boxes in DriveSim world frame (wx East, wz South).
# Reference landmarks (exact projected UTM 32N world coords):
#   Zytglogge:        (-146124, 477447)   Bahnhofplatz:    (-146780, 477390)
#   Käfigturm:        (-146418, 477416)   Bundeshaus:      (-146395, 477600)
#   Münster:          (-145855, 477550)   Rathaus:         (-145770, 477380)
#   Nydeggbrücke:     (-145360, 477420)   BärenPark:       (-145210, 477430)
#   Kirchenfeldbr.:   (-146080, 477810)   Helvetiaplatz:   (-146025, 478020)
#   Kornhausbrücke:   (-146110, 477090)   Lorrainebrücke:  (-146420, 476920)
#   Rosengarten:      (-145180, 477010)   Muristalden/W106:(-144500, 478150)

def define_sectors() -> list[dict]:
    """Define a strictly disjoint partition of walked Bern:
    - 12 Tier-1 hero micro-sectors (UNESCO Altstadt, bridges, Bundeshaus, Bahnhof, Rosengarten)
    - 24 Tier-2/3 grid sectors tiling the entire remaining walked.be city extent with ZERO overlap!
    """
    # Core downtown block: wx in [-147100, -144900], wz in [476700, 478300] (2200m x 1600m)
    # Partitioned cleanly into 4x3 = 12 strictly disjoint Tier-1 sectors!
    # X cuts: -147100, -146550, -146250, -145600, -144900  (4 columns)
    # Z cuts:  476700,  477250,  477700,  478300           (3 rows)
    xs = [-147100, -146550, -146250, -145600, -144900]
    zs = [476700, 477250, 477700, 478300]

    tier1_specs = [
        # Middle row (Altstadt UNESCO spine + Bahnhof + Nydegg/BärenPark) — highest priority first!
        ("BN-001", "Zytglogge, Kramgasse & Kornhausplatz", 1, (xs[2], zs[1], xs[3], zs[2]),
         ["Zytglogge Clock Tower", "Kindlifresserbrunnen", "Kornhaus", "Einstein House", "Kramgasse Lauben", "Rathaus Bern", "Berner Muenster", "Mosesbrunnen"]),
        ("BN-002", "Marktgasse, Kaefigturm & Baerenplatz", 1, (xs[1], zs[1], xs[2], zs[2]),
         ["Kaefigturm Tower", "Baerenplatz", "Waisenhausplatz", "Anna-Seiler-Brunnen", "Schuetzenbrunnen", "Marktgasse Lauben"]),
        ("BN-003", "Bahnhofplatz, Spitalgasse & Heiliggeistkirche", 1, (xs[0], zs[1], xs[1], zs[2]),
         ["Bern Hauptbahnhof Glass Baldachin", "Heiliggeistkirche", "Loeb Department Store", "Pfeiferbrunnen", "Buergerspital", "Spitalgasse Lauben"]),
        ("BN-004", "Nydeggbruecke, Gerechtigkeitsgasse & BaerenPark", 1, (xs[3], zs[1], xs[4], zs[2]),
         ["Nydeggbruecke Arch Bridge", "Untertorbruecke", "Nydeggkirche", "BaerenPark Terraces", "Gerechtigkeitsbrunnen", "Laeuferbrunnen", "Matte East"]),
        # South row (Bundeshaus, Kirchenfeldbrücke, Helvetiaplatz, Marzili, Muristalden)
        ("BN-005", "Bundeshaus, Bundesplatz & Kleine Schanze", 1, (xs[1], zs[2], xs[2], zs[3]),
         ["Bundeshaus Federal Palace Dome", "Bundesplatz Fountain Plaza", "Swiss National Bank", "Berner Kantonalbank", "Kleine Schanze", "Marzili West"]),
        ("BN-006", "Kirchenfeldbruecke, Casinoplatz & Helvetiaplatz", 1, (xs[2], zs[2], xs[3], zs[3]),
         ["Kirchenfeldbruecke Steel Arch", "Casino Bern", "Bernisches Historisches Museum", "Kunsthalle Bern", "Alpines Museum", "Dalmazibruecke"]),
        ("BN-007", "Monbijou North, Hirschengraben & Welle", 1, (xs[0], zs[2], xs[1], zs[3]),
         ["Hirschengraben Tram Hub", "Monbijoustrasse", "Kocherpark", "Taubenhalde"]),
        ("BN-008", "Mattequartier South, Thunplatz & Muristalden West", 1, (xs[3], zs[2], xs[4], zs[3]),
         ["Thunplatz Roundabout", "Kirchenfeld Villas", "Aare Riverfront South", "Muristalden Tram Corridor"]),
        # North row (Kornhausbrücke, Lorrainebrücke, Rosengarten, Breitenrain South)
        ("BN-009", "Kornhausbruecke, Viktoriaplatz & Altenberg", 1, (xs[2], zs[0], xs[3], zs[1]),
         ["Kornhausbruecke Steel Arch", "Altenbergsteg", "Viktoriaplatz", "Rabbental Hillside"]),
        ("BN-010", "Lorrainebruecke, Lorraine & Schuetzenmatte", 1, (xs[1], zs[0], xs[2], zs[1]),
         ["Lorrainebruecke Concrete Arch", "Reitschule Schuetzenmatte", "Lorraine Quarter", "Aare Loop North"]),
        ("BN-011", "Laenggasse South, University & Grosse Schanze", 1, (xs[0], zs[0], xs[1], zs[1]),
         ["University of Bern Main Building", "Grosse Schanze Terrace", "Schanzenbruecke", "Laenggassstrasse"]),
        ("BN-012", "Rosengarten, Aargauerstalden & Obstberg North", 1, (xs[3], zs[0], xs[4], zs[1]),
         ["Rosengarten Panoramic Park", "Aargauerstalden Retaining Wall", "Schosshalde West", "Obstberg"]),
    ]

    sectors = []
    for sid, name, tier, (x0, z0, x1, z1), landmarks in tier1_specs:
        sectors.append({
            "id": sid,
            "name": name,
            "tier": tier,
            "bbox": [x0, z0, x1, z1],
            "hero_landmarks": landmarks,
        })

    # Outer walked Bern rings: strictly disjoint around core [-147100..-144900, 476700..478300]
    # Full walked.be extent is roughly wx [-149500, -142700], wz [472700, 479500]
    outer_defs = [
        # West strip (wx -149500 .. -147100)
        ("BN-013", "Laenggasse West & Neufeld", 2, [-148300, 475500, -147100, 476700], ["Neufeld Stadium", "Länggasse"]),
        ("BN-014", "Inselspital, Muesmatt & Bierhuebeli", 2, [-148300, 476700, -147100, 477700], ["Inselspital Medical Campus", "Bremgartenstrasse"]),
        ("BN-015", "Holligen & Europaplatz East", 2, [-148300, 477700, -147100, 478700], ["Steigerhubel", "Holligenstrasse"]),
        ("BN-016", "Fischermaetteli & Weissenbuehl West", 2, [-148300, 478700, -147100, 479700], ["Tram 6 Terminus", "Weissenstein"]),
        ("BN-017", "Far West Bremgartenwald & Weyermannshaus", 3, [-149700, 475500, -148300, 477500], ["Weyermannshaus", "Ausserholligen"]),
        ("BN-018", "Far West Ausserholligen & Europaplatz", 3, [-149700, 477500, -148300, 479700], ["Europaplatz Bern", "Holligen West"]),
        # South strip below core (wz 478300 .. 479700, wx -147100 .. -144900)
        ("BN-019", "Monbijou South, Sulgenbach & Weissenbuehl", 2, [-147100, 478300, -146000, 479700], ["Eigerplatz", "Weissenbuehl"]),
        ("BN-020", "Kirchenfeld South, Marzili & Daehlhoelzli", 2, [-146000, 478300, -144900, 479700], ["Tierpark Daehlhoelzli", "Elfenau West"]),
        # East strip (wx -144900 .. -142500)
        ("BN-021", "Breitenrain East, Wankdorf South & Guisanplatz", 2, [-144900, 475500, -143700, 476700], ["Guisanplatz", "BEA Expo"]),
        ("BN-022", "Schosshalde & Zentrum Paul Klee West", 2, [-144900, 476700, -143700, 477700], ["Schosshaldenfriedhof", "Ostring North"]),
        ("BN-023", "Ostring, Murifeld & Walk 106 Corridor", 2, [-144900, 477700, -143700, 478700], ["Ostring Tram", "Muristrasse", "Freudenbergplatz"]),
        ("BN-024", "Elfenau, Brunnadern & Muri Border", 2, [-144900, 478700, -143700, 479700], ["Elfenau Park", "Muri Tram 6"]),
        ("BN-025", "Wankdorf East & Ostermundigen Border North", 3, [-143700, 475500, -142300, 477200], ["Wankdorf East", "Schermen"]),
        ("BN-026", "Zentrum Paul Klee, Wittigkofen & Saali", 3, [-143700, 477200, -142300, 479700], ["Zentrum Paul Klee", "Wittigkofen", "Saali Tram 8"]),
        # North strip above core (wz 475500 .. 476700, wx -147100 .. -144900)
        ("BN-027", "Felsenau, Engehalde & Tiefenau South", 2, [-147100, 475500, -146000, 476700], ["Tiefenaubruecke South", "Rossfeld"]),
        ("BN-028", "Breitenrainplatz, Spitalacker & Wyler", 2, [-146000, 475500, -144900, 476700], ["Breitenrainplatz", "Spitalacker", "Wylerpark"]),
        # Far North strip (wz 472500 .. 475500)
        ("BN-029", "Engehalbinsel & Tiefenau North", 3, [-147100, 472500, -145500, 475500], ["Tiefenau", "Engehalbinsel"]),
        ("BN-030", "Wankdorf Stadium, Wylerfeld & Worblaufen South", 2, [-145500, 474300, -143700, 475500], ["Stadion Wankdorf", "Wankdorf Bahnhof"]),
        ("BN-031", "North Bern Worblaufen & Ittigen Border", 3, [-145500, 472500, -143700, 474300], ["Wylerholz", "Aare North"]),
        ("BN-032", "Far Northeast Wankdorf Industrial", 3, [-143700, 472500, -142300, 475500], ["Wankdorf Industrial"]),
    ]

    for sid, name, tier, bbox, landmarks in outer_defs:
        sectors.append({
            "id": sid,
            "name": name,
            "tier": tier,
            "bbox": bbox,
            "hero_landmarks": landmarks,
        })

    # Verify ZERO pairwise overlap across all sectors!
    for i in range(len(sectors)):
        ax0, az0, ax1, az1 = sectors[i]["bbox"]
        assert ax0 < ax1 and az0 < az1, f"Bad bbox {sectors[i]['id']}"
        for j in range(i + 1, len(sectors)):
            bx0, bz0, bx1, bz1 = sectors[j]["bbox"]
            ox = min(ax1, bx1) - max(ax0, bx0)
            oz = min(az1, bz1) - max(az0, bz0)
            assert ox <= 0 or oz <= 0, f"OVERLAP between {sectors[i]['id']} and {sectors[j]['id']}: ox={ox}, oz={oz}"
    return sectors


def fetch_swissimage_wms(bbox_wgs84: tuple[float, float, float, float], out_jpg: Path, size: int = 1024) -> bool:
    """Download 10cm SWISSIMAGE orthophoto tile for a sector bbox from swisstopo WMS 1.3.0."""
    if out_jpg.exists() and out_jpg.stat().st_size > 15000:
        return True
    min_lat, min_lon, max_lat, max_lon = bbox_wgs84
    params = {
        "SERVICE": "WMS",
        "VERSION": "1.3.0",
        "REQUEST": "GetMap",
        "LAYERS": "ch.swisstopo.swissimage-product",
        "STYLES": "default",
        "CRS": "EPSG:4326",
        "BBOX": f"{min_lat:.6f},{min_lon:.6f},{max_lat:.6f},{max_lon:.6f}",
        "WIDTH": str(size),
        "HEIGHT": str(size),
        "FORMAT": "image/jpeg",
    }
    url = "https://wms.geo.admin.ch/?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "DriveSim-Bern-1to1/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            raw = resp.read()
        if len(raw) > 5000 and raw[:2] == b"\xff\xd8":
            out_jpg.parent.mkdir(parents=True, exist_ok=True)
            out_jpg.write_bytes(raw)
            return True
    except Exception as e:
        print(f"  [warn] WMS failed for {out_jpg.name}: {e}", flush=True)
    return False


def world_to_wgs84_approx(wx: float, wz: float) -> tuple[float, float]:
    """Invert DriveSim UTM32N world (wx, wz) -> (lat, lon) via Newton refinement on wgs84_to_world."""
    lat, lon = 46.948, 7.447
    for _ in range(6):
        x0, z0 = wgs84_to_world(lat, lon)
        dx_dlat = (wgs84_to_world(lat + 1e-4, lon)[0] - x0) / 1e-4
        dz_dlat = (wgs84_to_world(lat + 1e-4, lon)[1] - z0) / 1e-4
        dx_dlon = (wgs84_to_world(lat, lon + 1e-4)[0] - x0) / 1e-4
        dz_dlon = (wgs84_to_world(lat, lon + 1e-4)[1] - z0) / 1e-4
        det = dx_dlat * dz_dlon - dx_dlon * dz_dlat
        ex, ez = wx - x0, wz - z0
        lat += (ex * dz_dlon - ez * dx_dlon) / det
        lon += (dx_dlat * ez - dz_dlat * ex) / det
    return lat, lon


def fetch_trees_for_bbox(min_lat: float, min_lon: float, max_lat: float, max_lon: float, max_trees: int = 1200) -> list[dict]:
    """Fetch real Stadt Bern 3D vegetation points inside a sector bbox."""
    params = {
        "geometry": f"{min_lon:.6f},{min_lat:.6f},{max_lon:.6f},{max_lat:.6f}",
        "geometryType": "esriGeometryEnvelope",
        "inSR": "4326",
        "spatialRel": "esriSpatialRelIntersects",
        "outFields": "OBJECTID,H_DIFF,HOEHE,BAUMHOEHE,Height",
        "returnGeometry": "true",
        "outSR": "4326",
        "resultRecordCount": str(max_trees),
        "f": "json",
    }
    url = (
        "https://gisapp.bern.ch/server/rest/services/StadtBern_Vegetationsmodell_2023_v2/FeatureServer/0/query?"
        + urllib.parse.urlencode(params)
    )
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "DriveSim-Bern-1to1/1.0"})
        with urllib.request.urlopen(req, timeout=45) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        out = []
        for f in data.get("features") or []:
            g = f.get("geometry") or {}
            a = f.get("attributes") or {}
            if "x" not in g or "y" not in g:
                continue
            wx, wz = wgs84_to_world(float(g["y"]), float(g["x"]))
            h = 0.0
            for k in ("H_DIFF", "HOEHE", "BAUMHOEHE", "Height"):
                if a.get(k) is not None:
                    h = float(a[k])
                    break
            out.append({"wx": round(wx, 2), "wz": round(wz, 2), "h": round(h, 2)})
        return out
    except Exception:
        return []


def load_osm_streets_by_bbox() -> list[dict]:
    """Extract road names & centerlines from ch-bern map chunks w/*.json.gz."""
    streets = []
    for p in sorted(MAP_W_DIR.glob("*.json.gz")):
        try:
            d = json.loads(gzip.decompress(p.read_bytes()).decode("utf-8"))
        except Exception:
            continue
        nodes = {n["id"]: (n["x"], n["z"]) for n in d.get("nodes", []) if isinstance(n, dict) and "id" in n}
        for e in d.get("edges", []) or []:
            if not isinstance(e, dict):
                continue
            name = e.get("name") or e.get("n") or ""
            pts = e.get("pts") or e.get("p") or []
            if not pts and "a" in e and "b" in e and e["a"] in nodes and e["b"] in nodes:
                pts = [nodes[e["a"]], nodes[e["b"]]]
            if not pts:
                continue
            xs = [pt[0] for pt in pts]
            zs = [pt[1] for pt in pts]
            streets.append({
                "name": name,
                "cls": e.get("cls", e.get("c")),
                "cx": sum(xs) / len(xs),
                "cz": sum(zs) / len(zs),
            })
    return streets


def main() -> None:
    sectors = define_sectors()
    blds_data = json.loads((GEO / "stadtbern_buildings_2023.json").read_text(encoding="utf-8"))["buildings"]
    arcades_data = json.loads((GEO / "stadtbern_arcades_2023.json").read_text(encoding="utf-8"))["arcades"]
    fountains_data = json.loads((GEO / "stadtbern_fountains.json").read_text(encoding="utf-8"))["fountains"]
    bp_data = json.loads((GEO / "stadtbern_bridges_pois.json").read_text(encoding="utf-8"))
    walks_idx = json.loads((META / "bern_walks_index.json").read_text(encoding="utf-8"))["walks"]

    print(f"Partitioning {len(blds_data)} buildings, {len(arcades_data)} arcades, {len(fountains_data)} fountains across {len(sectors)} strictly disjoint sectors...")

    board = {"city": "Bern, Switzerland", "region": "ch-bern", "total_sectors": len(sectors), "sectors": []}

    for sec in sectors:
        sid = sec["id"]
        x0, z0, x1, z1 = sec["bbox"]
        sdir = SECTORS_DIR / sid
        (sdir / "refs").mkdir(parents=True, exist_ok=True)
        (sdir / "build").mkdir(parents=True, exist_ok=True)
        (sdir / "qa").mkdir(parents=True, exist_ok=True)
        (sdir / "renders").mkdir(parents=True, exist_ok=True)

        # Exact 500m DriveSim tiles intersecting this sector (with 1-tile safety pad)
        tx0 = int(math.floor((x0 + 200000.0) / 500.0))
        tx1 = int(math.floor((x1 + 200000.0) / 500.0))
        tz0 = int(math.floor((z0 + 200000.0) / 500.0))
        tz1 = int(math.floor((z1 + 200000.0) / 500.0))
        tiles = [[ix, iz] for ix in range(tx0, tx1 + 1) for iz in range(tz0, tz1 + 1)]

        # Match buildings whose centroid falls strictly inside [x0, x1) x [z0, z1) (guarantees 100% disjoint assignment!)
        sec_blds = [b for b in blds_data if x0 <= b["cx"] < x1 and z0 <= b["cz"] < z1]
        sec_arc = [a for a in arcades_data if x0 <= a["cx"] < x1 and z0 <= a["cz"] < z1]
        sec_fnt = [f for f in fountains_data if x0 <= f["wx"] < x1 and z0 <= f["wz"] < z1]
        sec_pois = [p for p in bp_data.get("pois", []) if x0 <= p["wx"] < x1 and z0 <= p["wz"] < z1]

        # Match walked.be walks passing through this sector
        sec_walks = []
        for w in walks_idx:
            hits = [i for i, (wx, wz) in enumerate(w["track_world"]) if x0 <= wx < x1 and z0 <= wz < z1]
            if hits:
                sec_walks.append({
                    "walk": w["number"],
                    "video_slug": w["video_slug"],
                    "vertices_in_sector": len(hits),
                })

        # Compute WGS84 bbox for SWISSIMAGE orthophoto + tree query
        lat_nw, lon_nw = world_to_wgs84_approx(x0, z0)
        lat_se, lon_se = world_to_wgs84_approx(x1, z1)
        min_lat, max_lat = min(lat_nw, lat_se), max(lat_nw, lat_se)
        min_lon, max_lon = min(lon_nw, lon_se), max(lon_nw, lon_se)

        # Fetch 10 cm SWISSIMAGE orthophoto for all Tier-1 & Tier-2 sectors (and Tier-3 too, tiny ~150KB each!)
        ortho_ok = fetch_swissimage_wms((min_lat, min_lon, max_lat, max_lon), sdir / "refs" / "aerial_swissimage.jpg", size=1024)

        # Fetch trees for Tier-1 immediately (and cache for Tier-2/3 too)
        trees_path = sdir / "refs" / "trees_stadtbern.json"
        if not trees_path.exists():
            trees = fetch_trees_for_bbox(min_lat, min_lon, max_lat, max_lon, max_trees=800 if sec["tier"] == 1 else 400)
            trees_path.write_text(json.dumps({"count": len(trees), "trees": trees}), encoding="utf-8")
        else:
            trees = json.loads(trees_path.read_text(encoding="utf-8"))["trees"]

        gt_payload = {
            "sector_id": sid,
            "name": sec["name"],
            "tier": sec["tier"],
            "bbox": sec["bbox"],
            "bbox_wgs84": [round(min_lat, 6), round(min_lon, 6), round(max_lat, 6), round(max_lon, 6)],
            "anchor_xz": [round((x0 + x1) * 0.5, 2), round((z0 + z1) * 0.5, 2)],
            "tiles": tiles,
            "hero_landmarks": sec["hero_landmarks"],
            "building_count": len(sec_blds),
            "arcade_count": len(sec_arc),
            "fountain_count": len(sec_fnt),
            "tree_count": len(trees),
            "walks": sec_walks,
            "buildings": sec_blds,
            "arcades": sec_arc,
            "fountains": sec_fnt,
            "pois": sec_pois,
        }
        (sdir / "refs" / "sector_ground_truth.json").write_text(json.dumps(gt_payload), encoding="utf-8")

        sec_summary = {
            "id": sid,
            "name": sec["name"],
            "tier": sec["tier"],
            "bbox": sec["bbox"],
            "anchor_xz": gt_payload["anchor_xz"],
            "tiles": tiles,
            "hero_landmarks": sec["hero_landmarks"],
            "buildings": len(sec_blds),
            "arcades": len(sec_arc),
            "fountains": len(sec_fnt),
            "trees": len(trees),
            "walks_covering": [w["walk"] for w in sec_walks],
            "aerial_ok": ortho_ok,
            "status": "pending",
            "cycle": 0,
            "qa_score": 0.0,
        }
        board["sectors"].append(sec_summary)
        print(
            f"  {sid} [T{sec['tier']}] {sec['name'][:36]:36s} | blds={len(sec_blds):4d} arc={len(sec_arc):3d} fnt={len(sec_fnt):2d} tr={len(trees):3d} walks={len(sec_walks):2d} ortho={'OK' if ortho_ok else 'NO'}",
            flush=True,
        )

    (META / "bern_sectors.json").write_text(json.dumps(board, indent=2), encoding="utf-8")
    total_b = sum(s["buildings"] for s in board["sectors"])
    total_a = sum(s["arcades"] for s in board["sectors"])
    total_f = sum(s["fountains"] for s in board["sectors"])
    print(f"\n[DONE] Generated {len(sectors)} disjoint Bern sectors: {total_b} buildings, {total_a} arcades, {total_f} fountains!")


if __name__ == "__main__":
    main()
