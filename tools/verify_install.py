#!/usr/bin/env python3
"""Verify an installed external-agents skill against its manifest and a Git commit or tag (read-only).

  py -3.13 -I -B tools/verify_install.py --target <installed skill folder> --ref <commit or tag> [--repo <checkout>]

--repo defaults to the checkout this script belongs to (the parent of tools/), so a fresh clone can
verify an installation without any local evidence or records.

Checks: every manifest file exists with the manifest's SHA-256; every manifest digest equals the file at
<ref>:src/external-agents; no file is missing from the manifest or extra on disk; no bytecode folders.
Also prints the package fingerprint: the SHA-256 of the lines "<sha256>  <path>\\n" of the manifest's files,
sorted by path. It is fixed for a package; the manifest's own SHA-256 changes with every installation
(time and source folder). Prints one JSON object; exit 0 only if everything matches, 1 otherwise.

Moved into the repository in Phase 4D from the local evidence of the 0.11.2 cycle; only the default
--repo changed (it named one machine's checkout).
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import subprocess
import sys
import tarfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def main() -> int:
    p = argparse.ArgumentParser(description="Verify an installed external-agents skill against a Git ref.")
    p.add_argument("--target", required=True, help="the installed skill folder (holds .install-manifest.json)")
    p.add_argument("--ref", required=True, help="the commit or tag whose src/external-agents was installed")
    p.add_argument("--repo", default=str(REPO), help="the PaperCopter checkout holding --ref (default: this one)")
    a = p.parse_args()
    target = Path(a.target)
    manifest = json.loads((target / ".install-manifest.json").read_text(encoding="utf-8"))
    raw = subprocess.run(["git", "archive", "--format=tar", a.ref, "src/external-agents"], cwd=a.repo,
                         capture_output=True, check=True).stdout
    with tarfile.open(fileobj=io.BytesIO(raw)) as tf:
        want = {m.name[len("src/external-agents/"):]: hashlib.sha256(tf.extractfile(m).read()).hexdigest()
                for m in tf.getmembers() if m.isfile() and "__pycache__" not in m.name}
    files = manifest["files"]
    mismatched = [f for f, h in files.items()
                  if not (target / f).is_file() or hashlib.sha256((target / f).read_bytes()).hexdigest() != h
                  or want.get(f) != h]
    on_disk = {q.relative_to(target).as_posix() for q in target.rglob("*")
               if q.is_file() and "__pycache__" not in q.parts} - {".install-manifest.json"}
    out = {"target": str(target), "ref": a.ref, "version": manifest.get("version"), "files": len(files),
           "installed_at": manifest.get("installed_at"), "source": manifest.get("source"),
           "manifest_sha256": hashlib.sha256((target / ".install-manifest.json").read_bytes()).hexdigest(),
           "package_fingerprint": hashlib.sha256("".join(f"{h}  {f}\n" for f, h in sorted(files.items()))
                                                 .encode("utf-8")).hexdigest(),
           "mismatched": mismatched, "not_installed": sorted(set(want) - set(files)),
           "not_in_ref": sorted(set(files) - set(want)), "unmanaged": sorted(on_disk - set(files)),
           "bytecode": sorted(str(q.relative_to(target)) for q in target.rglob("__pycache__"))}
    out["ok"] = not any(out[k] for k in ("mismatched", "not_installed", "not_in_ref", "unmanaged", "bytecode"))
    print(json.dumps(out, indent=2))
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.exit(main())
