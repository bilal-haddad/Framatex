"""Cache pinned Parquet snapshots with integrity checks and a resumable inventory."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import subprocess

import pyarrow.parquet as pq
import requests

from corpus import COMPANY, COMPANY_TYPES, SINABIS


def inventory(source, folder):
    repo, revision, _ = source
    response = requests.get(f"https://huggingface.co/api/datasets/{repo}/tree/{revision}/{folder}", timeout=30)
    response.raise_for_status()
    return [entry | {"repo": repo, "revision": revision, "folder": folder}
            for entry in response.json() if entry["path"].endswith(".parquet")]


def verify(path, entry):
    if not path.is_file() or path.stat().st_size != entry["size"]:
        return False
    expected = (entry.get("lfs") or {}).get("oid")
    if expected:
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                return False
    try:
        pq.ParquetFile(path)
    except (OSError, ValueError):
        return False
    return True


def download(root, entry):
    repo, revision, remote = (entry[k] for k in ("repo", "revision", "path"))
    local = root / repo / revision / remote
    local.parent.mkdir(parents=True, exist_ok=True)
    if not verify(local, entry):
        partial = local.with_suffix(".part")
        if partial.exists() and partial.stat().st_size >= entry["size"]:
            partial.unlink()
        url = f"https://huggingface.co/datasets/{repo}/resolve/{revision}/{remote}?download=true"
        command = ["curl", "--fail", "--silent", "--show-error", "--location", "--connect-timeout", "15",
                   "--max-time", "120", "--retry", "2", "--retry-delay", "1",
                   "--continue-at", "-", "--output", str(partial), url]
        completed = subprocess.run(command, capture_output=True)
        if completed.returncode:
            return entry | {"status": "missing", "curl_exit": completed.returncode}
        if not verify(partial, entry):
            return entry | {"status": "rejected"}
        partial.replace(local)
    return entry | {"status": "validated", "local": str(local)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("--company-shards", type=int, default=0,
                        help="Keep this many of the smallest shards per type and source split")
    args = parser.parse_args()
    entries, skipped = [], []
    for kind in COMPANY_TYPES:
        paths = inventory(COMPANY, f"data/{kind}")
        for split in ("train", "validation", "test"):
            group = sorted((p for p in paths if p["path"].split("/")[-1].startswith(split + "-")),
                           key=lambda p: (p["size"], p["path"]))
            count = args.company_shards or len(group)
            entries.extend(group[:count])
            skipped.extend(p | {"status": "not_selected"} for p in group[count:])
    entries.extend(inventory(SINABIS, "data"))
    args.cache.mkdir(parents=True, exist_ok=True)
    with (args.cache / "files.jsonl").open("w") as manifest, ThreadPoolExecutor(max_workers=6) as executor:
        for entry in skipped:
            manifest.write(json.dumps(entry) + "\n")
        for entry in executor.map(lambda item: download(args.cache.resolve(), item), entries):
            manifest.write(json.dumps(entry) + "\n")
            manifest.flush()
            print(entry["status"], entry["path"], flush=True)


if __name__ == "__main__":
    main()
