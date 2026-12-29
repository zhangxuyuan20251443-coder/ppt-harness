# PPT Harness

[中文](README.md) · [Download the skill](https://github.com/zhangxuyuan20251443-coder/ppt-harness/releases/latest/download/ppt-harness.zip) · [Workflow](skills/ppt-harness/SKILL.md) · [0BSD](LICENSE)

**Turn your material into a talk. Keep revisions within the pages you agreed to change.**

PPT Harness is a Codex skill for planning, rehearsing, producing and checking PowerPoint decks. Start with a brief, a draft or one specific edit. The skill follows the language of the speaker. The detailed reference guides and the checker's human-readable diagnostics are in Chinese.

![PPT Harness shows a question, reveals the answer, keeps private speaker cues separate and reorders the full section.](docs/排演与换序.gif)

The recording shows the bundled script running the [four-page rehearsal example](skills/ppt-harness/references/白板排演.md).

## Try it

> Use $ppt-harness to plan a six-minute talk from these field notes. Pair each problem with its response. Rehearse just the opening and stop before production.

> Use $ppt-harness to swap the two middle sections. Move each question with its answer. Preserve slide content, media, timing and notes. Flag printed page numbers that no longer match.

> Use $ppt-harness to revise slide 7 only. Use Xuyuan Style for the two comparable figures. Move the calculations to the speaker notes and verify the rest of the deck.

For a talk about covered walkways, start by asking where a pedestrian can put away an umbrella. Trace the walk from the entrance to the corner. Let the audience identify the gap. A still image may settle the question. Use a camera move when the sightline matters. Keep the same entrance in view to ask about the steps leading inside.

## Install

Download [ppt-harness.zip](https://github.com/zhangxuyuan20251443-coder/ppt-harness/releases/latest/download/ppt-harness.zip) and extract the top-level `ppt-harness` folder into your Codex skills directory. The default entry point is `~/.codex/skills/ppt-harness/SKILL.md`. Keep any existing copy in place. The source installer refuses to overwrite a file, directory or symlink.

```sh
git clone https://github.com/zhangxuyuan20251443-coder/ppt-harness.git
cd ppt-harness
python3 tools/skill.py install
```

The installer respects `CODEX_HOME`. Pass `--skills-dir PATH` to choose a separate skills directory. Restart Codex and invoke `$ppt-harness` with your material. On Windows, use `py -3` in place of `python3` if needed.

## What runs where

The host's presentation tools create and render slides. Use your own template or choose [Xuyuan Style](skills/ppt-harness/references/画面与讲稿.md) for a dark background, large typography and clear comparisons. [Rehearsal](skills/ppt-harness/references/白板排演.md) works in text or with an existing [dynamic-whiteboard](https://github.com/zhangxuyuan20251443-coder/give-your-gpt-live-a-whiteboard) installation. [Media direction](skills/ppt-harness/references/镜头与媒体.md) covers maps, Blender shots, video selection and playback checks. Both integrations are optional.

The three local scripts use the Python 3.9+ standard library. They make no network requests. Run these examples from the cloned repository.

```sh
cd skills/ppt-harness
python3 scripts/story.py talk.json --page 1
python3 scripts/story.py talk.json --page 1 --reveal
python3 scripts/story.py talk.json --view speaker
python3 scripts/check.py old.pptx --outline --json
python3 scripts/reorder.py old.pptx new.pptx --order 1,4-5,2-3,6
python3 scripts/check.py new.pptx --base old.pptx --order 1,4-5,2-3,6
python3 scripts/check.py edited.pptx --base old.pptx --only 4 --max-mb 100
```

- **Plan.** A minimal `talk.json` is `{"sections":[{"id":"intro","slides":[{"title":"Where is the gap?","screen":"Follow the roof","answer":"At the bend","notes":"Pause first","seconds":20}]}]}`. Optional fields include `visual`, `next` and `source`. Use `--blocks intro,case` with all section IDs and `--view order` to derive the original slide numbers after a block move. Verify that the plan matches the source deck first.
- **Reorder.** The example assumes six slides, including any hidden ones. The script writes a new file and checks its dependencies. Use a native editor for signed files, macros, named sections, slide ranges or custom shows. Hard-coded page labels stay unchanged.
- **Check.** Compare against a baseline by position, by allowed original pages (`--only`) or by a complete permutation (`--order`). The two scope modes are mutually exclusive. File size must stay strictly below the decimal MB limit. Exit codes are 0 for no errors, 1 for detected problems and 2 for invalid input. Check warnings even on success. Shared media, themes and notes count as dependencies. Re-saving in a different editor may change XML without changing appearance. Review rendering and playback separately.

## Test and package

From the repository root, run `python3 -ISB -m unittest discover -s tests` and `python3 tools/skill.py pack`. The resulting `dist/ppt-harness.zip` contains only the skill entry point, interface metadata, references, scripts and license.

[0BSD](LICENSE) permits commercial use, modification and redistribution without an attribution requirement. External tools and user-supplied assets retain their own terms.
