#!/usr/bin/env python3
"""Rehearse a talk, reveal one answer, or derive the original slide order for a block move."""

import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path

FIELDS = ("title", "screen", "answer", "visual", "notes", "next", "source")


def sequence(plan, blocks=None):
    """Number pages before moving blocks. Never separate a problem from its response."""
    if not isinstance(plan, dict) or not isinstance(plan.get("sections"), list):
        raise ValueError("Provide a list of sections")
    grouped = {}
    number = 0
    for section in plan["sections"]:
        if not isinstance(section, dict):
            raise ValueError("Each section needs an id and slides")
        name = section.get("id")
        if not isinstance(name, str) or not re.fullmatch(r"[\w.-]+", name):
            raise ValueError(
                "Section ids use letters, digits, dots, underscores or hyphens"
            )
        if name in grouped:
            raise ValueError(f"Duplicate section id {name!r}")
        slides = section.get("slides")
        if not isinstance(slides, list) or not slides:
            raise ValueError(f"Empty section {name!r}")
        grouped[name] = []
        for slide in slides:
            number += 1
            if not isinstance(slide, dict) or set(slide) - set(FIELDS) - {"seconds"}:
                raise ValueError(f"Check field names on slide {number}")
            if any(not isinstance(slide.get(k, ""), str) for k in FIELDS):
                raise ValueError(f"Expected text on slide {number}")
            if not slide.get("title", "").strip():
                raise ValueError(f"Missing title on slide {number}")
            seconds = slide.get("seconds", 0)
            if type(seconds) is not int or seconds < 0:
                raise ValueError(f"Use non-negative whole seconds on slide {number}")
            grouped[name].append((number, name, slide))
    if not number:
        raise ValueError("Add at least one section")
    order = list(grouped) if blocks is None else [k.strip() for k in blocks.split(",")]
    if len(order) != len(grouped) or set(order) != set(grouped):
        raise ValueError("List each section id exactly once")
    return [row for name in order for row in grouped[name]]


def label(text, limit):
    """Keep input in one literal text field when emitting dynamic-whiteboard syntax."""
    value = " ".join(text.split())
    value = value.translate(str.maketrans("|\\@*~_{}", "｜＼＠＊～＿｛｝"))
    value = value.replace("//", "／／")
    if value.startswith(("=", "->", "<-", "-", "+", "#")):
        value = "· " + value
    if re.match(r"^(?:o|b|w|p|i|img|cam|blob|arc)\s", value):
        value = "· " + value
    units = sum(
        2 if unicodedata.east_asian_width(c) in ("F", "W") else 1 for c in value
    )
    if units > limit:
        raise ValueError("Shorten the board label or use the text view")
    return value


def render(rows, view="audience", page=None, reveal=False):
    if view == "order":
        if page is not None or reveal:
            raise ValueError("Order requires the complete plan")
        return ",".join(str(n) for n, _, _ in rows)
    if (view == "board" or reveal) and page is None:
        raise ValueError("Select a single page with --page")
    if page is not None and not 1 <= page <= len(rows):
        raise ValueError(f"Choose a page between 1 and {len(rows)}")
    if reveal and view == "speaker":
        raise ValueError("Speaker view already includes answers")

    output = []
    for i, (original, section, slide) in enumerate(rows, 1):
        if page is not None and i != page:
            continue
        title = slide["title"].strip()
        screen = slide.get("screen", "").strip()
        answer = slide.get("answer", "").strip()
        if view == "board":
            output = [
                f"== {i:02} | blend",
                f"{label(title, 42)} | 8,14 l heavy w:84 @q{original}",
            ]
            if screen:
                output.append(f"{label(screen, 68)} | 8,42 m w:84 @e{original}")
            if reveal and answer:
                output.append(
                    f"{label(answer, 58)} | 8,68 m orange heavy w:84 @a{original}"
                )
            return "\n".join(output)
        if view == "speaker":
            output.append(f"{i:02}  {title}  [{section} · original {original}]")
            for key in (
                "visual",
                "screen",
                "answer",
                "notes",
                "next",
                "source",
                "seconds",
            ):
                if slide.get(key):
                    output.append(f"    {key}  {slide[key]}")
        else:
            output.append(f"{i:02}  {title}")
            if screen:
                output.append(screen)
            if reveal and answer:
                output.append(answer)
        output.append("")
    if view == "speaker" and page is None:
        durations = [s.get("seconds", 0) for _, _, s in rows]
        if any(durations):
            total = sum(durations)
            output.append(
                f"Planned {total // 60}:{total % 60:02} · untimed pages {durations.count(0)}"
            )
    return "\n".join(output).rstrip()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("plan", help="UTF-8 JSON plan, or - for standard input")
    p.add_argument(
        "--view", choices=("audience", "speaker", "board", "order"), default="audience"
    )
    p.add_argument(
        "--blocks", help="All section ids in their new order, separated by commas"
    )
    p.add_argument("--page", type=int, help="One-based position after moving sections")
    p.add_argument("--reveal", action="store_true", help="Show this page's answer")
    a = p.parse_args()
    try:
        text = (
            sys.stdin.read()
            if a.plan == "-"
            else Path(a.plan).read_text(encoding="utf-8-sig")
        )
        rows = sequence(json.loads(text), a.blocks)
        print(render(rows, a.view, a.page, a.reveal))
    except (ValueError, OSError, RecursionError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
