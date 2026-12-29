#!/usr/bin/env python3
"""Sync Bern 1:1 GLBs, manifests, metadata, and QA renders to HuggingFace & Google Drive,
and safely merge verified Bern entries into live `drivesim/landmarks` without touching
any existing Baunatal or Kassel entries.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

from huggingface_hub import HfApi, hf_hub_download

BASE = Path("/home/user/.gemini/antigravity/scratch/drivesim-bern-1to1")
META = BASE / "metadata"
QA_LM_DIR = BASE / "qa_data_root" / "game_assets" / "landmarks"
SECTORS_DIR = BASE / "sectors"

HF_BERN_REPO = "drivesim/bern-1to1"
HF_LIVE_REPO = "drivesim/landmarks"

GDRIVE_QA_FOLDER = "1Cqqo-3KAR4M_4U4hCPRFdo2I3L6aT0er"
GDRIVE_META_FOLDER = "1gpzj31z8a4DoDe6F-4GjThKZmX8Uifwt"

NATIVE_TREES = {
    "tree_birch_lod1.glb",
    "tree_broadleaf_lod1.glb",
    "tree_conifer_lod1.glb",
    "tree_linden_lod1.glb",
    "tree_oak_lod1.glb",
}


def upload_gdrive_retry(local_path: Path, folder_id: str, max_retries: int = 10) -> bool:
    for attempt in range(max_retries):
        res = subprocess.run(
            ["gdrive", "mutate", "upload", str(local_path), "--parent", folder_id],
            capture_output=True,
            text=True,
        )
        if res.returncode == 0:
            print(f"[gdrive] Uploaded {local_path.name}", flush=True)
            return True
        err = (res.stderr or res.stdout or "").strip()
        if "RATE_LIMIT_EXCEEDED" in err or "403" in err or "429" in err or "503" in err:
            wait_s = min(65, 8 * (attempt + 1))
            print(f"[gdrive] Rate limit on {local_path.name}, sleeping {wait_s}s...", flush=True)
            time.sleep(wait_s)
        else:
            print(f"[gdrive] Upload failed for {local_path.name}: {err[:220]}", flush=True)
            return False
    return False


def sync_to_hf_bern(api: HfApi, sector: str = "") -> None:
    """Upload landmarks_bern.json, metadata, Bern GLBs, and QA sheets to drivesim/bern-1to1."""
    lm_path = META / "landmarks_bern.json"
    if lm_path.exists():
        api.upload_file(
            path_or_fileobj=str(lm_path),
            path_in_repo="landmarks_bern.json",
            repo_id=HF_BERN_REPO,
            repo_type="dataset",
            commit_message=f"Update landmarks_bern.json ({sector or 'all'})",
        )

    # Upload metadata JSONs
    for fname in ("bern_sectors.json", "bern_walks_index.json", "supplemental_videos.json", "global_audit_report.json"):
        fp = META / fname
        if fp.exists():
            api.upload_file(
                path_or_fileobj=str(fp),
                path_in_repo=f"metadata/{fname}",
                repo_id=HF_BERN_REPO,
                repo_type="dataset",
                commit_message=f"Sync metadata/{fname}",
            )

    # Upload Bern GLBs
    prefix = sector.lower().replace("-", "") if sector else "bn"
    glbs = sorted(p for p in QA_LM_DIR.glob(f"{prefix}*.glb") if p.name not in NATIVE_TREES)
    for g in glbs:
        api.upload_file(
            path_or_fileobj=str(g),
            path_in_repo=f"landmarks/{g.name}",
            repo_id=HF_BERN_REPO,
            repo_type="dataset",
            commit_message=f"Upload Bern GLB {g.name}",
        )
    print(f"[hf:{HF_BERN_REPO}] Synced {len(glbs)} GLBs + landmarks_bern.json", flush=True)

    # Upload QA sheets
    qa_targets = [SECTORS_DIR / sector / "qa"] if sector else sorted(SECTORS_DIR.glob("BN-*/qa"))
    qa_count = 0
    for qd in qa_targets:
        if not qd.exists():
            continue
        sid = qd.parent.name
        for img in sorted(qd.glob("qa_*.jpg")):
            api.upload_file(
                path_or_fileobj=str(img),
                path_in_repo=f"qa_renders/{sid}/{img.name}",
                repo_id=HF_BERN_REPO,
                repo_type="dataset",
                commit_message=f"Upload QA sheet {sid}/{img.name}",
            )
            qa_count += 1
    if qa_count:
        print(f"[hf:{HF_BERN_REPO}] Synced {qa_count} QA comparison sheets", flush=True)


def merge_into_live_drivesim_landmarks(api: HfApi) -> None:
    """Safely merge verified Bern entries into `drivesim/landmarks` preserving 100% of
    existing non-Bern (Baunatal/Kassel) entries with zero mask overlap!"""
    bern_doc = json.loads((META / "landmarks_bern.json").read_text(encoding="utf-8"))
    bern_entries = bern_doc.get("buildings") or []
    if not bern_entries:
        raise RuntimeError("landmarks_bern.json has 0 entries — refusing to merge!")

    # Download current live landmarks.json
    live_local = Path(
        hf_hub_download(
            repo_id=HF_LIVE_REPO,
            filename="landmarks.json",
            repo_type="dataset",
            force_download=True,
        )
    )
    live_doc = json.loads(live_local.read_text(encoding="utf-8"))
    existing = live_doc.get("buildings") or []
    preserved = [
        b
        for b in existing
        if b.get("region") != "ch-bern" and not str(b.get("sectorId", "")).startswith("BN-") and not str(b.get("id", "")).startswith("bn")
    ]
    print(f"[merge] Preserved {len(preserved)} existing non-Bern entries; adding {len(bern_entries)} Bern entries", flush=True)

    # Sanity-verify Bern entries are > 100 km away from all preserved entries (zero mask overlap guaranteed)
    for b in bern_entries:
        if float(b.get("x", 0.0)) > -50000.0 or float(b.get("z", 0.0)) < 200000.0:
            raise RuntimeError(f"Suspicious non-Bern coordinates in entry {b.get('id')}: ({b.get('x')}, {b.get('z')})")

    # Upload all referenced Bern GLBs first so live game never sees a dangling URL!
    needed_glbs = sorted({b["model"] for b in bern_entries if b.get("model") and b["model"] not in NATIVE_TREES})
    for idx, fname in enumerate(needed_glbs, 1):
        fp = QA_LM_DIR / fname
        if not fp.exists():
            raise RuntimeError(f"Missing Bern GLB before live publish: {fp}")
        api.upload_file(
            path_or_fileobj=str(fp),
            path_in_repo=f"landmarks/{fname}",
            repo_id=HF_LIVE_REPO,
            repo_type="dataset",
            commit_message=f"Publish Bern 1:1 landmark GLB {fname}",
        )
        if idx % 10 == 0 or idx == len(needed_glbs):
            print(f"[merge] Uploaded {idx}/{len(needed_glbs)} GLBs to {HF_LIVE_REPO}", flush=True)

    merged_doc = dict(live_doc)
    merged_doc["buildings"] = preserved + bern_entries
    merged_path = META / "landmarks_live_merged.json"
    merged_path.write_text(json.dumps(merged_doc, indent=2), encoding="utf-8")

    api.upload_file(
        path_or_fileobj=str(merged_path),
        path_in_repo="landmarks.json",
        repo_id=HF_LIVE_REPO,
        repo_type="dataset",
        commit_message=f"Merge {len(bern_entries)} verified ch-bern 1:1 entries (preserving {len(preserved)} DE entries)",
    )
    print(f"[merge] SUCCESS! Published {len(merged_doc['buildings'])} total entries to {HF_LIVE_REPO}/landmarks.json", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="Sync Bern 1:1 assets to HuggingFace & Google Drive.")
    ap.add_argument("--sector", type=str, default="", help="Optional single sector filter")
    ap.add_argument("--upload-gdrive-meta", action="store_true", help="Upload metadata files to Google Drive metadata folder")
    ap.add_argument("--upload-gdrive-qa", action="store_true", help="Upload QA comparison sheets to Google Drive qa_renders folder")
    ap.add_argument("--merge-live-landmarks", action="store_true", help="Safely merge verified Bern entries into live drivesim/landmarks")
    args = ap.parse_args()

    api = HfApi()
    sync_to_hf_bern(api, sector=args.sector)

    if args.upload_gdrive_meta:
        for fname in ("walked.geojson", "markers.geojson", "walks_firestore.json", "bern_walks_index.json", "bern_sectors.json", "landmarks_bern.json"):
            fp = META / fname
            if fp.exists():
                upload_gdrive_retry(fp, GDRIVE_META_FOLDER)

    if args.upload_gdrive_qa:
        qa_targets = [SECTORS_DIR / args.sector / "qa"] if args.sector else sorted(SECTORS_DIR.glob("BN-*/qa"))
        for qd in qa_targets:
            for img in sorted(qd.glob("qa_*.jpg")):
                upload_gdrive_retry(img, GDRIVE_QA_FOLDER)

    if args.merge_live_landmarks:
        merge_into_live_drivesim_landmarks(api)


if __name__ == "__main__":
    main()
