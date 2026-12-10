<h1 align="center">vlog-autocut</h1>

<p align="center"><a href="README.md">简体中文</a> | <b>English</b></p>

<p align="center"><sub>Formerly jianying-autocut. If you installed it under the old name, remove <code>~/.claude/skills/jianying-autocut</code> (or uninstall the old plugin) and install again as below.</sub></p>

<p align="center">
  <b>Turn a folder of travel / vlog footage into a story-ordered rough-cut draft that JianYing Pro (剪映专业版) opens directly.</b><br>
  AI first understands the footage, then picks shots to a story and builds a JianYing draft with subtitles, voice-over and BGM. All you do is polish and export in JianYing.<br>
  Let the agent write the story, or plan a shooting script before you go and cut to it afterwards; for the voice, use live sound only, record your own narration, or go without a voice and just play BGM.
</p>

<p align="center">
  <img alt="macOS" src="https://img.shields.io/badge/macOS-only-111111?style=flat-square&logo=apple&logoColor=white">
  <img alt="JianYing Pro 11.6" src="https://img.shields.io/badge/JianYing%20Pro-11.6-081431?style=flat-square">
  <a href="https://www.python.org/"><img alt="Python 3.10+" src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white"></a>
  <img alt="Agent Skills" src="https://img.shields.io/badge/Agent%20Skills-Claude%20Code%20%C2%B7%20Codex%20%C2%B7%20Antigravity-bf4520?style=flat-square">
  <a href="https://github.com/siliconhiker/vlog-autocut/actions/workflows/test.yml"><img alt="test" src="https://img.shields.io/github/actions/workflow/status/siliconhiker/vlog-autocut/test.yml?branch=main&style=flat-square&label=test"></a>
  <a href="./LICENSE"><img alt="License MIT" src="https://img.shields.io/badge/License-MIT-1F6FEB?style=flat-square"></a>
</p>

<p align="center"><a href="https://github.com/siliconhiker/vlog-autocut/raw/main/docs/promo-v2/promo.mp4"><img alt="Promo 2.0: one full production (click to play)" src="docs/promo-v2/poster.jpg" width="100%"></a></p>

<p align="center"><sub>2:44 promo (in Chinese): one trail-running vlog from before the shoot to publishing: shooting, setting the tone, the agent understanding the footage, story and BGM, recording narration, trial arrangement and the JianYing draft, polishing, cover and hashtags. The footage comes from a real run on Hangzhou's Biaoyi trail, faces blurred; the narration is the author's own, rendered locally with <a href="docs/promo-v2/">Remotion</a>.<br>
⬇ <a href="https://github.com/siliconhiker/vlog-autocut/raw/main/docs/promo-v2/promo.mp4">Download mp4</a></sub></p>

---

## Workflow

<p align="center">
  <img alt="vlog-autocut workflow: footage → inventory and scoring → the agent describes frames from contact sheets, local Whisper transcribes speech → the agent writes the story → arrangement and beat sync → confirm → build JianYing draft with subtitles" src="docs/workflow.en.png" width="100%">
</p>

| Step | What happens | Output (under `_autocut/`) |
|:--|:--|:--|
| **Shoot**<br><sub>you</sub> | **The step that matters most: the more you shoot, the more stories you can tell.** Film the journey, empty scenery, conversations and surprises so there is plenty to choose from later. If you know what you want, ask the agent for a shooting script before you go: each shot notes roughly what could be said or what it brings to mind, and you can tick shots as you go if you like (when cutting, the agent goes by the footage). Plans change: film whatever happens off-script and say what comes to mind on the spot; it is picked up from the footage when the cut is made | Footage; `拍摄脚本.md` (optional) |
| **0&nbsp;Set the tone**<br><sub>you</sub> | Sort your footage yourself first, deleting duplicates and failed takes; then the footage folder, the episode's theme (one word), a one-line background; from your own sense of the footage, tell the agent the core of the story you want to tell, which fun moments deserve a place, the surprises and the best scenery along the way, and your own editing ideas; whether to add narration afterwards, fast-cut opening or not, and BGM: name the songs, or point the agent at a music library to choose from | — |
| **1&nbsp;Inventory**<br><sub>`probe.py`</sub> | Length, resolution, capture time, silences; clip ids stay stable per file | `inventory.csv` |
| **2&nbsp;Sample and score**<br><sub>`frames.py`</sub> | A key frame every 8 seconds, blur and exposure checks, contact sheets | `frames.csv` `contact/` |
| **3&nbsp;Understand the footage**<br><sub>Agent · `transcribe.py` · `notes.py` · `orient.py`</sub> | The agent writes scene notes from the contact sheets and checks orientation; local Whisper transcribes speech at no extra cost | `footage_brief.md`, `orientation.json` |
| **4&nbsp;Write the story**<br><sub>Agent</sub> | Hook / setup / turn / climax / ending, written as an item-by-item arrangement. With a shooting script, the agent matches footage to the planned shots instead | `narration_plan.json` |
| **4.5&nbsp;Training intro**<br><sub>Agent · `training.py`</sub> | For training videos (running / strength / cycling): an animated intro with the venue and the training plan; with a GPX the route is drawn in one stroke, cut at the planned distance (drops the part recorded after you forgot to stop the watch); registered as a clip and placed first | `training/*_训练片头_*.mp4` |
| **4.5&nbsp;Fast-cut opening**<br><sub>Agent · `opening.py`</sub> | If you chose it: the agent picks scenery / genre highlights / story / surprises into a beat sheet; opens on a line of live sound, cuts faster and faster, lands the title after a black beat, with original music | `opening/*_快切开场_*.mp4` |
| **5&nbsp;Trial layout**<br><sub>`narrate.py --dry-run` · `beatsync.py --analyze` · `sync.py`</sub> | Picks shots, avoids bad frames, snaps to beats and works out how long each item is; then generates a Markdown file for you to read and edit | `剪辑确认.md` |
| **6&nbsp;Polish**<br><sub>you · agent · `sync.py`</sub> | Work it over with the agent: in `剪辑确认.md` or by telling the agent, fix mistakes in the arrangement and places where the story drifts, change lengths, swap pictures, confirm transitions and effects; `剪辑确认.md` is the outline, but how the cut feels in motion is easiest to judge in JianYing: once step 7 has built the draft, open it and watch (fast-cut opening included), and give notes the same way. Your edits are read back, the layout is tried again and the draft rebuilt, round after round until you are happy | — |
| **7&nbsp;Build draft**<br><sub>`narrate.py` · `build.py`</sub> | Main video track + subtitles + voice-over + BGM + transitions and effects, read back and self-checked after writing | `shots.csv`, JianYing draft |
| **7.5&nbsp;Cover**<br><sub>Agent · `cover.py`</sub> | Optional: the agent picks a hero image and thumbnails and distils a title from the story; once you confirm, it composes a Xiaohongshu cover (4:3 for landscape films, 3:4 for portrait) | `封面/*.png` |
| **7.6&nbsp;Hashtags**<br><sub>Agent</sub> | Optional: 10 Xiaohongshu hashtags from the episode's theme, places and story highlights, on one line ready to paste | — |
| **8&nbsp;Publish**<br><sub>you</sub> | Add your own touches in JianYing (color, subtitle edits, text effects…), or export as is and post to Xiaohongshu or Bilibili | Final video |

What the cut can become depends on what you shot: the scripts can pick and arrange footage well, but they cannot make up a shot that was never filmed. You put in your part at two points: setting the tone at step 0, and polishing at step 6.

**Local files are the single source of truth.** The shooting script and the arrangement are JSON files in the footage folder, with Markdown files generated for people: `拍摄脚本.md` (the shooting script: take it with you, tick shots if you like, jot notes), `剪辑确认.md` (the edit confirmation: confirm item by item) and a read-only `旁白稿.md` (the narration script to read from when you record). Any Markdown editor on a phone can tick and edit them; `sync.py` then reads your changes back into the JSON and lists what changed, and lines it cannot understand are reported instead of being silently dropped. No claude.ai account is needed, and other agents can use the same files.

### Where this is heading

<p align="center">
  <img alt="The future workflow: the top row, you (what to shoot, shooting, setting the tone, recording narration, polishing, publishing), stays the same; the agent and local-script rows below merge into one block, the future agent orchestrating on its own" src="docs/future.png" width="100%">
</p>

The middle two rows of the workflow diagram (the agent and the local scripts) work today because an agent follows a set of local scripts and an SOP: which step comes first, which file to hand over, how to check its own work, all written down in the skill. Smarter agents will plan this work on their own (understanding the footage, writing the story, choosing BGM, the opening, the dry run, the draft, the cover and tags) without the SOP and the harness, and many of the rules in this repository will thin out.

The top row will not change. What story to tell, what to shoot and what looks good are what a creator puts into the work; for now, at least, I want to keep that part for myself.

### What the three Markdown files look like

An example from a made-up two-day hike (the thumbnails are placeholder colour blocks, not real footage). The files are in [docs/examples/](docs/examples/); the screenshots show them rendered, roughly as a Markdown app on a phone shows them.

<table>
<tr>
<th width="33%">拍摄脚本.md (shooting script)<br><sub>Written before you go; tick shots if you like</sub></th>
<th width="33%">旁白稿.md (narration script)<br><sub>Read from it when you record (read-only)</sub></th>
<th width="33%">剪辑确认.md (edit confirmation)<br><sub>Tick each item after the trial run; edits trigger a new trial</sub></th>
</tr>
<tr>
<td valign="top"><a href="docs/examples/拍摄脚本.md"><img src="docs/examples/shoot.png" alt="Example 拍摄脚本.md"></a></td>
<td valign="top"><a href="docs/examples/旁白稿.md"><img src="docs/examples/narration.png" alt="Example 旁白稿.md"></a></td>
<td valign="top"><a href="docs/examples/剪辑确认.md"><img src="docs/examples/edit.png" alt="Example 剪辑确认.md"></a></td>
</tr>
</table>

### Input and output

**Input**

- Footage folder: `.mp4` `.mov` `.m4v` `.mkv` `.avi` `.mts` `.m2ts` `.mxf` (subfolders are scanned recursively)
- The episode's theme and a one-line background (helps with understanding the footage and reduces transcription errors); which voice, and whether you want the fast-cut opening
- BGM (optional): local `.mp3` / `.flac` / `.m4a` (NetEase Cloud Music `.ncm` files are encrypted and cannot be used)
- Voice-over recordings (when you record your own narration): `.m4a` `.mp3` `.wav` `.aac` `.flac`, one file or a folder (sorted by file name)
- Shooting script (optional): ask the agent for one before you go; it generates `拍摄脚本.md`, and your ticks and notes are read back afterwards
- With your own narration: after shooting the agent writes the script and generates a read-only `旁白稿.md` for you to read from while recording
- GPX track (optional): a `.gpx` exported from your watch or sports app, placed in the footage folder, for the route tracker overlay

**Output**: a JianYing Pro draft in JianYing's "Global settings → Draft location" (default `~/Movies/JianyingPro/User Data/Projects/com.lveditor.draft/<draft name>/`)

| File | Contents |
|---|---|
| `draft_info.json` | Draft body (plaintext JSON, version matching the local JianYing, `164.0.0` for 11.6): main video track, subtitle track (optional), voice-over audio track (with your own narration), BGM audio track, effect track (optional) |
| `draft_meta_info.json` | Draft metadata |

Footage is **not copied** into the draft; only absolute paths are recorded, so don't move or rename footage after building. JianYing encrypts these files itself the first time it opens them.

All intermediate files live in `<footage folder>/_autocut/`, and every step can be rerun on its own.

## Options

Every film goes through the same flow: the story is confirmed in a local Markdown file and the pictures are laid out the same way. Everything below is an option, each independent of the others: the story can be settled before you shoot (a shooting script), voice and opening are chosen after shooting, and each segment picks its kind when the cut is laid out.

| Option | Choices | Notes |
|:--|:--|:--|
| **Story** | The agent writes it | The agent writes the story after reviewing the footage |
| | Shooting script | Write a shooting script before you go (`拍摄脚本.md`) and cut to it afterwards |
| | You tell it | You describe the story and the agent cuts to it |
| **Voice** | Live sound only (default) | All speech comes from the footage: talking to camera, conversations on location |
| | Your own narration | Write and record a voice-over after shooting; pictures follow each sentence |
| | No voice | Pictures, ambient sound and BGM only |
| | AI voice-over | 🚧 The option exists but is not implemented; choosing it reports "not supported yet" |
| **Opening** | Fast-cut opening | An opening that cuts faster and faster, with its own music and title, placed first; the BGM starts only after it ends |
| | No opening | The film starts on its first shot |
| | More opening styles | 🚧 Planned (placeholder) |
| **Segments** (one kind per segment, mixed freely) | Live segment | Picture and sound both from the footage (someone speaking, location sound worth hearing); as long as the line |
| | Visual segment | Pictures with no voice: name the shots you want, or hand over a pile of clips and let it pick; you set the length or the kept shots do, and with BGM the cuts land on beats |
| | Narration line | One sentence of your voice-over with pictures following it (only with "your own narration"); as long as the sentence |

## Features

| Feature | Status | Notes |
|---|---|---|
| First-draft story script | ✅ | Tell it the episode's theme, the background and how you want the story told; it writes a complete first draft (chapters, shots, talking points and narration hints) and generates a Markdown file for you to keep editing |
| Story structure suggestions | ✅ (you decide) | The opening hook, the contrasts and turns in the middle, the lift at the end: the agent works these out from the footage and proposes them, often from an angle you hadn't thought of; how the story is finally told is still settled by talking it through with you |
| Understand and condense footage | ✅ | The agent writes scene notes from sampled frames, local Whisper transcribes speech; blurry, overexposed and tilted footage is avoided automatically. Hand over a pile of clips and let it pick: only the best few shots of each clip are kept and poor-quality clips are dropped |
| BGM matching | ✅ | Picks songs from your local music library to fit the footage and the story: tempo, lyrics and the story behind the song; cuts in segments without speech land on beats, and the music ducks while people talk |
| Speech subtitles | ✅ | The agent picks the meaningful live lines and adds bottom subtitles; your own narration comes with subtitles |
| ↳ Lyric subtitles over BGM-only shots | 🚧 Planned | Shots with no voice, only music, get the song's lyrics as subtitles |
| Transitions, effects, filters | ✅ | The agent suggests them only at story beats and you tick each one in the Markdown file to confirm it |
| Picture-in-picture: route tracker | ✅ | With a GPX track from your watch or app: a small map in the top-right corner updates distance, climb and elapsed time shot by shot, and an elevation progress bar with waypoints runs along the bottom. Landscape films only |
| Picture-in-picture: two clips in one frame | ✅ | Footage from two times or places shown together: a left/right or top/bottom split (you can choose which part of each clip is kept), or one clip shrunk into a small window in a corner |
| Training template | ✅ | Running / strength / cycling: no voice-over, on-screen captions explain the shot (which km, pace, what you are doing); an animated intro shows the venue and the plan; simple cuts; you decide whether to keep live voices; a dedicated cover with the date, venue and workout |
| Opening sequence | ✅ fast-cut | The opening style is an option. One style for now: a fast-cut opening that cuts faster and faster, with its own original music and title, optionally starting on a line of live sound; or choose no opening. The film's BGM starts after the opening automatically |
| ↳ More opening styles | 🚧 Planned | (placeholder, to be added) |
| Xiaohongshu cover and hashtags | ✅ | Cover: hero image + title + thumbnails, grabbed from the footage the film uses, or from your photos; hashtags: 10 picked from the episode's theme |

## Requirements

| Requirement | Notes |
|---|---|
| macOS | The draft encryption library only supports Windows, so this project writes plaintext drafts that JianYing for macOS encrypts on first open |
| JianYing Pro 11.6 (VideoFusion-macOS) | The version number is read from the local install each time, so JianYing upgrades need no code changes, but rerun the self-check after upgrading |
| Python ≥ 3.10 + [uv](https://docs.astral.sh/uv/) | Each script declares its dependencies in its header (PEP 723) and `uv run --script` installs them on first run: numpy, pillow, pymediainfo, pyJianYingDraft (pinned at commit `69cee12`) |
| ffmpeg / ffprobe | `brew install ffmpeg` recommended (needs `h264_videotoolbox` and `silencedetect`; loudness is measured with `ebur128`) |
| About 500 MB of disk space | Local Whisper small model, downloaded on the first transcription |
| A coding agent that reads Agent Skills and can look at images: Claude Code, Codex, Antigravity and others | Orchestrates the steps, reads the contact sheets and writes the story script |

## Install and use

Pick one of three ways:

```bash
# 1. skills CLI: installs into the agent you use; update later with `npx skills update -g`
npx skills add siliconhiker/vlog-autocut -g -a claude-code    # Claude Code: ~/.claude/skills/
npx skills add siliconhiker/vlog-autocut -g -a codex          # Codex: ~/.codex/skills/
npx skills add siliconhiker/vlog-autocut -g -a antigravity    # Antigravity: ~/.gemini/antigravity/skills/
```

```text
# 2. Claude Code only: install as a plugin; the skill name gets the plugin prefix (vlog-autocut:vlog-autocut)
/plugin marketplace add siliconhiker/vlog-autocut
/plugin install vlog-autocut@vlog-autocut
```

```bash
# 3. git clone + symlink, for development: repo changes take effect immediately (link into your agent's skills folder, see option 1)
git clone https://github.com/siliconhiker/vlog-autocut.git && cd vlog-autocut
mkdir -p ~/.claude/skills
ln -sfn "$PWD/skills/vlog-autocut" ~/.claude/skills/vlog-autocut
```

The skills CLI copies only the `skills/vlog-autocut/` folder (skill instructions, scripts, vendored modules), without the promo video and design docs in `docs/`; the plugin clones the whole repo and reads the skill from that folder.

Then tell your agent (Claude Code, Codex, Antigravity, …):

```text
Cut the ~/Videos/my-trip folder into a travel vlog with live sound only and a fast-cut opening. Background: a two-day hike. Use ~/Music/xxx.mp3 as BGM.
I'm going to Gouqi Island for two days next week. Write me a shooting script.
I'm back; the footage is in ~/Videos/gouqi. Cut it to the shooting script.
My voice-over is in ~/Voice/gouqi/ and the footage in ~/Videos/gouqi. Cut it to the voice-over, with ~/Music/xxx.mp3 as BGM.
```

You can also run the steps by hand (`S=<skills folder>/vlog-autocut/scripts`, e.g. `~/.claude/skills/…` or `~/.codex/skills/…`; `W=<footage folder>/_autocut`):

```bash
uv run --script $S/probe.py ~/Videos/my-trip
uv run --script $S/frames.py --work $W
uv run --script $S/transcribe.py --work $W --context "two-day hike" --language en     # default is zh; auto also works
# The agent reads the $W/contact/ sheets, writes $W/scene_notes.json, and checks orientation
uv run --script $S/notes.py --work $W
uv run --script $S/orient.py --work $W --flip c012 --bad c005@12
# The agent writes $W/narration_plan.json (format in skills/vlog-autocut/references/narration.md); `sync.py` generates 剪辑确认.md for you to confirm
# Optional: fast-cut opening (the agent writes $W/opening_plan.json, see references/opening.md)
uv run --script $S/opening.py --work $W --check                # check in/out points, print the timeline
uv run --script $S/opening.py --work $W                        # 1080p preview
uv run --script $S/opening.py --work $W --res 2160 --register   # 4K clip, registered; the arrangement says "opening": {"style": "fastcut"}
# Optional: analyse the beats of a song to sync to; the arrangement says "bgm": [{"path": "…", "beatsync": true}]
uv run --script $S/beatsync.py --work $W --song ~/Music/xxx.mp3 --analyze
uv run --script $S/narrate.py --work $W --dry-run     # trial layout: length of each item, shots picked, clips left unused
uv run --script $S/narrate.py --work $W
# Fully quit JianYing with ⌘Q
uv run --script $S/build.py --work $W --name my-trip-rough-cut --narration $W/narration_track.json --subs $W/subtitles.json
# Optional: route tracker overlay (GPX in the footage folder, waypoints in $W/route.json, see references/route.md); run after narrate.py and before build.py, and add --route $W/route_overlay.json to build
uv run --script $S/route.py --work $W --check                  # which kilometre each shot falls on
uv run --script $S/route.py --work $W                          # render the map card and the progress bar
# Optional: Xiaohongshu cover (images are written as clip@seconds or a file path)
uv run --script $S/cover.py --work $W --hero c018@3.7 --title 枸杞岛骑行 --sub 因祸得福 --thumb c027@3.9:祸
```

With your own narration, two extra steps come before the arrangement is written:

```bash
uv run --script $S/transcribe.py --work $W --narration ~/Voice/my-trip/ --context "two-day hike"
uv run --script $S/narrate.py --work $W --draft          # add --script $W/narration_script.json if you have a narration draft
# The agent picks footage for each sentence of the draft; feels rushed? add --pause-ratio 0.8 to the trial layout
```

Run the tests: `./run_tests.sh`

## Current limitations

- **Once JianYing opens a draft it encrypts it, and this project cannot read it back.** The scripts can't see or build on edits you make in JianYing; rebuilding overwrites the draft folder of the same name, so save a copy in JianYing first if you want to keep manual edits. To keep working from an edited version, export the video from JianYing and feed it back in as footage.
- **JianYing must be fully quit (⌘Q) while the draft is written**, or it overwrites the draft when it exits.
- macOS + JianYing Pro only; CapCut is untested.
- HDR footage from an iPhone (10-bit HLG) makes JianYing hang when it opens the draft: convert it to ordinary (SDR) copies with `sdr.py` before building. The conversion is slow (about 4× the clip length for 4K) and the colors differ slightly from the HDR original.
- The agent reads contact sheets (one frame every 8 seconds by default), so it misses action between frames; `frames.py --every 4` samples more densely.
- The agent cannot hear: speech comes from Whisper, and it cannot judge ambient sound or the mood of music; loudness is an ffmpeg measurement, not a judgement of how it sounds.
- Speech is only safe from cuts when it is written as a live segment; automatically picked visual segments don't look at whether anyone is talking.
- Orientation is sampled one frame every 8 seconds, so frames between samples can be missed.
- When several devices were used and their clocks weren't in sync, sorting by capture time goes wrong; fix capture times yourself first.
- When a chapter's footage is very fragmented (all short shots), rhythm adjustment can't avoid three short shots in a row.
- Whether JianYing 11.6 honours volumes above 100% written in the draft is not yet verified; the report lists those places, so listen to them once.
- Sentence boundaries come from Whisper and can be off by 0.2–0.5 s; the scripts only widen them, never narrow them, but you may still need to fix a timing in 剪辑确认.md.
- Beat sync only moves visual segments, which have no voice: the length of a narration line or a live segment is set by the line itself. To land a chapter exactly on the chorus you adjust the visual segment before it yourself; the script only reports how many seconds you are off.
- The BGM always fades out when the film ends; the cut is not adjusted to finish on the song's own ending.
- A song shorter than the stretch it covers is not an error: it loops from where it entered, with a warning, and cuts after the loop point are no longer on the beat. Add another song to stay beat-synced throughout.
- AI voice-over is not implemented yet. In the Markdown file you cannot drop a single automatically picked shot (add a must-have moment instead, or say so in the chat).
- The two Markdown files have a fixed format: ids must not be changed, only the listed things can be edited, and free-form remarks belong in the note line; syncing the files to your phone is up to you.
- Shot order in the shooting script only affects the script; within an automatically picked visual segment, shots still follow capture time for the most part.
- Drafts contain video / subtitle / voice-over / BGM / effect tracks, plus transitions, filters and animations on segments; no chapter-title text is added, and color is done in JianYing.

## Repository layout

```text
skills/vlog-autocut/                The skill itself (what npx skills / the plugin installs)
  SKILL.md                              Instructions for the agent (skill entry point)
  scripts/                              probe · frames · transcribe · notes · orient · story · match · plan · narrate · sync · sdr · beatsync · loudness · build · draft_cover · opening · route · cover · common
  references/                           How to think about the story (story_plan.md), shooting script and the two Markdown files (shoot_plan.md), arrangement format (narration.md), fast-cut opening (opening.md), training template (training.md), route tracker overlay (route.md), field-tested pitfalls (pitfalls.md)
  assets/                               Catalog of transitions / effects / filters (fx_catalog.json)
  vendor/video-script-refs/             Vendored directing-method docs from video-script (MIT, see Acknowledgements)
.claude-plugin/marketplace.json         Claude Code plugin manifest
tests/                                  pytest (./run_tests.sh)
docs/                                   Design spec, implementation plans, workflow diagram, promo video
```

Skill instructions and docs are written in Chinese.

## Acknowledgements

- **[GuanYixuan/pyJianYingDraft](https://github.com/GuanYixuan/pyJianYingDraft)** (Apache-2.0): Python library for generating JianYing drafts, the foundation for writing drafts here.
- **[aoguai/pyJianYingDraft](https://github.com/aoguai/pyJianYingDraft)** (Apache-2.0): maintained fork supporting the new draft format of JianYing 7+ / 11.6; this project pins its commit `69cee12`.
- **[zenstory-ai/video-recap-skills](https://github.com/zenstory-ai/video-recap-skills)** (MIT, © 2026 PiteChen): this project vendors the directing-method document from `video-script`. License text in [`vendor/LICENSE-video-recap-skills`](skills/vlog-autocut/vendor/LICENSE-video-recap-skills).
- **[cathrynlavery/diagram-design](https://github.com/cathrynlavery/diagram-design)** (MIT): the workflow diagram uses its design system.
- **[faster-whisper](https://github.com/SYSTRAN/faster-whisper)** (MIT): local speech transcription.
- **[FFmpeg](https://ffmpeg.org/)** (LGPL/GPL, installed on your system, not distributed with this project): inventory, silence detection, EBU R128 loudness measurement.
- The online tutorial 《剪映自动化粗剪 · 即抄提示词（适配剪映 11.6）》 (JianYing automated rough cut, copy-paste prompts for 11.6): source of lessons on version alignment, zero-copy footage and other pitfalls.

## License

The code is released under [MIT](LICENSE); vendored code under `vendor/` keeps its original MIT license.
