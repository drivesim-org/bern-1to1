#!/usr/bin/env python3
"""Sync Bern 1:1 GLBs, manifests, metadata, and QA renders to HuggingFace & Google Drive
using batched atomic commits (never hitting HF per-hour commit limits!), and safely merge
verified Bern entries into live `drivesim/landmarks` without touching any Baunatal/Kassel data.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import time
from pathlib import Path

from huggingface_hub import CommitOperationAdd, HfApi, hf_hub_download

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
        if any(tok in err for tok in ("RATE_LIMIT_EXCEEDED", "403", "429", "503")):
            wait_s = min(65, 8 * (attempt + 1))
            print(f"[gdrive] Rate limit on {local_path.name}, sleeping {wait_s}s...", flush=True)
            time.sleep(wait_s)
        else:
            print(f"[gdrive] Upload failed for {local_path.name}: {err[:220]}", flush=True)
            return False
    return False


def commit_in_batches(api: HfApi, repo_id: str, ops: list[CommitOperationAdd], commit_prefix: str, batch_size: int = 120) -> None:
    """Push CommitOperationAdd list in large atomic commits (<= 120 files/commit) to respect HF limits."""
    total = len(ops)
    for start in range(0, total, batch_size):
        chunk = ops[start : start + batch_size]
        end = min(total, start + batch_size)
        msg = f"{commit_prefix} ({start+1}-{end}/{total})"
        api.create_commit(
            repo_id=repo_id,
            repo_type="dataset",
            operations=chunk,
            commit_message=msg,
        )
        print(f"[hf:{repo_id}] Committed {msg}", flush=True)


def sync_to_hf_bern(api: HfApi, sector: str = "") -> None:
    """Upload landmarks_bern.json, metadata, Bern GLBs, and QA sheets in batched atomic commits."""
    ops: list[CommitOperationAdd] = []

    lm_path = META / "landmarks_bern.json"
    if lm_path.exists():
        ops.append(CommitOperationAdd(path_in_repo="landmarks_bern.json", path_or_fileobj=str(lm_path)))

    for fname in ("bern_sectors.json", "bern_walks_index.json", "supplemental_videos.json", "global_audit_report.json", "archive_state.json"):
        fp = META / fname
        if fp.exists():
            ops.append(CommitOperationAdd(path_in_repo=f"metadata/{fname}", path_or_fileobj=str(fp)))

    prefix = sector.lower().replace("-", "") if sector else "bn"
    glbs = sorted(p for p in QA_LM_DIR.glob(f"{prefix}*.glb") if p.name not in NATIVE_TREES)
    for g in glbs:
        ops.append(CommitOperationAdd(path_in_repo=f"landmarks/{g.name}", path_or_fileobj=str(g)))

    qa_targets = [SECTORS_DIR / sector / "qa"] if sector else sorted(SECTORS_DIR.glob("BN-*/qa"))
    for qd in qa_targets:
        if not qd.exists():
            continue
        sid = qd.parent.name
        for img in sorted(qd.glob("qa_*.jpg")):
            ops.append(CommitOperationAdd(path_in_repo=f"qa_renders/{sid}/{img.name}", path_or_fileobj=str(img)))
        for rdir in sorted(qd.glob("renders_r*")):
            for himg in sorted(rdir.glob("*_hero_*.jpg")):
                ops.append(CommitOperationAdd(path_in_repo=f"qa_renders/{sid}/{rdir.name}/{himg.name}", path_or_fileobj=str(himg)))
        rep = qd / "audit_report.json"
        if rep.exists():
            ops.append(CommitOperationAdd(path_in_repo=f"qa_renders/{sid}/audit_report.json", path_or_fileobj=str(rep)))

    if not ops:
        print(f"[hf:{HF_BERN_REPO}] Nothing to sync.", flush=True)
        return
    commit_in_batches(api, HF_BERN_REPO, ops, f"Sync Bern 1:1 assets ({sector or 'all'})", batch_size=120)


def merge_into_live_drivesim_landmarks(api: HfApi) -> None:
    """Safely merge verified Bern entries into `drivesim/landmarks` preserving 100% of
    existing non-Bern (Baunatal/Kassel) entries with zero mask overlap!"""
    bern_doc = json.loads((META / "landmarks_bern.json").read_text(encoding="utf-8"))
    bern_entries = bern_doc.get("buildings") or []
    if not bern_entries:
        raise RuntimeError("landmarks_bern.json has 0 entries — refusing to merge!")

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
        if b.get("region") != "ch-bern"
        and not str(b.get("sectorId", "")).startswith("BN-")
        and not str(b.get("id", "")).startswith(("bn0", "bern_"))
    ]
    print(f"[merge] Preserved {len(preserved)} existing non-Bern entries; adding {len(bern_entries)} Bern entries", flush=True)

    # Sanity-verify Bern entries are strictly in Bern coordinates (> 100 km from Baunatal/Kassel)
    for b in bern_entries:
        if float(b.get("x", 0.0)) > -50000.0 or float(b.get("z", 0.0)) < 200000.0:
            raise RuntimeError(f"Suspicious non-Bern coordinates in entry {b.get('id')}: ({b.get('x')}, {b.get('z')})")

    # Upload all referenced Bern GLBs in atomic batches FIRST so live game never sees a dangling URL!
    needed_glbs = sorted({Path(b["glb"]).name for b in bern_entries if b.get("glb") and Path(b["glb"]).name not in NATIVE_TREES})
    glb_ops: list[CommitOperationAdd] = []
    for fname in needed_glbs:
        fp = QA_LM_DIR / fname
        if not fp.exists():
            raise RuntimeError(f"Missing Bern GLB before live publish: {fp}")
        glb_ops.append(CommitOperationAdd(path_in_repo=f"landmarks/{fname}", path_or_fileobj=str(fp)))

    commit_in_batches(api, HF_LIVE_REPO, glb_ops, "Publish verified ch-bern 1:1 landmark GLBs", batch_size=120)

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
    ap.add_argument("--skip-hf", action="store_true", help="Skip HuggingFace bern-1to1 sync")
    ap.add_argument("--upload-gdrive-meta", action="store_true", help="Upload metadata files to Google Drive metadata folder")
    ap.add_argument("--upload-gdrive-qa", action="store_true", help="Upload QA comparison sheets to Google Drive qa_renders folder")
    ap.add_argument("--merge-live-landmarks", action="store_true", help="Safely merge verified Bern entries into live drivesim/landmarks")
    args = ap.parse_args()

    api = HfApi()
    if not args.skip_hf:
        sync_to_hf_bern(api, sector=args.sector)

    if args.upload_gdrive_meta:
        for fname in ("bern_sectors.json", "landmarks_bern.json", "global_audit_report.json", "archive_state.json", "supplemental_videos.json"):
            fp = META / fname
            if fp.exists():
                upload_gdrive_retry(fp, GDRIVE_META_FOLDER)

    if args.upload_gdrive_qa:
        import shutil, tempfile
        qa_targets = [SECTORS_DIR / args.sector / "qa"] if args.sector else sorted(SECTORS_DIR.glob("BN-*/qa"))
        with tempfile.TemporaryDirectory(prefix="bern_gdrive_qa_") as td:
            td_p = Path(td)
            for qd in qa_targets:
                sid = qd.parent.name
                # Upload latest round comparison sheets with unique sector-prefixed names
                for kind in ("qa_sbs_round", "qa_overview_round"):
                    matches = sorted(qd.glob(f"{kind}*.jpg"))
                    if matches:
                        latest = matches[-1]
                        staged = td_p / f"{sid}_{latest.name}"
                        shutil.copy2(latest, staged)
                        upload_gdrive_retry(staged, GDRIVE_QA_FOLDER)

    if args.merge_live_landmarks:
        merge_into_live_drivesim_landmarks(api)


if __name__ == "__main__":
    main()
