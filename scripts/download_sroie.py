"""Download SROIE into data/raw/ (gitignored).

1. HF mirror `jsdnrs/ICDAR2019-SROIE` (parquet: images + entities) -> data/raw/sroie
2. docTR SROIE zips (original box annotations with complete text) -> data/raw/sroie_doctr
   The mirror's `words` lose everything after the first comma (ADR-010), so line text comes
   from (2). Zips are verified against the sha256 published in docTR's source.
"""

import hashlib
import urllib.request
from pathlib import Path

from huggingface_hub import snapshot_download

ROOT = Path(__file__).resolve().parents[1] / "data" / "raw"
REPO_ID = "jsdnrs/ICDAR2019-SROIE"
DOCTR_BASE = "https://doctr-static.mindee.com/models?id=v0.1.1/{name}&src=0"
DOCTR_ZIPS = {  # name -> sha256, from doctr/datasets/sroie.py
    "sroie2019_train_task1.zip": "d4fa9e60abb03500d83299c845b9c87fd9c9430d1aeac96b83c5d0bb0ab27f6f",
    "sroie2019_test.zip": "41b3c746a20226fddc80d86d4b2a903d43b5be4f521dd1bbe759dbf8844745e2",
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download_mirror() -> None:
    target = ROOT / "sroie"
    target.mkdir(parents=True, exist_ok=True)
    path = snapshot_download(repo_id=REPO_ID, repo_type="dataset", local_dir=target)
    print(f"Mirror downloaded to: {path}")


def download_doctr_zips() -> None:
    target = ROOT / "sroie_doctr"
    target.mkdir(parents=True, exist_ok=True)
    for name, expected in DOCTR_ZIPS.items():
        path = target / name
        if not path.exists():
            print(f"Downloading {name} ...")
            urllib.request.urlretrieve(DOCTR_BASE.format(name=name), path)
        actual = sha256(path)
        if actual != expected:
            raise SystemExit(f"sha256 mismatch for {path}: {actual} != {expected}")
        print(f"OK {path} ({path.stat().st_size / 2**20:.0f} MB, sha256 verified)")


def main() -> None:
    download_mirror()
    download_doctr_zips()


if __name__ == "__main__":
    main()
