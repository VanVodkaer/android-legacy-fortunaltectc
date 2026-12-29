#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Recreate a historical source-only directory layout. This never runs archived commands."""

import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify import ROOT, load, local, require, sha  # noqa: E402


def plan(name, dest):
    rows = load("manifests/layouts.json")[name]
    result = []
    targets = set()
    for rel, source in rows.items():
        require(rel.casefold() not in targets, "case collision " + rel)
        targets.add(rel.casefold())
        src = local(ROOT, source)
        require(src.is_file(), f"missing {source}")
        result.append((src, local(dest, rel)))
    return result


def revisions():
    """Reconstruct early variations in isolation. No Git index or existing checkout is used."""
    folder = "legacy/research/revisions/"
    index = load(folder + "index.json")
    records = index["files"]
    targets = {name for name in records}
    data = {}
    seen = set()
    with tempfile.TemporaryDirectory(prefix="ctc-revisions-") as temp:
        stage = Path(temp).resolve()
        for name, spec in records.items():
            source = local(ROOT, spec["base"])
            require(sha(source) == spec["before"], f"changed base {source}")
            dest = local(stage, name)
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open("xb") as file:
                file.write(source.read_bytes())

        # Each combined diff uses the same safe file paths on both sides.
        # Keep any surrounding Git checkout, index and configuration out of it.
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
        env.update(GIT_CEILING_DIRECTORIES=str(stage.parent), GIT_CONFIG_NOSYSTEM="1",
                   GIT_CONFIG_GLOBAL=os.devnull)
        for name, expected in index["patches"].items():
            path = local(ROOT, folder + name)
            require(sha(path) == expected, f"changed patch {name}")
            subprocess.run(["git", "apply", "--no-index", "--whitespace=nowarn", "-p1", "-"],
                           input=path.read_bytes(), cwd=stage, env=env, check=True)
        outputs = {p.relative_to(stage).as_posix() for p in stage.rglob("*")
                   if p.is_file() or p.is_symlink()}
        require(outputs == targets, "unexpected revision output")
        for name, spec in records.items():
            f = local(stage, name)
            require(sha(f) == spec["after"], f"revision mismatch {name}")
            content = f.read_bytes()
            for rel in [name, *spec["aliases"]]:
                local(stage, rel)
                require(rel.casefold() not in seen, f"duplicate path {rel}")
                seen.add(rel.casefold())
                data[rel] = content
    return data


def export(name, dest):
    require(dest.parent.is_dir() and not dest.exists() and not dest.is_symlink(),
            "choose a new directory with an existing parent")
    require(dest == dest.resolve() and not dest.is_relative_to(ROOT),
            "use a directory outside the project, without links")
    if name == "revisions":
        items = [(content, local(dest, rel)) for rel, content in revisions().items()]
    else:
        items = [(src.read_bytes(), target) for src, target in plan(name, dest)]
    dest.mkdir()
    for content, target in items:
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as handle:
            handle.write(content)
        require(target.read_bytes() == content, target)
    print(f"PASS {name} {len(items)} files in {dest}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", choices=("fb1", "hw1", "c4.2", "c4.3", "lab", "a53", "revisions"))
    parser.add_argument("output", type=Path, help="New folder outside this repository")
    args = parser.parse_args()
    try:
        export(args.name, args.output.absolute())
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        sys.exit(f"ERROR {exc}")
