"""Pinned MuSiQue Full dev replay; never emit dataset or model texts by default."""
import argparse
import json
import os
from pathlib import Path

from dataset import HERE, ROOT, file_sha, load, plans, select
from rag_foundation.corpus import canonical_json
from text_pilot import FLAGS, live

LOCK = HERE / "live.lock.json"


def verify_lock():
    lock = json.loads(LOCK.read_bytes())
    if lock["server_flags"] != list(FLAGS) or any(
        file_sha(ROOT / path) != sha for path, sha in lock["inputs"].items()
    ):
        raise ValueError("locked protocol inputs changed")
    return file_sha(LOCK)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--dataset", type=Path, required=True)
    modes = cli.add_mutually_exclusive_group(required=True)
    modes.add_argument("--select", action="store_true")
    modes.add_argument("--plan", action="store_true")
    modes.add_argument("--check", action="store_true")
    modes.add_argument("--assets", type=Path)
    cli.add_argument("--private-receipt", type=Path,
                     help="explicit new path outside the project, for local raw receipt only")
    args = cli.parse_args()
    target = args.private_receipt.resolve() if args.private_receipt else None
    if target and (not args.assets or target.is_relative_to(ROOT) or target.exists()):
        cli.error("private receipt requires --assets and a new path outside the project")
    groups = load(args.dataset)
    if args.select:
        print(canonical_json(select(groups)), end="")
        return
    locked_sha = verify_lock()
    fixed = json.loads((HERE / "selection.json").read_bytes())
    report, packs, members = plans(groups, fixed)
    rendered = canonical_json(report)
    if args.check:
        if rendered.encode() != (HERE / "retrieval.json").read_bytes():
            raise ValueError("recorded no-text retrieval does not match replay")
        print("Frozen MuSiQue member-isolated retrieval trace matches.")
    elif args.assets:
        result, private = live(args.assets, groups, fixed, members, packs)
        if target:
            with open(target, "x", encoding="utf-8", opener=lambda path, flags: os.open(path, flags, 0o600)) as f:
                f.write(canonical_json(private))
        print(canonical_json({**result, "freeze_sha256": locked_sha,
                              "index_sha256": report["index_sha256"]}), end="")
    else:
        print(rendered, end="")


if __name__ == "__main__":
    main()
