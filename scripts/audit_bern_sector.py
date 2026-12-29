#!/usr/bin/env python3
"""Strict DriveSim 3.3.6 hard-gate auditor for Bern 1:1 GLBs & `landmarks_bern.json`.

Enforces every production gate:
  1. Binary GLB size <= 3.45 MiB (Tier-1 hero) / <= 2.20 MiB (Tier-2/3)
  2. 0 Draco compression (KHR_draco_mesh_compression)
  3. 0 WebP textures (image/webp)
  4. 0 Progressive JPEG textures (SOF2 marker 0xFFC2 inside embedded image buffers!)
  5. 0 Cyrillic characters anywhere in JSON, GLB metadata, mesh/material/node names
  6. 0 `FS_COLLIDER*`, `HedgeCore`, or baked 3D tree mesh names inside GLBs
  7. Night-shader contract: `SpandrelPanelDE` and `GarageDoorSteelDE` have zero emissiveFactor
  8. Native tree entries carry NO `masks` field
  9. `mask_overlaps == 0` globally across ALL Bern entries + every mask clipped inside sector bbox
 10. `road_hits == 0` for all collisionBox centroids against live `ch-bern` FSB road tiles
"""

from __future__ import annotations

import argparse
import json
import math
import re
import struct
import sys
from pathlib import Path

BASE = Path("/home/user/.gemini/antigravity/scratch/drivesim-bern-1to1")
META = BASE / "metadata"
LM_DIR = BASE / "qa_data_root" / "game_assets" / "landmarks"
FSB_DIR = BASE / "map_ch_bern" / "tiles_fsb"

for _p in (
    "/home/user/Documents/driving-simulator.blend/models/baunatal_redzone_v300",
    "/home/user/Documents/driving-simulator.blend/models/baunatal_v300",
    str(BASE / "scripts"),
):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import baunatal_core_fsb_utils as fsb_utils  # noqa: E402
from mapkit.terrain_math import is_asphalt  # noqa: E402

fsb_utils.FSB_CACHE = str(FSB_DIR)


def _make_sampler_for_bbox(bbox: list[float]):
    x0, z0, x1, z1 = [float(v) for v in bbox]
    pad = 120.0
    ix0 = int(math.floor((x0 - pad + 200000.0) / 500.0))
    ix1 = int(math.floor((x1 + pad + 200000.0) / 500.0))
    iz0 = int(math.floor((z0 - pad + 200000.0) / 500.0))
    iz1 = int(math.floor((z1 + pad + 200000.0) / 500.0))
    tiles = [(ix, iz) for ix in range(ix0, ix1 + 1) for iz in range(iz0, iz1 + 1) if (FSB_DIR / f"{ix}_{iz}.fsb").exists()]
    cx, cz = 0.5 * (x0 + x1), 0.5 * (z0 + z1)
    return fsb_utils.FSBSurfaceSampler(tiles, cx, cz, roi=(x0 - pad, x1 + pad, z0 - pad, z1 + pad), cell_size=4.0)

CYRILLIC_RE = re.compile(r"[\u0400-\u04FF]")
ROAD_MATS = {0, 1, 10, 13}
NATIVE_TREES = {
    "tree_birch_lod1.glb",
    "tree_broadleaf_lod1.glb",
    "tree_conifer_lod1.glb",
    "tree_linden_lod1.glb",
    "tree_oak_lod1.glb",
}


def parse_glb(path: Path) -> tuple[dict, bytes]:
    raw = path.read_bytes()
    if len(raw) < 20 or raw[:4] != b"glTF":
        raise ValueError(f"Invalid GLB header: {path}")
    _, version, total_len = struct.unpack_from("<4sII", raw, 0)
    if version != 2:
        raise ValueError(f"Unsupported glTF version {version}: {path}")
    off = 12
    gltf_json = None
    bin_chunk = b""
    while off + 8 <= len(raw):
        chunk_len, chunk_type = struct.unpack_from("<II", raw, off)
        off += 8
        chunk_data = raw[off : off + chunk_len]
        off += chunk_len
        if chunk_type == 0x4E4F534A:  # JSON
            gltf_json = json.loads(chunk_data.decode("utf-8"))
        elif chunk_type == 0x004E4942:  # BIN
            bin_chunk = chunk_data
    if gltf_json is None:
        raise ValueError(f"Missing JSON chunk in {path}")
    return gltf_json, bin_chunk


def audit_glb(path: Path, max_mib: float) -> dict:
    issues: list[str] = []
    size_bytes = path.stat().st_size
    size_mib = size_bytes / (1024 * 1024)
    if size_mib > max_mib:
        issues.append(f"size_mib={size_mib:.2f} > limit={max_mib:.2f}")

    gltf, bin_data = parse_glb(path)
    json_text = json.dumps(gltf, ensure_ascii=False)
    if CYRILLIC_RE.search(json_text):
        issues.append("cyrillic_in_glb_json")

    exts = set(gltf.get("extensionsUsed") or []) | set(gltf.get("extensionsRequired") or [])
    if "KHR_draco_mesh_compression" in exts:
        issues.append("draco_compression_forbidden")

    # Inspect images for WebP or progressive JPEG (SOF2 = 0xFF 0xC2)
    bvs = gltf.get("bufferViews") or []
    img_count = 0
    for idx, img in enumerate(gltf.get("images") or []):
        img_count += 1
        mime = (img.get("mimeType") or "").lower()
        if "webp" in mime:
            issues.append(f"image[{idx}]_webp_forbidden")
        bv_idx = img.get("bufferView")
        if bv_idx is not None and 0 <= bv_idx < len(bvs):
            bv = bvs[bv_idx]
            b_off = int(bv.get("byteOffset", 0))
            b_len = int(bv.get("byteLength", 0))
            img_bytes = bin_data[b_off : b_off + b_len]
            if img_bytes[:4] == b"RIFF" and img_bytes[8:12] == b"WEBP":
                issues.append(f"image[{idx}]_webp_bytes_forbidden")
            if img_bytes[:2] == b"\xff\xd8":
                # Walk JPEG markers properly to detect SOF2 (0xC2)
                pos = 2
                while pos + 4 < len(img_bytes):
                    if img_bytes[pos] != 0xFF:
                        pos += 1
                        continue
                    while pos < len(img_bytes) and img_bytes[pos] == 0xFF:
                        pos += 1
                    if pos >= len(img_bytes):
                        break
                    marker = img_bytes[pos]
                    pos += 1
                    if marker == 0xC2:
                        issues.append(f"image[{idx}]_progressive_jpeg_SOF2_forbidden")
                        break
                    if marker in (0xD9, 0xDA):  # EOI or SOS
                        break
                    if marker in (0xD0, 0xD1, 0xD2, 0xD3, 0xD4, 0xD5, 0xD6, 0xD7, 0x01):
                        continue
                    if pos + 2 > len(img_bytes):
                        break
                    seg_len = struct.unpack_from(">H", img_bytes, pos)[0]
                    pos += max(2, seg_len)

    # Check node / mesh / material naming & night shader contract
    for node in gltf.get("nodes") or []:
        nm = node.get("name") or ""
        if nm.startswith("FS_COLLIDER"):
            issues.append(f"forbidden_collider_node:{nm}")
        if "HedgeCore" in nm:
            issues.append(f"forbidden_hedgecore_node:{nm}")

    tri_count = 0
    acc_list = gltf.get("accessors") or []
    for mesh in gltf.get("meshes") or []:
        nm = mesh.get("name") or ""
        if nm.startswith("FS_COLLIDER"):
            issues.append(f"forbidden_collider_mesh:{nm}")
        if "HedgeCore" in nm:
            issues.append(f"forbidden_hedgecore_mesh:{nm}")
        if re.search(r"(^|_)tree(_|$)", nm.lower()):
            issues.append(f"baked_tree_mesh:{nm}")
        for prim in mesh.get("primitives") or []:
            idx_acc = prim.get("indices")
            if idx_acc is not None and 0 <= idx_acc < len(acc_list):
                tri_count += int(acc_list[idx_acc].get("count", 0)) // 3

    for mat in gltf.get("materials") or []:
        nm = mat.get("name") or ""
        if "HedgeCore" in nm:
            issues.append(f"forbidden_hedgecore_mat:{nm}")
        if nm in ("SpandrelPanelDE", "GarageDoorSteelDE"):
            em = mat.get("emissiveFactor") or [0, 0, 0]
            if any(float(v) > 1e-4 for v in em):
                issues.append(f"non_zero_emissive_on_{nm}:{em}")

    return {
        "file": path.name,
        "size_mib": round(size_mib, 3),
        "triangles": tri_count,
        "images": img_count,
        "materials": len(gltf.get("materials") or []),
        "ok": len(issues) == 0,
        "issues": issues,
    }


def check_overlaps(entries: list[dict]) -> list[str]:
    all_masks: list[tuple[float, float, float, float, str]] = []
    for e in entries:
        eid = e.get("id", e.get("model", "unknown"))
        if e.get("masks"):
            for m in e["masks"]:
                all_masks.append((float(m["minX"]), float(m["maxX"]), float(m["minZ"]), float(m["maxZ"]), eid))
        elif e.get("mask"):
            m = e["mask"]
            all_masks.append((float(m["minX"]), float(m["maxX"]), float(m["minZ"]), float(m["maxZ"]), eid))

    all_masks.sort(key=lambda t: t[0])
    overlaps: list[str] = []
    n = len(all_masks)
    for i in range(n):
        ax0, ax1, az0, az1, id_a = all_masks[i]
        for j in range(i + 1, n):
            bx0, bx1, bz0, bz1, id_b = all_masks[j]
            if bx0 >= ax1 - 0.05:
                break
            if min(az1, bz1) > max(az0, bz0) + 0.05:
                overlaps.append(f"{id_a} <-> {id_b}")
                if len(overlaps) >= 30:
                    return overlaps
    return overlaps


def main() -> None:
    ap = argparse.ArgumentParser(description="Audit Bern 1:1 sector GLBs and landmarks_bern.json.")
    ap.add_argument("--sector", type=str, default="", help="Sector ID (e.g. BN-001)")
    ap.add_argument("--all", action="store_true", help="Audit all sectors registered in landmarks_bern.json")
    ap.add_argument("--strict", action="store_true", help="Exit code 1 on any issue")
    args = ap.parse_args()

    lm_path = META / "landmarks_bern.json"
    if not lm_path.exists():
        print(f"[audit] ERROR: {lm_path} not found", flush=True)
        sys.exit(1)

    lm_raw = lm_path.read_text(encoding="utf-8")
    global_issues: list[str] = []
    if CYRILLIC_RE.search(lm_raw):
        global_issues.append("cyrillic_in_landmarks_bern_json")

    doc = json.loads(lm_raw)
    all_entries = doc.get("buildings") or []
    sectors_meta = {s["id"]: s for s in json.loads((META / "bern_sectors.json").read_text(encoding="utf-8"))["sectors"]}

    target_entries = all_entries if (args.all or not args.sector) else [e for e in all_entries if e.get("sectorId") == args.sector]
    if not target_entries:
        print(f"[audit] ERROR: no entries found for sector={args.sector or 'ALL'}", flush=True)
        sys.exit(1)

    samplers_by_sector: dict[str, object] = {}

    def get_sampler(sid: str):
        if sid not in samplers_by_sector:
            sec_m = sectors_meta.get(sid)
            if sec_m:
                samplers_by_sector[sid] = _make_sampler_for_bbox(sec_m["bbox"])
            else:
                samplers_by_sector[sid] = None
        return samplers_by_sector[sid]

    glb_reports: list[dict] = []
    seen_glbs: set[str] = set()
    road_hits: list[str] = []
    mask_oob: list[str] = []
    tree_mask_issues: list[str] = []

    for e in target_entries:
        sid = e.get("sectorId", "")
        sec = sectors_meta.get(sid)
        sampler = get_sampler(sid)
        tier = int(sec["tier"]) if sec else 1
        max_mib = 3.45 if tier == 1 else 2.20
        glb_rel = e.get("glb") or e.get("model") or ""
        model = Path(glb_rel).name
        if not e.get("glb"):
            global_issues.append(f"missing_glb_key:{e.get('id')}")

        if model in NATIVE_TREES:
            if e.get("masks") or e.get("mask"):
                tree_mask_issues.append(f"{e.get('id')}_native_tree_has_mask")
            if sampler is not None and is_asphalt(sampler, float(e["x"]), float(e["z"])):
                road_hits.append(f"tree:{e.get('id')}@({e['x']},{e['z']})")
            continue

        if model not in seen_glbs:
            seen_glbs.add(model)
            glb_path = LM_DIR / model
            if not glb_path.exists():
                glb_reports.append({"file": model, "ok": False, "issues": ["glb_file_missing"]})
            else:
                glb_reports.append(audit_glb(glb_path, max_mib=max_mib))

        # Check mask bounds against sector bbox
        if sec:
            sx0, sz0, sx1, sz1 = sec["bbox"]
            for m in (e.get("masks") or []):
                if float(m["minX"]) < sx0 - 0.05 or float(m["maxX"]) > sx1 + 0.05 or float(m["minZ"]) < sz0 - 0.05 or float(m["maxZ"]) > sz1 + 0.05:
                    mask_oob.append(f"{e.get('id')}_mask_outside_{sid}")

        # Check collision boxes against live ch-bern FSB road asphalt
        if sampler is not None:
            for cb in (e.get("collisionBoxes") or []):
                cx, cz = float(cb["cx"]), float(cb["cz"])
                if is_asphalt(sampler, cx, cz):
                    road_hits.append(f"cb:{e.get('id')}@({cx},{cz})")

    # Always run overlap check across ALL registered Bern entries so cross-sector overlaps are caught immediately!
    overlaps = check_overlaps(all_entries)

    failed_glbs = [r for r in glb_reports if not r["ok"]]
    all_ok = (
        not global_issues
        and not failed_glbs
        and not overlaps
        and not road_hits
        and not mask_oob
        and not tree_mask_issues
    )

    report = {
        "scope": args.sector or "ALL",
        "ok": all_ok,
        "entries_checked": len(target_entries),
        "glbs_checked": len(glb_reports),
        "total_triangles": sum(r.get("triangles", 0) for r in glb_reports),
        "total_size_mib": round(sum(r.get("size_mib", 0.0) for r in glb_reports), 3),
        "global_issues": global_issues,
        "mask_overlaps": overlaps,
        "mask_oob": mask_oob,
        "road_hits": road_hits,
        "tree_mask_issues": tree_mask_issues,
        "glbs": glb_reports,
    }

    if args.sector:
        out_path = BASE / "sectors" / args.sector / "qa" / "audit_report.json"
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    else:
        out_path = META / "global_audit_report.json"
        out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    status = "PASS" if all_ok else "FAIL"
    print(
        f"[audit:{report['scope']}] {status} | glbs={report['glbs_checked']} "
        f"size={report['total_size_mib']:.2f} MiB tris={report['total_triangles']} "
        f"overlaps={len(overlaps)} road_hits={len(road_hits)} oob={len(mask_oob)} failed_glbs={len(failed_glbs)}",
        flush=True,
    )
    if not all_ok:
        for r in failed_glbs:
            print(f"  GLB FAIL {r['file']}: {r['issues']}", flush=True)
        if overlaps:
            print(f"  MASK OVERLAPS ({len(overlaps)}): {overlaps[:10]}", flush=True)
        if road_hits:
            print(f"  ROAD HITS ({len(road_hits)}): {road_hits[:10]}", flush=True)
        if mask_oob:
            print(f"  MASK OOB ({len(mask_oob)}): {mask_oob[:10]}", flush=True)
        if global_issues or tree_mask_issues:
            print(f"  OTHER: {global_issues} {tree_mask_issues}", flush=True)
        if args.strict:
            sys.exit(1)


if __name__ == "__main__":
    main()
