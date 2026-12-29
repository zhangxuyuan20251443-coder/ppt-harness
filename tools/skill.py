#!/usr/bin/env python3
"""Install or package the portable PPT Harness skill. Copy only its declared files."""

import argparse
import hashlib
import os
import shutil
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
NAME = "ppt-harness"
FILES = (
    "SKILL.md",
    "agents/openai.yaml",
    "references/白板排演.md",
    "references/画面与讲稿.md",
    "references/镜头与媒体.md",
    "references/改稿与验收.md",
    "scripts/story.py",
    "scripts/reorder.py",
    "scripts/check.py",
    "LICENSE",
)


def contents(root=ROOT):
    result = {}
    for name in FILES:
        path = root / "LICENSE" if name == "LICENSE" else root / "skills" / NAME / name
        if path.resolve() != path.absolute() or not path.is_file():
            raise ValueError(f"Missing file or symlink in skill: {name}")
        data = path.read_bytes()
        if not data.decode("utf-8").strip():
            raise ValueError(f"Empty file in skill: {name}")
        result[name] = data
    return result


def install(parent):
    items = contents()
    out = parent.expanduser() / NAME
    if out.is_symlink() or out.exists():
        raise FileExistsError(
            f"{out} already exists. Choose a separate skills directory."
        )
    out.mkdir(parents=True, exist_ok=False)
    try:
        for name, data in items.items():
            target = out / name
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as handle:
                handle.write(data)
    except BaseException:
        shutil.rmtree(out)
        raise
    return out


def pack(out):
    if out.suffix.lower() != ".zip":
        raise ValueError("Choose a .zip output")
    items = contents()
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("xb") as handle:
        try:
            with ZipFile(handle, "w") as archive:
                for name, data in items.items():
                    info = ZipInfo(f"{NAME}/{name}")
                    info.create_system = 3
                    info.external_attr = 0o100644 << 16
                    archive.writestr(
                        info, data, compress_type=ZIP_DEFLATED, compresslevel=9
                    )
        except BaseException:
            handle.close()
            out.unlink(missing_ok=True)
            raise
    return hashlib.sha256(out.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="cmd", required=True)
    add = commands.add_parser(
        "install", help="Install to a new skill directory, never overwrite"
    )
    home = Path(os.getenv("CODEX_HOME") or Path.home() / ".codex")
    add.add_argument("--skills-dir", type=Path, default=home / "skills")
    dist = commands.add_parser("pack", help="Build the standalone ZIP")
    dist.add_argument("--out", type=Path, default=ROOT / "dist" / f"{NAME}.zip")
    args = parser.parse_args()
    try:
        if args.cmd == "install":
            print(install(args.skills_dir))
        else:
            print(pack(args.out), args.out.name)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
