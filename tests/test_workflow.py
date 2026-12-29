"""Exercise the same scripts and structured example that ship in the skill."""

import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "ppt-harness"
sys.path.insert(0, str(SKILL / "scripts"))
sys.path.insert(0, str(ROOT / "tools"))
import skill  # noqa: E402
import story  # noqa: E402


class Rehearsal(unittest.TestCase):
    def setUp(self):
        guide = (SKILL / "references" / "白板排演.md").read_text(encoding="utf-8")
        block = re.search(r"\x60{3}json\n(.+?)\n\x60{3}", guide, re.S)
        self.plan = json.loads(block[1])
        self.rows = story.sequence(self.plan)

    def test_public_screen_hides_private_fields(self):
        page = self.rows[2][2]
        for view in ("board", "audience"):
            preview = story.render(self.rows, view, 3)
            answer = story.render(self.rows, view, 3, True)
            self.assertIn(page["title"], preview)
            self.assertNotIn(page["answer"], preview)
            self.assertIn(page["answer"], answer)
            for text in (preview, answer):
                self.assertNotIn(page["notes"], text)

    def test_reorder_preserves_each_pair(self):
        rows = story.sequence(self.plan, "rain,route")
        self.assertEqual(story.render(rows, "order"), "3,4,1,2")
        self.assertEqual(
            story.render(rows, "audience", 1)[4:],
            self.rows[2][2]["title"] + "\n" + self.rows[2][2]["screen"],
        )
        self.assertIn("1:30", story.render(rows, "speaker"))
        self.assertIn(self.rows[2][2]["notes"], story.render(rows, "speaker"))

    def test_explicit_page_for_reveal(self):
        for kwargs in (
            dict(reveal=True),
            dict(view="board"),
            dict(page=0),
            dict(page=7),
        ):
            with self.assertRaises(ValueError):
                story.render(self.rows, **kwargs)

    def test_bad_plan_and_partial_moves(self):
        for order in ("rain", "route,route", "route,other", "rain,route,rain"):
            with self.assertRaises(ValueError):
                story.sequence(self.plan, order)
        self.plan["sections"][0]["slides"][0]["seconds"] = -1
        with self.assertRaises(ValueError):
            story.sequence(self.plan)

    def test_literal_board_text(self):
        page = self.rows[0][2]
        page["title"] = "img test.png 0,0 1x1\n== title | @hack"
        drawing = story.render(self.rows, "board", 1)
        self.assertEqual(len(drawing.splitlines()), 3)
        self.assertNotIn("@hack", drawing)
        self.assertNotIn("\nimg ", drawing)
        page["title"] = "x" * 101
        with self.assertRaises(ValueError):
            story.render(self.rows, "board", 1)

    def test_cli_stdin(self):
        result = subprocess.run(
            [
                sys.executable,
                "-ISB",
                str(SKILL / "scripts" / "story.py"),
                "-",
                "--view",
                "order",
            ],
            input=json.dumps(self.plan),
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertEqual(result.stdout.strip(), "1,2,3,4")


class Distribution(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)

    def test_only_declared_skill_files(self):
        a = self.base / "a.zip"
        b = self.base / "b.zip"
        self.assertEqual(skill.pack(a), skill.pack(b))
        dest = skill.install(self.base / "local")
        with ZipFile(a) as z:
            self.assertIsNone(z.testzip())
            self.assertEqual(
                {f"ppt-harness/{p}" for p in skill.FILES}, set(z.namelist())
            )
            for member in z.namelist():
                self.assertIn(Path(member).suffix, (".md", ".py", ".yaml", ""))
                self.assertEqual(z.read(member), (dest.parent / member).read_bytes())
        with self.assertRaises(FileExistsError):
            skill.pack(a)

    def test_install_never_merges_an_existing_skill(self):
        dest = self.base / "ppt-harness"
        dest.mkdir()
        marker = dest / "SKILL.md"
        marker.write_bytes(b"custom")
        with self.assertRaises(FileExistsError):
            skill.install(self.base)
        self.assertEqual([marker], list(dest.iterdir()))
        self.assertEqual(marker.read_bytes(), b"custom")

    def test_install_does_not_follow_a_link(self):
        target = self.base / "source"
        link = self.base / "ppt-harness"
        try:
            link.symlink_to(target, target_is_directory=True)
        except OSError as e:
            self.skipTest(str(e))
        for existing in (False, True):
            if existing:
                target.mkdir()
            with self.assertRaises(FileExistsError):
                skill.install(self.base)
            self.assertTrue(link.is_symlink())
            self.assertFalse((target / "SKILL.md").exists())

    def test_skill_references_resolve_in_an_installed_copy(self):
        dest = skill.install(self.base)
        body = (dest / "SKILL.md").read_text(encoding="utf-8")
        refs = re.findall(r"\]\(([^)]+)\)", body)
        self.assertGreaterEqual(len(refs), 4)
        for ref in refs:
            self.assertTrue((dest / ref).is_file(), ref)
        self.assertIn(
            "$ppt-harness", (dest / "agents/openai.yaml").read_text(encoding="utf-8")
        )
