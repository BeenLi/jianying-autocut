<h1 align="center">vlog-autocut</h1>

<p align="center"><b>简体中文</b> | <a href="README.en.md">English</a></p>

<p align="center"><sub>原名 jianying-autocut。以前装过旧名字的，先删掉 <code>~/.claude/skills/jianying-autocut</code>（或卸载同名插件）再按下面的方法装。</sub></p>

<p align="center">
  <b>把一个装满旅行 / vlog 素材的文件夹，变成剪映专业版能直接打开、按故事排好的粗剪草稿。</b><br>
  先让 AI 看懂素材，再按故事挑镜头、生成带字幕、旁白和 BGM 的剪映草稿。你只需要在剪映里精修和导出。<br>
  故事可以交给 Agent 写，也可以出发前先写拍摄脚本、拍完按脚本剪；声音可以只用原声、自己录旁白，或者不配人声只放 BGM。
</p>

<p align="center">
  <img alt="macOS" src="https://img.shields.io/badge/macOS-only-111111?style=flat-square&logo=apple&logoColor=white">
  <img alt="剪映专业版 11.6" src="https://img.shields.io/badge/%E5%89%AA%E6%98%A0%E4%B8%93%E4%B8%9A%E7%89%88-11.6-081431?style=flat-square">
  <a href="https://www.python.org/"><img alt="Python 3.10+" src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white"></a>
  <img alt="Agent Skills" src="https://img.shields.io/badge/Agent%20Skills-Claude%20Code%20%C2%B7%20Codex%20%C2%B7%20Antigravity-bf4520?style=flat-square">
  <a href="https://github.com/siliconhiker/vlog-autocut/actions/workflows/test.yml"><img alt="test" src="https://img.shields.io/github/actions/workflow/status/siliconhiker/vlog-autocut/test.yml?branch=main&style=flat-square&label=test"></a>
  <a href="./LICENSE"><img alt="License MIT" src="https://img.shields.io/badge/License-MIT-1F6FEB?style=flat-square"></a>
</p>

<p align="center"><a href="https://github.com/siliconhiker/vlog-autocut/raw/main/docs/promo-v2/promo.mp4"><img alt="宣传片 2.0：一次完整的出片（点击播放）" src="docs/promo-v2/poster.jpg" width="100%"></a></p>

<p align="center"><sub>2 分 44 秒宣传片：一期越野跑 vlog 从拍摄前到发布的完整流程。拍摄、定调、Agent 看懂素材、写故事选 BGM、录旁白、试排生成剪映草稿、打磨、封面和话题标签。素材来自一次真实的杭州标毅线越野跑，人脸已打码；旁白是作者本人录的，用 <a href="docs/promo-v2/">Remotion</a> 在本机渲染。<br>
⬇ <a href="https://github.com/siliconhiker/vlog-autocut/raw/main/docs/promo-v2/promo.mp4">下载 mp4</a></sub></p>

---

## 工作流

<p align="center">
  <img alt="vlog-autocut 工作流：素材 → 盘点打分 → Agent 看联系表写画面描述、本地 Whisper 转写语音 → Agent 写故事 → 编排与卡点 → 确认 → 生成带字幕的剪映草稿" src="docs/workflow.png" width="100%">
</p>

| 步骤 | 做什么 | 产出（`_autocut/` 下） |
|:--|:--|:--|
| **拍摄**<br><sub>你</sub> | **最重要的一步：拍得越多，能讲的故事越多。** 多拍过程、空镜、对话和意外，后期才有得挑。想好要拍什么时，出发前让 Agent 写拍摄脚本：每个镜头写上大概可以说什么、联想到什么；拍的时候想勾就勾，剪的时候 Agent 只看素材。计划赶不上变化，临时发生的事、突然的想法照拍、当场说出来，剪的时候会从素材里找出来 | 素材；`拍摄脚本.md`（可选） |
| **0&nbsp;定调**<br><sub>你</sub> | 先自己筛一遍素材，删掉重复和拍坏的；素材目录、本期主题（一个词，如「拉练」）、一句话背景；按你对素材的理解告诉 Agent：想讲的故事核心、哪些好玩的瞬间值得放进去、路上的意外和美景、自己的剪辑思路；补不补后期旁白、要不要快切开场、BGM 直接点名哪几首还是给个曲库让 Agent 挑 | — |
| **1&nbsp;盘点**<br><sub>`probe.py`</sub> | 时长、分辨率、拍摄时间、静音段；编号随文件稳定 | `inventory.csv` |
| **2&nbsp;抽帧打分**<br><sub>`frames.py`</sub> | 每 8 秒抽关键帧，判糊、判曝光，拼联系表 | `frames.csv` `contact/` |
| **3&nbsp;看懂素材**<br><sub>Agent · `transcribe.py` · `notes.py` · `orient.py`</sub> | Agent 看联系表写场景描述、判方向；本地 Whisper 转写语音，不额外收费 | `footage_brief.md`、`orientation.json` |
| **4&nbsp;写故事**<br><sub>Agent</sub> | 钩子 / 铺垫 / 转折 / 高潮 / 收尾，写成一项一项的编排。有拍摄脚本时改为把素材对到镜头上 | `narration_plan.json` |
| **4.5&nbsp;训练片头**<br><sub>Agent · `training.py`</sub> | 训练题材（跑步 / 力量 / 骑行）：用动画交代场地和训练计划，有 GPX 时一笔画出轨迹（按计划距离截掉忘停表多出来的一段），登记成素材放在最前面 | `training/*_训练片头_*.mp4` |
| **4.5&nbsp;快切开场**<br><sub>Agent · `opening.py`</sub> | 选了快切开场时：Agent 挑美景 / 题材看点（徒步是路难）/ 故事 / 意外的镜头排成节拍表，一句原声起势、越切越快、黑场后落标题，配原创 BGM | `opening/*_快切开场_*.mp4` |
| **5&nbsp;试排**<br><sub>`narrate.py --dry-run` · `beatsync.py --analyze` · `sync.py`</sub> | 自动挑镜头、避坏帧、卡点，算出每一项多长；生成一份给你看和改的 Markdown | `剪辑确认.md` |
| **6&nbsp;打磨**<br><sub>你 · Agent · `sync.py`</sub> | 和 Agent 一起改：在 `剪辑确认.md` 里或直接跟 Agent 说，修正编排的错误、故事表达的偏差，改时长、换画面、确认转场和特效；`剪辑确认.md` 是剪辑大纲，动起来观感如何，在剪映里看成片最直接：第 7 步生成草稿后打开看（含快切开场），有意见照样说。改动读回后重新试排、重新生成，来回迭代到你满意 | — |
| **7&nbsp;生成草稿**<br><sub>`narrate.py` · `build.py`</sub> | 主视频轨 + 字幕 + 旁白 + BGM + 转场特效，写完读回自检 | `shots.csv`、剪映草稿 |
| **7.5&nbsp;封面**<br><sub>Agent · `cover.py`</sub> | 可选：Agent 挑主图和小图、从故事里提炼标题，你确认后拼成小红书封面（横屏片 4:3，竖屏片 3:4） | `封面/*.png` |
| **7.6&nbsp;话题标签**<br><sub>Agent</sub> | 可选：按本期主题、地点和故事看点给 10 个小红书话题标签，一行可直接复制 | — |
| **8&nbsp;发布**<br><sub>你</sub> | 在剪映里再加自己的东西（调色、改字幕、花字……），或直接导出成片，发到小红书、B 站 | 成片 |

后期能剪成什么样，取决于拍了什么：脚本能把素材挑好、排好，但补不出没拍到的镜头。你主要在两处出力：第 0 步定调，第 6 步打磨。

**本地文件是唯一的准。** 拍摄脚本和编排都是素材目录下的 JSON，另生成给人看的 Markdown：`拍摄脚本.md`（出门带着，想勾就勾，写备注）、`剪辑确认.md`（逐项确认）和只读的 `旁白稿.md`（自己录旁白时照着念）。手机上任何能编辑 Markdown 的应用都能勾能改；改完 `sync.py` 把改动读回 JSON 并列出改了什么，看不懂的行会告诉你，不会悄悄丢掉。不需要 claude.ai，别的 Agent 也能用。

### 以后会怎样

<p align="center">
  <img alt="未来的工作流：最上面「你」这一行（想拍什么、拍摄、定调、录旁白、打磨、发布）保持不变，下面 Agent 和本地脚本两行合成一块「未来的 Agent · 自主编排」" src="docs/future.png" width="100%">
</p>

上面工作流图的中间两行（Agent 和本地脚本），今天靠 Agent、一组本地脚本和一套 SOP 配合完成：哪一步先做、交什么文件、怎么自检，都写在技能说明里。以后更聪明的 Agent 会自己编排这些活（看懂素材、写故事、选 BGM、做开场、试排、生成草稿、出封面和标签），用不着这些 SOP 和 harness，这个仓库里的很多规矩也会慢慢变薄。

最上面一行不会变。想讲什么故事、拍什么、什么样才算好看，是创作者给作品注入的灵魂；至少现在，我还想自己留着。

### 三份 Markdown 长什么样

一次虚构的两天徒步做例子（缩略图是示意色块，不是真实素材）。原文在 [docs/examples/](docs/examples/)，截图是渲染后的样子，手机上的 Markdown 应用里看起来差不多。

<table>
<tr>
<th width="33%">拍摄脚本.md<br><sub>出发前写，拍的时候想勾就勾</sub></th>
<th width="33%">旁白稿.md<br><sub>自己录旁白时照着念（只读）</sub></th>
<th width="33%">剪辑确认.md<br><sub>试排后逐项勾，改了就重新试排</sub></th>
</tr>
<tr>
<td valign="top"><a href="docs/examples/拍摄脚本.md"><img src="docs/examples/shoot.png" alt="拍摄脚本.md 示例"></a></td>
<td valign="top"><a href="docs/examples/旁白稿.md"><img src="docs/examples/narration.png" alt="旁白稿.md 示例"></a></td>
<td valign="top"><a href="docs/examples/剪辑确认.md"><img src="docs/examples/edit.png" alt="剪辑确认.md 示例"></a></td>
</tr>
</table>

### 输入与输出

**输入**

- 素材目录：`.mp4` `.mov` `.m4v` `.mkv` `.avi` `.mts` `.m2ts` `.mxf`（子目录会递归扫描）
- 本期主题和一句话背景（帮助理解素材，也减少转写的同音字错误）；声音选哪种、要不要快切开场
- BGM（可选）：本地 `.mp3` / `.flac` / `.m4a`（网易云 `.ncm` 是加密格式，不能用）
- 旁白录音（选了自己录旁白时）：`.m4a` `.mp3` `.wav` `.aac` `.flac`，一个文件或一个目录（按文件名排序）
- 拍摄脚本（可选）：出发前让 Agent 写，生成 `拍摄脚本.md`；拍完把勾选和备注读回
- 自己录旁白时：Agent 拍完写好旁白稿，生成只读的 `旁白稿.md` 给你照着录
- GPX 轨迹（可选）：手表或运动 App 导出的 `.gpx`，放在素材目录里，用来做路线轨迹叠层

**输出**：剪映专业版草稿，位于剪映「全局设置 → 草稿位置」（默认 `~/Movies/JianyingPro/User Data/Projects/com.lveditor.draft/<草稿名>/`）

| 文件 | 内容 |
|---|---|
| `draft_info.json` | 草稿正文（明文 JSON，版本号与本机剪映一致，11.6 为 `164.0.0`）：主视频轨、字幕轨（可选）、旁白音频轨（自己录旁白时）、BGM 音频轨、特效轨（可选） |
| `draft_meta_info.json` | 草稿元数据 |

素材**不复制**进草稿，只记录绝对路径：生成后不要移动或改名素材。剪映首次打开时会自行加密这些文件。

中间产物全部在 `<素材目录>/_autocut/`，任何一步都能单独重跑。

## 可配置的选项

所有片子走同一条流程：故事在本地的 Markdown 文件里确认，画面的排法都一样。下面这些都是选项，彼此互不影响：故事可以在拍摄前定好（拍摄脚本），声音和开场拍完再定，片段在编排时每一段选一种。

| 选项 | 可选 | 说明 |
|:--|:--|:--|
| **故事** | 交给 Agent 写 | Agent 看完素材写故事 |
| | 拍摄脚本 | 出发前先写拍摄脚本（`拍摄脚本.md`），拍完按它剪 |
| | 你口述 | 你讲一个故事，Agent 整理后按它剪 |
| **声音** | 只用原声（默认） | 人声全部来自素材：出镜口播、现场对话 |
| | 自己录旁白 | 拍完再写旁白稿、录旁白，画面跟着每句话走 |
| | 不配人声 | 只有画面、环境声和 BGM |
| | AI 配音 | 🚧 只留了选项，还没实现，选了会提示未支持 |
| **开场** | 快切开场 | 一段越切越快、自带音乐和标题的开场，接在最前面；BGM 从它结束后才开始 |
| | 不要开场 | 正片第一个镜头直接开始 |
| | 更多开场风格 | 🚧 待支持（占位） |
| **片段**（每一段选一种，可以混着用） | 原声段 | 画面和声音都来自素材（有人说话、值得听的现场声）；时长就是那句话有多长 |
| | 纯画面段 | 没有人声的画面：可以点名要哪几个画面，也可以给一堆素材让它自动挑；时长你给，或由留下的镜头决定，有 BGM 时切点卡在拍上 |
| | 旁白句 | 你录的一句旁白，画面跟着它（选了「自己录旁白」才有）；时长就是那句旁白有多长 |

## 支持的功能

| 功能 | 状态 | 说明 |
|---|---|---|
| 故事脚本初稿 | ✅ | 告诉它本期主题、故事背景和你想讲成什么样，它写出一份完整的脚本初稿（章节、镜头、口播要点和旁白提示），生成一份 Markdown，你接着改 |
| 故事结构建议 | ✅（你来定稿） | 开头的钩子、中间的对照和转折、结尾的升华，由 Agent 从素材里推理并提议，常有你没想到的角度；最后怎么讲，还是要你和它沟通后定 |
| 理解并精简素材 | ✅ | Agent 看抽帧写场景描述，本地 Whisper 转写语音；糊片、过曝、歪倒的画面自动避开。给一堆素材让它自动挑：每段只留最好的几个镜头，画质差的整段不要 |
| BGM 自动匹配 | ✅ | 按画面和故事情节，从本地 BGM 曲库里挑合适的歌：看节奏、歌词和歌曲背后的故事；没人声的段落切点卡在拍上，说话时自动压低 |
| 人声字幕 | ✅ | Agent 挑出有意义的原声配底部字幕；自己录的旁白自带字幕 |
| ↳ 空镜放 BGM 时的歌词字幕 | 🚧 待支持 | 没有人声、只放音乐的画面，配上歌词字幕 |
| 转场、特效、滤镜 | ✅ | Agent 只在故事节点建议，你在 Markdown 里逐个勾选确认 |
| 画中画：路线轨迹 | ✅ | 有手表或 App 导出的 GPX 轨迹时：右上角的小地图随镜头实时更新里程、爬升和用时，底部是带路标的海拔进度条。只支持横屏 |
| 画中画：两段视频同框 | ✅ | 把两个时间、两个地方的画面放进同一个画面：左右或上下分屏（可指定每段取画面的哪一部分），或一段缩成小窗叠在一角 |
| 训练模板 | ✅ | 跑步 / 力量 / 骑行：不录旁白，用画面上方的说明文字讲（第几公里、配速、在练什么）；片头动画交代场地和训练计划；正片简单切；人声留不留由你定；专属封面写明日期、场地和训练内容 |
| 片头制作 | ✅ 快切开场 | 开场风格是一个可选项，当前支持一种：越切越快的快切开场，自带原创 BGM 和标题，可用一句原声起头；也可以选不要开场。正片 BGM 自动从开场之后开始 |
| ↳ 更多片头风格 | 🚧 待支持 | （占位，后续补充） |
| 小红书封面和话题标签 | ✅ | 封面：主图 + 标题 + 小图，从成片用的素材里截帧，也可以用照片；标签：按本期主题配 10 个 |

## 环境依赖

| 依赖 | 说明 |
|---|---|
| macOS | 草稿加解密库只支持 Windows，本项目写明文草稿，由 macOS 版剪映首次打开时加密 |
| 剪映专业版 11.6（VideoFusion-macOS） | 版本号每次从本机读取，剪映升级后无需改代码，但建议升级后重跑一次自检 |
| Python ≥ 3.10 + [uv](https://docs.astral.sh/uv/) | 每个脚本头部写了依赖（PEP 723），`uv run --script` 首次运行自动安装：numpy、pillow、pymediainfo、pyJianYingDraft（锁定提交 `69cee12`） |
| ffmpeg / ffprobe | 推荐 `brew install ffmpeg`（需要 `h264_videotoolbox`、`silencedetect`；响度测量用 `ebur128`） |
| 磁盘空间约 500MB | 本地 Whisper small 模型，首次转写时自动下载 |
| 能读 Agent Skills、能看图片的编程 Agent：Claude Code、Codex、Antigravity 等 | 负责编排各步、看联系表、写故事脚本 |

## 安装与使用

三种方式任选其一：

```bash
# 1. skills CLI：装到你用的 Agent 里；以后用 `npx skills update -g` 更新
npx skills add siliconhiker/vlog-autocut -g -a claude-code    # Claude Code：~/.claude/skills/
npx skills add siliconhiker/vlog-autocut -g -a codex          # Codex：~/.codex/skills/
npx skills add siliconhiker/vlog-autocut -g -a antigravity    # Antigravity：~/.gemini/antigravity/skills/
```

```text
# 2. 只限 Claude Code：用插件装；技能名会带插件前缀（vlog-autocut:vlog-autocut）
/plugin marketplace add siliconhiker/vlog-autocut
/plugin install vlog-autocut@vlog-autocut
```

```bash
# 3. git clone + 软链，适合开发：改了仓库立即生效（目标目录换成你用的 Agent 的技能目录，见第 1 种）
git clone https://github.com/siliconhiker/vlog-autocut.git && cd vlog-autocut
mkdir -p ~/.claude/skills
ln -sfn "$PWD/skills/vlog-autocut" ~/.claude/skills/vlog-autocut
```

skills CLI 只复制 `skills/vlog-autocut/` 这一个文件夹（技能说明、脚本、收录的 vendor 模块），不带 `docs/` 里的宣传片和设计文档；插件会克隆整个仓库，再从这个文件夹读取技能。

然后在你用的 Agent（Claude Code、Codex、Antigravity 等）里说：

```text
把 ~/Videos/my-trip 这个文件夹剪成旅行 vlog，只用原声，要快切开场，背景是两天徒步，配 ~/Music/xxx.mp3。
下周去枸杞岛玩两天，帮我写一份拍摄脚本。
我拍完回来了，素材在 ~/Videos/gouqi，按拍摄脚本剪。
旁白录好了在 ~/Voice/gouqi/，素材在 ~/Videos/gouqi，按旁白剪一版，配 ~/Music/xxx.mp3。
```

也可以手动逐步运行（`S=<技能目录>/vlog-autocut/scripts`，如 `~/.claude/skills/…` 或 `~/.codex/skills/…`，`W=<素材目录>/_autocut`）：

```bash
uv run --script $S/probe.py ~/Videos/my-trip
uv run --script $S/frames.py --work $W
uv run --script $S/transcribe.py --work $W --context "两天徒步"
# Agent 看 $W/contact/ 联系表，写 $W/scene_notes.json，判断方向
uv run --script $S/notes.py --work $W
uv run --script $S/orient.py --work $W --flip c012 --bad c005@12
# Agent 写 $W/narration_plan.json（格式见 skills/vlog-autocut/references/narration.md）；`sync.py` 生成 剪辑确认.md 给你确认
# 可选：快切开场（Agent 写 $W/opening_plan.json，见 references/opening.md）
uv run --script $S/opening.py --work $W --check                # 查越界、打印时间线
uv run --script $S/opening.py --work $W                        # 1080p 预览
uv run --script $S/opening.py --work $W --res 2160 --register   # 4K 成片并登记；编排里写 "opening": {"style": "fastcut"}
# 可选：要卡点的歌先分析拍点；编排里写 "bgm": [{"path": "…", "beatsync": true}]
uv run --script $S/beatsync.py --work $W --song ~/Music/xxx.mp3 --analyze
uv run --script $S/narrate.py --work $W --dry-run     # 试排：每一项多长、挑了哪些镜头、哪些素材没用上
uv run --script $S/narrate.py --work $W
# ⌘Q 完全退出剪映
uv run --script $S/build.py --work $W --name 我的旅行粗剪 --narration $W/narration_track.json --subs $W/subtitles.json
# 可选：路线轨迹叠层（GPX 放在素材目录里，路标写在 $W/route.json，见 references/route.md）；在 narrate.py 之后、build.py 之前做，build 加 --route $W/route_overlay.json
uv run --script $S/route.py --work $W --check                  # 每个镜头落在第几公里
uv run --script $S/route.py --work $W                          # 渲染小窗和进度条
# 可选：小红书封面（图写成 素材@秒数 或图片路径）
uv run --script $S/cover.py --work $W --hero c018@3.7 --title 枸杞岛骑行 --sub 因祸得福 --thumb c027@3.9:祸
```

自己录旁白时，在写编排之前多两步：

```bash
uv run --script $S/transcribe.py --work $W --narration ~/Voice/my-trip/ --context "两天徒步"
uv run --script $S/narrate.py --work $W --draft          # 有旁白稿时加 --script $W/narration_script.json
# Agent 给初稿里的每句配画面；节奏太赶就在试排时加 --pause-ratio 0.8
```

跑测试：`./run_tests.sh`

## 当前限制

- **剪映打开后草稿会被加密，本项目读不回来。** 你在剪映里做的修改，脚本看不到也接不上；重新生成会整目录覆盖同名草稿，想保留手工修改要先在剪映里另存副本。要基于剪好的版本继续处理，只能等你从剪映导出成片，再把成片当素材交给流程。
- **写草稿时剪映必须完全退出**（⌘Q），否则剪映退出时会覆盖草稿。
- 只支持 macOS + 剪映专业版；CapCut 未测试。
- iPhone 拍的 HDR 素材（10-bit HLG）会让剪映打开草稿时卡住：生成草稿前要先用 `sdr.py` 转成普通（SDR）副本，转码较慢（4K 约是素材时长的 4 倍），颜色会和 HDR 原片略有不同。
- Agent 看的是联系表（默认每 8 秒一帧），两帧之间的动作看不到；可以用 `frames.py --every 4` 抽得更密。
- Agent 听不到声音：语音靠 Whisper 转写，环境声和音乐的情绪都听不出来；响度是 ffmpeg 测的数值，不是"听感"。
- 有人说话的地方要写成原声段才不会被切断；自动挑的纯画面段不看有没有人说话。
- 画面方向按 8 秒一帧抽样判断，抽样之间的画面可能漏判。
- 多台设备混拍时，若设备时钟没对齐，按拍摄时间的排序会乱；请先自行校正拍摄时间。
- 章节素材很碎时（全是短镜头），节奏调整也避免不了三连短镜头。
- 人声需要放大（> 100%）时，剪映 11.6 是否按草稿里的音量播放还没实测；报告会标出这些地方，打开草稿听一下。
- 旁白的句子边界来自 Whisper，误差约 0.2–0.5 秒；脚本只往外扩、不往里缩，偶尔仍需在 剪辑确认.md 里改一下秒数。
- 卡点只动没有人声的纯画面段：旁白句和原声段的长短由那句话决定。想让某一章正好对到副歌，要自己调它前面纯画面段的时长，脚本只告诉你差几秒。
- 成片结束时 BGM 一律淡出，不会为了放到歌尾自然结束而调整成片长度。
- 歌比它要铺的那一段短时不报错：从进歌的位置循环并提醒，循环之后的切点不再卡拍；想全程卡点就再加一首歌。
- AI 配音还没实现；Markdown 里不能单个去掉自动挑的镜头（加一个必选瞬间，或在对话里说）。
- 两份 Markdown 有固定格式：编号不能改，能改的内容是列出来的那几样，随手写的话只能放在「备注」里；怎么同步到手机由你自己定。
- 拍摄脚本里的镜头顺序只影响脚本；自动挑镜头的纯画面段里，镜头仍大体按拍摄时间排。
- 草稿只含视频 / 字幕 / 旁白 / BGM / 特效几类轨道，以及片段上的转场、滤镜、动画；不加章节标题文字，调色在剪映里完成。

## 目录结构

```text
skills/vlog-autocut/                技能本体（npx skills / 插件安装的就是这个文件夹）
  SKILL.md                              给 Agent 的使用说明（技能入口）
  scripts/                              probe · frames · transcribe · notes · orient · story · match · plan · narrate · sync · sdr · beatsync · loudness · build · draft_cover · opening · route · cover · common
  references/                           写故事的思路（story_plan.md）、拍摄脚本和两份 Markdown（shoot_plan.md）、编排格式（narration.md）、快切开场（opening.md）、训练模板（training.md）、路线轨迹叠层（route.md）、实测踩坑（pitfalls.md）
  assets/                               转场 / 特效 / 滤镜目录（fx_catalog.json）
  vendor/video-script-refs/             收录的 video-script 导演方法文档（MIT，见下方鸣谢）
.claude-plugin/marketplace.json         Claude Code 插件清单
tests/                                  pytest（./run_tests.sh）
docs/                                   设计规格、实现计划、工作流图、宣传片
```

## 鸣谢

- **[GuanYixuan/pyJianYingDraft](https://github.com/GuanYixuan/pyJianYingDraft)**（Apache-2.0）：Python 剪映草稿生成库，本项目写草稿的基础。
- **[aoguai/pyJianYingDraft](https://github.com/aoguai/pyJianYingDraft)**（Apache-2.0）：维护版，支持剪映 7+ / 11.6 的新草稿格式；本项目锁定使用其提交 `69cee12`。
- **[zenstory-ai/video-recap-skills](https://github.com/zenstory-ai/video-recap-skills)**（MIT, © 2026 PiteChen）：本项目收录了 `video-script` 的导演方法文档。许可证原文见 [`vendor/LICENSE-video-recap-skills`](skills/vlog-autocut/vendor/LICENSE-video-recap-skills)。
- **[cathrynlavery/diagram-design](https://github.com/cathrynlavery/diagram-design)**（MIT）：工作流图用它的设计系统绘制。
- **[faster-whisper](https://github.com/SYSTRAN/faster-whisper)**（MIT）：本地语音转写。
- **[FFmpeg](https://ffmpeg.org/)**（LGPL/GPL，系统安装，不随本项目分发）：盘点、静音检测、EBU R128 响度测量。
- 网络教程《剪映自动化粗剪 · 即抄提示词（适配剪映 11.6）》：版本号对齐、素材零复制等踩坑经验的来源。

## 许可证

本项目代码以 [MIT](LICENSE) 发布；`vendor/` 下的收录代码保留其原始 MIT 许可证。
