"""Persistent copy of the raw data, outside the GitHub Actions cache.

Why: the Actions cache is evicted after 7 days without use and when the repository passes
10 GB, and it can be deleted by hand. Two files in it cannot be downloaded again:
    data/raw/listed_<c>.csv       every listed futures contract, archived daily (expired months
                                  are gone from Yahoo), the base for a contract-by-contract hedge
    data/raw/cepea_<c>_store.csv  CEPEA history grown one widget value a day
So each run also copies data/raw/ to a PRIVATE git repository (third-party data is not
redistributed). Git keeps every day's version; a tag snapshot-YYYY-MM marks each month.

    restore <dir>   merge the backup in <dir> into data/raw/ (before the update)
    save <dir>      write data/raw/ into <dir> (after the update), refusing to shrink an archive

Archives (listed_*, cepea_*_store, run_log) are merged row by row: union of backup and local,
local wins on the same key. Re-downloadable files (futures, PTAX, CFTC) are only copied from the
backup when missing locally, so a failed download can still fall back to the last good copy.

Run: python -m src.persist restore backup/   |   python -m src.persist save backup/
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
from pathlib import Path

import pandas as pd

from .fetch import RAW

# file pattern -> key columns (archives) or None (plain copy)
ARCHIVES = {"listed_*.csv": ["date", "contract"], "cepea_*_store.csv": ["date"], "run_log.csv": ["run_utc"]}
COPIES = ["futures_*_ohlcv.csv", "futures_*.csv", "ptax.csv", "cdi.csv", "usd_3m.csv", "cot_*.csv", "integrity_last.json"]
SUBDIR = "data"


class ShrinkError(RuntimeError):
    pass


def _key_cols(name: str) -> list[str] | None:
    for pat, keys in ARCHIVES.items():
        if Path(name).match(pat):
            return keys
    return None


def merge_frames(backup: pd.DataFrame, local: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    """Union on `keys`, local rows win. Columns of both are kept."""
    both = pd.concat([backup, local], ignore_index=True)
    both = both.drop_duplicates(keys, keep="last")
    return both.sort_values(keys[::-1] if len(keys) > 1 else keys).reset_index(drop=True)


def _read(p: Path) -> pd.DataFrame:
    return pd.read_csv(p, dtype={"date": str, "run_utc": str, "contract": str})


def _files(folder: Path) -> list[Path]:
    pats = list(ARCHIVES) + COPIES
    return sorted({p for pat in pats for p in folder.glob(pat)})


def restore(backup_dir: Path, raw: Path = RAW) -> dict:
    src = Path(backup_dir) / SUBDIR
    raw.mkdir(parents=True, exist_ok=True)
    out = {}
    for p in _files(src):
        dst = raw / p.name
        keys = _key_cols(p.name)
        if keys and dst.exists():
            merged = merge_frames(_read(p), _read(dst), keys)
            merged.to_csv(dst, index=False)
            out[p.name] = f"merged ({len(merged)} rows)"
        elif not dst.exists():
            shutil.copy2(p, dst)
            out[p.name] = "copied from backup"
        else:
            out[p.name] = "kept local"
    return out


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()[:16]


def save(backup_dir: Path, raw: Path = RAW) -> dict:
    """Copy data/raw/ into the backup folder. Archives are merged with what the backup already
    has, and the save stops (ShrinkError) if any archive would end up with fewer rows."""
    dst_dir = Path(backup_dir) / SUBDIR
    dst_dir.mkdir(parents=True, exist_ok=True)
    manifest = {}
    for p in _files(raw):
        dst = dst_dir / p.name
        keys = _key_cols(p.name)
        if keys and dst.exists():
            old = _read(dst)
            merged = merge_frames(old, _read(p), keys)
            if len(merged) < len(old):
                raise ShrinkError(f"{p.name}: {len(old)} rows in backup, {len(merged)} after merge")
            merged.to_csv(dst, index=False)
        else:
            shutil.copy2(p, dst)
        if p.suffix != ".csv":
            manifest[p.name] = {"sha256_16": _sha(dst)}
            continue
        df = _read(dst)
        manifest[p.name] = {"rows": len(df), "sha256_16": _sha(dst),
                            "last": str(df["date"].max())[:10] if "date" in df else None}
    (Path(backup_dir) / "MANIFEST.json").write_text(json.dumps(manifest, indent=1))
    return manifest


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("restore", "save"):
        sys.exit(__doc__)
    fn = restore if sys.argv[1] == "restore" else save
    print(json.dumps(fn(Path(sys.argv[2])), indent=1))
