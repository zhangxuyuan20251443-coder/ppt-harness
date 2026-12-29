# PPT Harness

[English](README.en.md) · [下载完整 Skill](https://github.com/zhangxuyuan20251443-coder/ppt-harness/releases/latest/download/ppt-harness.zip) · [制作流程](skills/ppt-harness/SKILL.md) · [0BSD](LICENSE)

**把自己的材料讲成一场演示，再把每次改动限定在约定的页面里。**

PPT Harness 是一个可安装的 Codex Skill。它把选稿、讲述顺序、白板试讲、视觉设计、讲者备注、媒体制作和交付检查连在一起。做新稿可以走完整流程，已有 PPT 可以从“只换两个章节”或“只改第 7 页”开始。

![PPT Harness 分镜脚本演示。先提问，按需揭晓，讲者另看提示，然后将问题和解法整段换序。](docs/排演与换序.gif)

上图使用[排演指南里的四页分镜](skills/ppt-harness/references/白板排演.md)，展示脚本的实际输出。

## 装好后怎么用

把材料拖进对话，说清听众和这次要做到哪一步。

> 用 $ppt-harness 把这份调研材料做成 6 分钟的课堂展示。一个问题讲完就接它的解法。先让我试讲开场，暂时不建模。

> 用 $ppt-harness 把后面两段整体交换，问题和解决方案一起移动。保留页内文字、图片、动画、视频和备注。检查换序后有没有不对应的手写页码。

> 用 $ppt-harness 只改第 7 页。用 Xuyuan Style 放大两组可比数字，把推导放进讲者备注。其余页保持原样。

## 它怎样处理一页

假设一份城市更新汇报的章节名是“架空层与风雨连廊”。台上可以这样讲。

| 时机 | 观众看什么 | 讲者做什么 |
| --- | --- | --- |
| 开场 | “下雨回家，在哪儿能收伞？” | 让听众从入口开始找路。 |
| 停顿 | 一条路线和一个转角 | 先听判断，别提前亮答案。 |
| 揭晓 | 转角处两段雨棚的相对位置 | 指出判断依据。平面图看不清遮挡时，再考虑三维镜头。 |
| 过渡 | 仍然保留同一个入口 | “走到楼下以后，进楼还要跨几级台阶？” |

这一套方法可以换到实验答辩、产品演示或读书分享中。先用听众看得见的证据承接问题，再决定哪句话由人讲、哪一处需要动。

## 安装

**直接安装。** 下载 [ppt-harness.zip](https://github.com/zhangxuyuan20251443-coder/ppt-harness/releases/latest/download/ppt-harness.zip)，解压后将整个 `ppt-harness` 文件夹放入 Codex 的 `skills` 目录。默认位置为 `~/.codex/skills/ppt-harness/SKILL.md`。已有同名技能时保留原目录，使用独立的技能目录试用。

**从源码安装。** 下面的安装命令会拒绝覆盖已有文件夹或符号链接。可用 `--skills-dir` 指定其他技能目录。

```sh
git clone https://github.com/zhangxuyuan20251443-coder/ppt-harness.git
cd ppt-harness
python3 tools/skill.py install
```

重新启动 Codex，在新会话中输入 `$ppt-harness`。Windows 可将 `python3` 换成 `py -3`。

## 按需使用

| 模块 | 作用 |
| --- | --- |
| [制作主流程](skills/ppt-harness/SKILL.md) | 根据任务选择点评、试讲、完整制作或局部修改。 |
| [白板排演](skills/ppt-harness/references/白板排演.md) | 试转场、走路线、控制答案出现的时机。可用文字，也可接入已有的 [dynamic-whiteboard](https://github.com/zhangxuyuan20251443-coder/give-your-gpt-live-a-whiteboard)。 |
| [画面与讲稿](skills/ppt-harness/references/画面与讲稿.md) | 沿用用户母版，或选择大字、深色底和关键数字特写的 Xuyuan Style。 |
| [镜头与媒体](skills/ppt-harness/references/镜头与媒体.md) | 指导地图、Blender 镜头、影片选段、嵌入与放映检查。 |
| [改稿与验收](skills/ppt-harness/references/改稿与验收.md) | 查真实页序、隐藏页、外链、媒体、备注、大小和修改范围。 |

新建和设计演示稿使用当前环境里的演示工具。三个本地脚本只依赖 Python 3.9+ 标准库。常规任务无需安装白板或 Blender。安装包只包含技能、操作指南、脚本与许可，课程原稿和媒体素材由使用者自行提供。

## 直接运行脚本

从源码仓库根目录进入技能目录。`talk.json` 的结构见[分镜示例](skills/ppt-harness/references/白板排演.md)。以下换序示例假设原稿共 6 页，包含隐藏页。

```sh
cd skills/ppt-harness
python3 scripts/story.py talk.json --view speaker
python3 scripts/check.py old.pptx --outline
python3 scripts/reorder.py old.pptx new.pptx --order 1,4-5,2-3,6
python3 scripts/check.py new.pptx --base old.pptx --order 1,4-5,2-3,6
python3 scripts/check.py edited.pptx --base old.pptx --only 4 --max-mb 100
```

换序脚本只写新文件，遇到分节、自定义放映等复杂结构会提示使用原生编辑器。验稿按文件部件比对，能发现共用媒体被改写，也可能报告软件重存带来的差异。视觉效果与媒体触发需要在播放器中确认。

## 开发与许可

从仓库根目录运行 `python3 -ISB -m unittest discover -s tests`。用 `python3 tools/skill.py pack` 生成 `dist/ppt-harness.zip`。打包工具只收录明确列出的技能文件。

项目使用 [0BSD](LICENSE)，允许商用、修改和再分发，无强制署名要求。外部工具及使用者提供的素材遵循各自的许可。
