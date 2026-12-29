#!/usr/bin/env python3
"""只读检查本地 PPTX 的放映顺序、资源、手写页码和约定修改范围。"""

import argparse
import hashlib
import json
import posixpath as pp
import re
import sys
import xml.etree.ElementTree as ET
import zlib
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.parse import unquote
from zipfile import BadZipFile, ZipFile

MEDIA = {"video", "audio", "media"}
NOTES_SKIP = {"dt", "ftr", "hdr", "sldNum", "sldImg"}
FOLIO = re.compile(r"^(\d{0,4})\s*[/／]\s*(\d{1,4})$")
SLIDE = "ppt/presentation.xml"


def local(tag):
    return tag.rsplit("}", 1)[-1]


def clean(s):
    return " ".join(s.split())


def words(el):
    return clean(
        " ".join(
            "".join(t.text or "" for t in p.findall(".//{*}t"))
            for p in el.findall(".//{*}p")
        )
    )


def role(sp):
    ph = sp.find("./{*}nvSpPr/{*}nvPr/{*}ph")
    meta = sp.find("./{*}nvSpPr/{*}cNvPr")
    return (
        ph.get("type", "obj") if ph is not None else "",
        meta.get("name", "") if meta is not None else "",
    )


def slide_text(root, number, total, width, height):
    candidates, marks = [], []
    for sp in root.findall(".//{*}sp"):
        text = words(sp)
        if not text:
            continue
        kind, name = role(sp)
        off = sp.find("./{*}spPr/{*}xfrm/{*}off")
        x, y = 0.0, 0.5
        if off is not None:
            x = int(off.get("x", "0")) / width
            y = int(off.get("y", "0")) / height
        font = max(
            [
                int(n.get("sz", "0")) / 100
                for n in sp.iter()
                if local(n.tag) in {"rPr", "defRPr"}
            ]
            or [0]
        )
        tag = re.search(r"页码|总页数|slide.?number|page.?number", name, re.I)
        match = FOLIO.fullmatch(text)
        if match and (
            tag or kind == "sldNum" or ((x > 0.72 or y > 0.84) and font <= 16)
        ):
            current, pages = match.groups()
            field = any(f.get("type") == "slidenum" for f in sp.findall(".//{*}fld"))
            if (current and not field and int(current) != number) or int(
                pages
            ) != total:
                marks.append(text)
            continue
        title = kind in {"title", "ctrTitle"} or name.lower() in {
            "title",
            "标题",
            "主标题",
        }
        if kind in NOTES_SKIP or tag:
            continue
        score = (200 if title else 0) + (36 if text.endswith(("?", "？")) else 0)
        score += min(font, 40) - 14 * y - max(len(text) - 30, 0) * 0.45
        if re.match(r"^[\d.%／/\s：:]+(?:套|组|人|户|米|年)?$", text):
            score -= 35
        candidates.append((score, text))
    best = (
        max(candidates, key=lambda t: t[0])[1] if candidates else "（图像或无标题页）"
    )
    return best[:58], marks


def page_refs(root):
    return {
        v
        for elem in root.iter()
        for k, v in elem.attrib.items()
        if "/relationships}" in k and local(k) in ("id", "embed", "link") and v
    }


def parse_part(z, name):
    data = z.read(name)
    if b"<!DOCTYPE" in data.replace(b"\0", b""):
        raise ValueError(f"不接受包含 DTD 的部件 {name}")
    try:
        return data, ET.fromstring(data)
    except (ET.ParseError, LookupError) as exc:
        raise ValueError(f"{name} 的 XML 无法解析，{exc}") from exc


def read_deck(path, compare=False):
    errors, warnings, parts, edges, digest = [], [], {}, {}, {}
    empty = set()
    size = path.stat().st_size
    with ZipFile(path) as z:
        names = [n for n in z.namelist() if not n.endswith("/")]
        paths = set(names)
        if (
            len(names) > 50000
            or sum(z.getinfo(n).file_size for n in names) > 8 * 1024**3
        ):
            raise ValueError("超出检查范围，最多 50000 个部件、8 GiB 解压数据")
        xml_sizes = [
            z.getinfo(n).file_size for n in names if n.endswith((".xml", ".rels"))
        ]
        if max(xml_sizes, default=0) > 32 * 1024**2 or sum(xml_sizes) > 256 * 1024**2:
            raise ValueError("超出检查范围，XML 单个最大 32 MiB、共 256 MiB")
        if len(names) != len(paths):
            raise ValueError("压缩包有重名部件")
        for must in ("[Content_Types].xml", "_rels/.rels", SLIDE):
            if must not in paths:
                raise ValueError("缺少 " + must)
        for n in names:
            # 读到末尾同时验证 ZIP 的 CRC。媒体分块读，避免整段视频进入内存。
            sha = hashlib.sha256()
            if not z.getinfo(n).file_size:
                empty.add(n)
            if n.endswith((".xml", ".rels")):
                data, root = parse_part(z, n)
                if compare:
                    sha.update(data)
                if n == "[Content_Types].xml" and local(root.tag) != "Types":
                    errors.append("文件类型清单无效")
                if (
                    n == SLIDE
                    or n.startswith(("ppt/slides/", "ppt/notesSlides/"))
                    and n.endswith(".xml")
                ):
                    parts[n] = root
                if n.endswith(".rels"):
                    folder, filename = pp.split(n)
                    owner = pp.join(pp.dirname(folder), filename[:-5])
                    for rel in root:
                        rid = rel.get("Id", "")
                        typ = rel.get("Type", "").rsplit("/", 1)[-1]
                        target = rel.get("Target", "")
                        external = rel.get("TargetMode") == "External"
                        if not rid or not typ or not target:
                            errors.append(f"{n} 存在不完整的关系记录")
                        if not external:
                            relpath = unquote(target.split("#")[0])
                            target = (
                                pp.normpath(pp.join(pp.dirname(owner), relpath)).lstrip(
                                    "/"
                                )
                                if relpath
                                else owner
                            )
                            if target not in paths:
                                errors.append(
                                    f"{owner or '包入口'} 的 {rid} 缺少目标 {target}"
                                )
                        if rid in edges.setdefault(owner, {}):
                            errors.append(f"{owner} 的关系编号 {rid} 重复")
                        edges[owner][rid] = (typ, target, external)
            else:
                with z.open(n) as stream:
                    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                        if compare:
                            sha.update(chunk)
            if compare:
                digest[n] = sha.hexdigest()

    def signature(start):
        # 只比较本页可达内容。跳过到其他幻灯片的链接和母版列举的兄弟版式。
        pending, reached = [start], set()
        while pending:
            n = pending.pop()
            if n in reached or n not in digest:
                continue
            reached.add(n)
            rel = pp.join(pp.dirname(n), "_rels", pp.basename(n) + ".rels")
            if rel in digest:
                reached.add(rel)
            for typ, target, ext in edges.get(n, {}).values():
                if (
                    not ext
                    and typ != "slide"
                    and not (typ == "slideLayout" and n.startswith("ppt/slideMasters/"))
                ):
                    pending.append(target)
        return {n: digest[n] for n in reached}

    entry = edges.get("", {}).values()
    if not any(
        t == "officeDocument" and name == SLIDE and not ext for t, name, ext in entry
    ):
        errors.append("包入口未正确指向演示文稿")
    pres = parts[SLIDE]
    if local(pres.tag) != "presentation":
        raise ValueError("演示文稿根节点无效")
    if pres.find("./{*}custShowLst") is not None:
        warnings.append("文稿包含自定义放映，检查按主序列计算")
    dim = pres.find("./{*}sldSz")
    wh = (
        (int(dim.get("cx")), int(dim.get("cy")))
        if dim is not None
        else (9144000, 6858000)
    )
    if min(wh) <= 0:
        raise ValueError("页面尺寸无效")
    order = pres.findall("./{*}sldIdLst/{*}sldId")
    if not order:
        raise ValueError("没有可读取的幻灯片")
    slides, seen, numbers = [], set(), set()
    total = len(order)
    for i, node in enumerate(order, 1):
        rid = next((v for k, v in node.attrib.items() if k.endswith("}id")), None)
        typ, name, ext = edges.get(SLIDE, {}).get(rid, ("", "", False))
        if ext or typ != "slide" or name not in parts or name in seen:
            raise ValueError(f"放映顺序第 {i} 项指向缺失或重复的幻灯片")
        seen.add(name)
        sid = node.get("id")
        if not sid or sid in numbers:
            errors.append(f"第 {i} 页缺失或重复幻灯片编号")
        numbers.add(sid)
        root = parts[name]
        links = edges.get(name, {})
        if local(root.tag) != "sld":
            errors.append(f"第 {i} 页根节点无效")
        refs = page_refs(root)
        for key in sorted(refs - set(links)):
            errors.append(f"第 {i} 页找不到关系 {key}")
        title, marks = slide_text(root, i, total, *wh)
        for mark in marks:
            warnings.append(f"第 {i} 页出现「{mark}」，核对全稿页码或分章编号")
        media, notes = set(), False
        for key, (typ, target, ext) in links.items():
            if typ == "notesSlide" and target in parts:
                notes = any(
                    role(sp)[0] not in NOTES_SKIP and words(sp)
                    for sp in parts[target].findall(".//{*}sp")
                )
            if typ == "image" and key in refs:
                if ext:
                    warnings.append(f"第 {i} 页含外部图片，离线显示需确认")
                elif target in empty:
                    errors.append(f"第 {i} 页图片为空，{target}")
            if typ in MEDIA and key in refs:
                if ext:
                    warnings.append(f"第 {i} 页有外链音视频，离线播放需确认")
                elif target in empty:
                    msg = f"第 {i} 页音视频为空，{target}"
                    if msg not in errors:
                        errors.append(msg)
                else:
                    if target in paths:
                        media.add(target)
        if (
            any(
                local(el.tag) in ("videoFile", "audioFile", "media")
                for el in root.iter()
            )
            and not media
        ):
            warnings.append(f"第 {i} 页媒体标记未匹配内嵌资源")
        slides.append(
            dict(
                page=i,
                title=title,
                part=name,
                notes=notes,
                media=sorted(media),
                timed=root.find(".//{*}timing") is not None,
                hidden=root.get("show") in {"0", "false"},
                folios=marks,
                _signature=signature(name) if compare else {},
            )
        )
    return dict(
        file=str(path),
        bytes=size,
        pages=total,
        size=wh,
        slides=slides,
        errors=list(dict.fromkeys(errors)),
        warnings=list(dict.fromkeys(warnings)),
        media_count=len({m for s in slides for m in s["media"]}),
    )


def expand(spec, count):
    items = []
    for span in spec.replace("，", ",").split(","):
        m = re.fullmatch(r"\s*(\d+)(?:\s*[-–]\s*(\d+))?\s*", span)
        if not m:
            raise ValueError(f"无效页码 {span!r}")
        a, b = int(m[1]), int(m[2] or m[1])
        if not 1 <= a <= b <= count:
            raise ValueError(f"页码应在 1 至 {count} 范围内且按升序表示区间")
        items.extend(range(a, b + 1))
    if len(items) != len(set(items)):
        raise ValueError("页码不能重复")
    return items


def compare_decks(deck, base, only, order):
    errors = deck["errors"]
    errors.extend("基准稿 " + msg for msg in base["errors"])
    if deck["size"] != base["size"]:
        errors.append("画布尺寸发生变化")
    n = base["pages"]
    mapping = expand(order, n) if order is not None else list(range(1, n + 1))
    if len(mapping) != n:
        raise ValueError("--order 应按新顺序列出每一个原始页码一次")
    allowed = set(expand(only, n)) if only is not None else set()
    if n != deck["pages"]:
        errors.append(f"页数从 {n} 变为 {deck['pages']}，无法逐页核对")
        return
    if only is not None:
        before = [row["part"] for row in base["slides"]]
        after = [row["part"] for row in deck["slides"]]
        if set(before) == set(after) and before != after:
            errors.append("主序列发生变化，局部修改请保持原页序")
    diffs = []
    for old, now in zip(mapping, deck["slides"]):
        a = base["slides"][old - 1]["_signature"]
        b = now["_signature"]
        changed = sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))
        if changed:
            diffs.append(dict(original=old, current=now["page"], parts=changed))
            if (order is not None or only is not None) and old not in allowed:
                errors.append(
                    f"原第 {old} 页与新第 {now['page']} 页存在约定外差异，例 {changed[0]}"
                )
    deck["changes"] = diffs


def run(args):
    deck = read_deck(args.file, args.base is not None)
    if args.base:
        compare_decks(deck, read_deck(args.base, True), args.only, args.order)
    if args.max_mb is not None:
        if not args.max_mb.is_finite() or args.max_mb <= 0:
            raise ValueError("体积上限应为正数")
        if Decimal(deck["bytes"]).scaleb(-6) >= args.max_mb:
            deck["errors"].append(f"体积未严格小于 {args.max_mb:g} MB")
    for row in deck["slides"]:
        del row["_signature"]
    return deck


def limit_number(value):
    try:
        return Decimal(value)
    except InvalidOperation as exc:
        raise argparse.ArgumentTypeError("MB 必须为数字") from exc


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("file", type=Path, help="待检查的本地 PPTX")
    p.add_argument("--outline", action="store_true", help="按实际顺序列出标题线索")
    p.add_argument("--json", action="store_true", help="向标准输出写 JSON，不保存文件")
    p.add_argument("--max-mb", type=limit_number, help="必须严格小于指定 MB，按十进制")
    p.add_argument("--base", type=Path, help="原稿。默认按位置列出差异")
    group = p.add_mutually_exclusive_group()
    group.add_argument("--only", help="允许修改的原始页码，例如 4,19-21")
    group.add_argument("--order", help="仅换序，原始页码按目标顺序列出，例如 1,4-6,2-3")
    args = p.parse_args()
    if (args.only is not None or args.order is not None) and not args.base:
        p.error("--only 和 --order 需指定 --base")
    try:
        result = run(args)
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        EOFError,
        RuntimeError,
        OverflowError,
        BadZipFile,
        zlib.error,
    ) as exc:
        print(
            json.dumps({"errors": [str(exc)]}, ensure_ascii=False)
            if args.json
            else f"无法检查，{exc}"
        )
        return 2
    if args.json:
        print(json.dumps(result, ensure_ascii=False))
    else:
        rows = result["slides"]
        print(f"{args.file.name}  ·  {len(rows)} 页  ·  {result['bytes'] / 1e6:.2f} MB")
        print(
            f"含备注 {sum(s['notes'] for s in rows)} 页，内嵌音视频 {result['media_count']} 个，"
            f"含时间轴 {sum(s['timed'] for s in rows)} 页，隐藏 {sum(s['hidden'] for s in rows)} 页"
        )
        if args.outline:
            for s in rows:
                flags = "".join(
                    [" [媒体]" if s["media"] else "", " [隐藏]" if s["hidden"] else ""]
                )
                print(f"{s['page']:02}  {s['title']}{flags}")
        if "changes" in result:
            changes = [str(diff["current"]) for diff in result["changes"]]
            print("对照后有部件差异的新页码  " + ("、".join(changes) or "无"))
        for typ, label in [("warnings", "复核"), ("errors", "异常")]:
            for msg in result[typ]:
                print(f"{label}  {msg}")
        print("检查仅覆盖本地文件结构，排版与实际放映需另行确认。")
    return 1 if result["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
