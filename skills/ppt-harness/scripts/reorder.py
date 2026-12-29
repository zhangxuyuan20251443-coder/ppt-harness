#!/usr/bin/env python3
"""Reorder the main slide list into a new PPTX and compare all slide dependencies."""

import argparse
import copy
import json
import shutil
import sys
import tempfile
import xml.parsers.expat as expat
from pathlib import Path
from zipfile import BadZipFile, ZipFile

# Use the checker shipped with this skill even when invoked with python -I.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import check  # noqa: E402


def move_ids(data, order):
    """Move whole XML elements, preserving namespaces, whitespace and extension data."""
    data.decode("utf-8-sig")
    parser = expat.ParserCreate(namespace_separator=" ")
    stack, spans = [], []

    def start(name, attrs):
        tag = name.split(" ")[-1]
        if tag in {"sectionLst", "custShowLst"}:
            raise ValueError(
                "Named sections or custom shows require a presentation editor"
            )
        if stack == ["presentation", "sldIdLst"]:
            if tag != "sldId":
                raise ValueError("Unsupported element in slide list")
            spans.append([parser.CurrentByteIndex])
        stack.append(tag)

    def end(name):
        if stack == ["presentation", "sldIdLst", "sldId"]:
            pos = parser.CurrentByteIndex
            # For self-closing nodes Expat is already at the next sibling or parent.
            if data[pos : pos + 2] == b"</":
                finish = data.index(b">", pos)
                if data[pos + 2 : finish].strip().split(b":")[-1] == b"sldId":
                    pos = finish + 1
            spans[-1].append(pos)
        stack.pop()

    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.Parse(data, True)
    if sorted(order) != list(range(1, len(spans) + 1)):
        raise ValueError("List every original slide number exactly once")
    chunks, cursor = [], 0
    for (left, right), index in zip(spans, order):
        old_start, old_end = spans[index - 1]
        chunks.extend([data[cursor:left], data[old_start:old_end]])
        cursor = right
    return b"".join(chunks) + data[cursor:]


def rewrite(source, temp, order):
    with ZipFile(source) as zin:
        if any(
            n.lower().startswith("_xmlsignatures/")
            or n.lower().endswith("vbaproject.bin")
            for n in zin.namelist()
        ):
            raise ValueError(
                "Keep signed or macro-enabled files in their native editor"
            )
        if "ppt/presProps.xml" in zin.namelist():
            _, props = check.parse_part(zin, "ppt/presProps.xml")
            if props.find(".//{*}sldRg") is not None:
                raise ValueError("Presentation has a custom slide range")
        replaced = move_ids(zin.read(check.SLIDE), order)
        with ZipFile(temp, "x") as zout:
            zout.comment = zin.comment
            for info in zin.infolist():
                part = copy.copy(info)
                if info.filename == check.SLIDE:
                    zout.writestr(part, replaced)
                else:
                    with zin.open(info) as src, zout.open(part, "w") as dst:
                        shutil.copyfileobj(src, dst, 1024 * 1024)


def reorder(source, dest, spec):
    if any(p.suffix.lower() != ".pptx" for p in (source, dest)):
        raise ValueError("Choose two .pptx paths")
    if dest.exists() or dest.is_symlink():
        raise FileExistsError(f"Choose a new output path: {dest}")
    base = check.read_deck(source, compare=True)
    if base["errors"]:
        raise ValueError(base["errors"][0])
    order = check.expand(spec, base["pages"])
    if len(order) != base["pages"]:
        raise ValueError("Include hidden pages and list each original slide once")
    with tempfile.TemporaryDirectory(dir=dest.parent) as folder:
        temp = Path(folder) / "output.pptx"
        rewrite(source, temp, order)
        new = check.read_deck(temp, compare=True)
        check.compare_decks(new, base, None, spec)
        if new["errors"]:
            raise ValueError(new["errors"][0])
        with temp.open("rb") as src, dest.open("xb") as dst:
            try:
                shutil.copyfileobj(src, dst, 1024 * 1024)
                dst.flush()
            except BaseException:
                dst.close()
                dest.unlink(missing_ok=True)
                raise
    return {
        "pages": len(order),
        "order": order,
        "changed_slides": new["changes"],
        "warnings": new["warnings"],
        "output": str(dest),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path, help="New path, never overwritten")
    parser.add_argument(
        "--order", required=True, help="Original positions, e.g. 1,4-5,2-3,6"
    )
    args = parser.parse_args()
    try:
        result = reorder(args.source, args.output, args.order)
    except (
        OSError,
        ValueError,
        RuntimeError,
        BadZipFile,
        TypeError,
        expat.ExpatError,
        OverflowError,
    ) as exc:
        parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
