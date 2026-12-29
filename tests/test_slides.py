"""Small synthetic OPC parts exercise slide order, shared media and edit boundaries."""

import json
import subprocess
import sys
import tempfile
import unittest
import warnings
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "ppt-harness" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import check  # noqa: E402
import reorder  # noqa: E402

REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
NS = f'xmlns:p="urn:p" xmlns:a="urn:a" xmlns:r="{REL}"'
SLIDE = "ppt/presentation.xml"
NOTES = "ppt/notesSlides/notesSlide1.xml"
VIDEO = "ppt/media/clip.mp4"
PHOTO = "ppt/media/photo.png"
THEME = "ppt/theme/theme1.xml"
RELS = "ppt/slides/_rels/slide1.xml.rels"


def rels(*entries):
    body = "".join(
        f'<Relationship Id="{key}" Type="{REL}/{kind}" Target="{path}"/>'
        for key, kind, path in entries
    )
    return f"<Relationships>{body}</Relationships>"


def label(text, name="Title"):
    return (
        f'<p:sp><p:nvSpPr><p:cNvPr name="{name}"/></p:nvSpPr>'
        f"<p:txBody><a:p><a:r><a:t>{text}</a:t></a:r></a:p></p:txBody></p:sp>"
    )


def parts():
    return {
        "[Content_Types].xml": "<Types/>",
        "_rels/.rels": rels(("root", "officeDocument", SLIDE)),
        SLIDE: (
            f'<p:presentation {NS}><p:sldIdLst><p:sldId id="257" r:id="S1"/>'
            '<!--保留--><p:sldId id="293" r:id="S2"><p:extLst/></p:sldId>'
            '<p:sldId id="291" r:id="S3"/></p:sldIdLst></p:presentation>'
        ),
        "ppt/_rels/presentation.xml.rels": rels(
            ("S1", "slide", "slides/slide1.xml"),
            ("S2", "slide", "slides/slide3.xml"),
            ("S3", "slide", "slides/slide2.xml"),
        ),
        "ppt/slides/slide1.xml": (
            f"<p:sld {NS}>{label('One')}{label('01 / 03', '页码')}"
            '<a:videoFile r:link="v"/><a:blip r:embed="p"/><p:timing/></p:sld>'
        ),
        "ppt/slides/slide3.xml": f'<p:sld {NS} show="0">{label("Two")}<a:blip r:embed="p"/></p:sld>',
        "ppt/slides/slide2.xml": f"<p:sld {NS}>{label('Three')}</p:sld>",
        RELS: rels(
            ("n", "notesSlide", "../notesSlides/notesSlide1.xml"),
            ("v", "video", "../media/clip.mp4"),
            ("p", "image", "../media/photo.png"),
            ("l", "slideLayout", "../slideLayouts/a.xml"),
        ),
        "ppt/slides/_rels/slide3.xml.rels": rels(("p", "image", "../media/photo.png")),
        "ppt/slideLayouts/a.xml": "<layout/>",
        "ppt/slideLayouts/_rels/a.xml.rels": rels(
            ("m", "slideMaster", "../slideMasters/m.xml")
        ),
        "ppt/slideMasters/m.xml": "<master/>",
        "ppt/slideMasters/_rels/m.xml.rels": rels(
            ("th", "theme", "../theme/theme1.xml")
        ),
        THEME: "<theme/>",
        NOTES: f"<p:notes {NS}>{label('Private')}</p:notes>",
        "ppt/notesSlides/_rels/notesSlide1.xml.rels": rels(
            ("s", "slide", "../slides/slide1.xml")
        ),
        PHOTO: b"photo",
        VIDEO: b"clip",
    }


def write(path, items):
    with ZipFile(path, "w", compression=ZIP_DEFLATED) as z:
        for key, value in items.items():
            z.writestr(key, value)


class Deck(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.src = Path(tmp.name) / "before.pptx"
        self.dst = Path(tmp.name) / "after.pptx"
        self.data = parts()
        write(self.src, self.data)

    def compare(self, only="2", order=None):
        new = check.read_deck(self.dst, True)
        check.compare_decks(new, check.read_deck(self.src, True), only, order)
        return new

    def cli(self, *args):
        r = subprocess.run(
            [
                sys.executable,
                "-ISB",
                "-X",
                "utf8",
                str(SCRIPTS / "check.py"),
                *map(str, args),
                "--json",
            ],
            capture_output=True,
            encoding="utf-8",
        )
        return r.returncode, json.loads(r.stdout)

    def test_outline_uses_presentation_not_zip_order(self):
        code, deck = self.cli(self.src)
        self.assertEqual(code, 0)
        self.assertEqual([x["title"] for x in deck["slides"]], ["One", "Two", "Three"])
        self.assertTrue(deck["slides"][1]["hidden"])
        self.assertTrue(deck["slides"][0]["timed"])
        self.assertTrue(deck["slides"][0]["notes"])
        self.assertEqual(deck["media_count"], 1)
        self.assertFalse(deck["warnings"])

    def test_exact_reorder_and_reverse(self):
        old = self.src.read_bytes()
        report = reorder.reorder(self.src, self.dst, "2-3,1")
        self.assertEqual([], report["changed_slides"])
        self.assertTrue(report["warnings"])
        self.assertEqual(self.compare(None, "2,3,1")["errors"], [])
        self.assertTrue(self.compare(None, "1,2,3")["errors"])
        self.assertTrue(self.compare("1-3")["errors"])
        restored = self.dst.with_name("restored.pptx")
        reorder.reorder(self.dst, restored, "3,1-2")
        with (
            ZipFile(self.src) as src,
            ZipFile(self.dst) as dst,
            ZipFile(restored) as back,
        ):
            self.assertEqual(
                [x for x in src.namelist() if src.read(x) != dst.read(x)], [SLIDE]
            )
            self.assertEqual(
                {x: src.read(x) for x in src.namelist()},
                {x: back.read(x) for x in back.namelist()},
            )
        self.assertEqual(old, self.src.read_bytes())

    def test_reorder_fails_without_partial_output(self):
        for order in ("2,2,1", "0-2", "1-4", "3-1", "1,3", "1-3,", ""):
            with self.subTest(order=order), self.assertRaises(ValueError):
                reorder.reorder(self.src, self.dst, order)
            self.assertFalse(self.dst.exists())

    def test_cannot_overwrite_source_or_existing_target(self):
        self.dst.write_bytes(b"keep")
        for dest in (self.src, self.dst):
            with self.assertRaises(FileExistsError):
                reorder.reorder(self.src, dest, "2-3,1")
        self.assertEqual(self.dst.read_bytes(), b"keep")

    def test_special_presentations_remain_untouched(self):
        for key, value in [
            (
                SLIDE,
                self.data[SLIDE].replace(
                    "</p:presentation>", "<p:sectionLst/></p:presentation>"
                ),
            ),
            (
                SLIDE,
                self.data[SLIDE].replace(
                    "</p:presentation>", "<p:custShowLst/></p:presentation>"
                ),
            ),
            ("ppt/presProps.xml", "<presProps><sldRg/></presProps>"),
            ("_xmlsignatures/test.xml", "<sig/>"),
            ("ppt/vbaProject.bin", b"opaque"),
        ]:
            write(self.src, {**self.data, key: value})
            with self.assertRaises(ValueError):
                reorder.reorder(self.src, self.dst, "2-3,1")
            self.assertFalse(self.dst.exists())

    def test_scope_includes_notes_movies_and_indirect_theme(self):
        for key, change in [
            (NOTES, self.data[NOTES].replace("Private", "Revised")),
            (VIDEO, b"changed"),
            (THEME, "<newtheme/>"),
        ]:
            with self.subTest(key=key):
                write(self.dst, {**self.data, key: change})
                self.assertTrue(self.compare()["errors"])
                allowed = self.compare("1")
                self.assertFalse(allowed["errors"])
                self.assertEqual(
                    allowed["changes"], [{"original": 1, "current": 1, "parts": [key]}]
                )

    def test_shared_picture_also_affects_out_of_scope_slide(self):
        write(self.dst, {**self.data, PHOTO: b"changed"})
        result = self.compare("1")
        self.assertTrue(result["errors"])
        self.assertEqual([x["current"] for x in result["changes"]], [1, 2])

    def test_disconnected_or_empty_media(self):
        for key in (VIDEO, PHOTO):
            for change in (None, b""):
                new = self.data.copy()
                if change is None:
                    del new[key]
                else:
                    new[key] = change
                write(self.dst, new)
                self.assertTrue(check.read_deck(self.dst)["errors"])

    def test_external_media_only_warns(self):
        self.data[RELS] = self.data[RELS].replace(
            "../media/clip.mp4", 'https://example.invalid/a.mp4" TargetMode="External'
        )
        del self.data[VIDEO]
        write(self.dst, self.data)
        deck = check.read_deck(self.dst)
        self.assertTrue(deck["warnings"])
        self.assertEqual(deck["media_count"], 0)
        self.assertEqual(deck["errors"], [])

    def test_invalid_packages(self):
        for key, bad in [
            (NOTES, "<a>"),
            (SLIDE, "<!DOCTYPE x><x/>"),
            (SLIDE, "<doc/>"),
        ]:
            write(self.dst, {**self.data, key: bad})
            self.assertEqual(self.cli(self.dst)[0], 2)
        self.dst.write_bytes(b"bad zip")
        self.assertEqual(self.cli(self.dst)[0], 2)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            with ZipFile(self.src, "a") as z:
                z.writestr(VIDEO, b"duplicate")
        self.assertEqual(self.cli(self.src)[0], 2)

    def test_max_mb_is_strict_and_decimal(self):
        size = self.src.stat().st_size
        for extra, status in [(0, 1), (1, 0), (-1, 1)]:
            self.assertEqual(
                self.cli(self.src, "--max-mb", f"{(size + extra) / 1_000_000:.6f}")[0],
                status,
            )
        for value in ("-1", "NaN", "inf"):
            self.assertEqual(self.cli(self.src, "--max-mb", value)[0], 2)

    def test_json_exit_on_scope_violation(self):
        write(self.dst, {**self.data, VIDEO: b"new"})
        bad, report = self.cli(self.dst, "--base", self.src, "--only", "2")
        self.assertEqual(bad, 1)
        self.assertEqual(report["changes"][0]["parts"], [VIDEO])
        self.assertEqual(self.cli(self.dst, "--base", self.src, "--only", "1")[0], 0)
