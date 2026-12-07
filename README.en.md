<h1 align="center">jianying-autocut</h1>

<p align="center"><a href="README.md">简体中文</a> | <b>English</b></p>

<p align="center">
  <b>Turn a folder of travel / vlog footage into a story-ordered rough-cut draft that JianYing Pro (剪映专业版) opens directly.</b><br>
  AI first understands the footage, then picks shots to a story and builds a JianYing draft with subtitles, voice-over and BGM. All you do is polish and export in JianYing.<br>
  Let Claude write the story, or plan a shooting script before you go and cut to it afterwards; for the voice, use live sound only, record your own narration, or go without a voice and just play BGM.
</p>

<p align="center">
  <img alt="macOS" src="https://img.shields.io/badge/macOS-only-111111?style=flat-square&logo=apple&logoColor=white">
  <img alt="JianYing Pro 11.6" src="https://img.shields.io/badge/JianYing%20Pro-11.6-081431?style=flat-square">
  <a href="https://www.python.org/"><img alt="Python 3.10+" src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white"></a>
  <img alt="Claude Code skill" src="https://img.shields.io/badge/Claude%20Code-skill-bf4520?style=flat-square">
  <a href="https://github.com/BeenLi/jianying-autocut/actions/workflows/test.yml"><img alt="test" src="https://img.shields.io/github/actions/workflow/status/BeenLi/jianying-autocut/test.yml?branch=main&style=flat-square&label=test"></a>
  <a href="./LICENSE"><img alt="License MIT" src="https://img.shields.io/badge/License-MIT-1F6FEB?style=flat-square"></a>
</p>

https://github.com/user-attachments/assets/e7c27388-6343-4862-a71c-0ee0be00a2b0

<p align="center"><sub>60-second demo (in Chinese): 62 raw clips → inventory and scoring → Claude reads the frames, Whisper transcribes speech → story → shot plan → JianYing draft. The footage comes from a real hike on Mount Lu, with faces blurred.
⬇ <a href="https://github.com/BeenLi/jianying-autocut/raw/main/docs/promo/promo.mp4">Download mp4</a></sub></p>

<details>
<summary>No video player? Click here for the GIF version</summary>
<img alt="Promo video, GIF version" src="docs/promo/promo.gif" width="100%">
</details>

---

## One flow, two choices

Every film goes through the same flow: the story is confirmed on a page and the pictures are laid out the same way. Before starting you settle two things:

| Choice | Options | Notes |
|:--|:--|:--|
| **Voice** | Live sound only (default) | All speech comes from the footage: talking to camera, conversations on location |
| | Your own narration | Record a voice-over first (the script can hold a narration draft); pictures follow each sentence |
| | No voice | Pictures, ambient sound and BGM only |
| | AI voice-over | 🚧 The option exists but is not implemented; choosing it reports "not supported yet" |
| **Opening** | Fast-cut opening | An opening that cuts faster and faster, with its own music and title, placed first; the BGM starts only after it ends |
| | No opening | The film starts on its first shot |
| | More opening styles | 🚧 Planned (placeholder) |

Where the story comes from is separate from those choices: Claude can write it after reviewing the footage, you can write a **shooting script** before you go and cut to it, or you can simply tell Claude the story.

The cut is laid out item by item, and there are only three kinds of item:

| Item | What it is | What sets its length |
|:--|:--|:--|
| Live segment | Picture and sound both from the footage (someone speaking, location sound worth hearing) | How long the line is |
| Visual segment | Pictures with no voice. Name the shots you want, or hand over a pile of clips and let it pick | You, or the shots that are kept; with BGM the cuts land on beats |
| Narration line | One sentence of your voice-over, with pictures following it (only with "your own narration") | How long the sentence is |

## Workflow

<p align="center">
  <img alt="jianying-autocut workflow: footage → inventory and scoring → Claude describes frames from contact sheets, local Whisper transcribes speech → Claude writes the story → arrangement and beat sync → confirm → build JianYing draft with subtitles" src="docs/workflow.png" width="100%">
</p>

| Step | What happens | Output (under `_autocut/`) |
|:--|:--|:--|
| **0&nbsp;Brief**<br><sub>you</sub> | Sort your footage yourself first; then the footage folder, the episode's theme (one word), a one-line background, which voice, fast-cut opening or not, BGM or not | — |
| **1&nbsp;Inventory**<br><sub>`probe.py`</sub> | Length, resolution, capture time, silences; clip ids stay stable per file | `inventory.csv` |
| **2&nbsp;Sample and score**<br><sub>`frames.py`</sub> | A key frame every 8 seconds, blur and exposure checks, contact sheets | `frames.csv` `contact/` |
| **3&nbsp;Understand the footage**<br><sub>Claude · `transcribe.py` · `notes.py` · `orient.py`</sub> | Claude writes scene notes from the contact sheets and checks orientation; local Whisper transcribes speech at no extra cost | `footage_brief.md`, `orientation.json` |
| **4&nbsp;Write the story**<br><sub>Claude</sub> | Hook / setup / turn / climax / ending, written as an item-by-item arrangement and published to a page. With a shooting script, Claude matches footage to the planned shots instead | The page (Claude Artifact) |
| **4.5&nbsp;Fast-cut opening**<br><sub>Claude · `opening.py`</sub> | If you chose it: Claude picks scenery / genre highlights / story / surprises into a beat sheet; opens on a line of live sound, cuts faster and faster, lands the title after a black beat, with original music | `opening/*_快切开场_*.mp4` |
| **5&nbsp;Trial layout**<br><sub>`narrate.py --dry-run` · `beatsync.py --analyze`</sub> | Picks shots, avoids bad frames, snaps to beats and works out how long each item is; the picked shots and the unused clips are written back to the page | — |
| **6&nbsp;Confirm**<br><sub>you</sub> | Confirm pictures, lengths, transitions and effects item by item on the page; changes trigger another trial layout | — |
| **7&nbsp;Build draft**<br><sub>`narrate.py` · `build.py`</sub> | Main video track + subtitles + voice-over + BGM + transitions and effects, read back and self-checked after writing | `shots.csv`, JianYing draft |
| **7.5&nbsp;Cover**<br><sub>Claude · `cover.py`</sub> | Optional: Claude picks a hero image and thumbnails and distils a title from the story; once you confirm, it composes a Xiaohongshu cover (4:3 for landscape films, 3:4 for portrait) | `封面/*.png` |
| **7.6&nbsp;Hashtags**<br><sub>Claude</sub> | Optional: 10 Xiaohongshu hashtags from the episode's theme, places and story highlights, on one line ready to paste | — |
| **8&nbsp;Polish and export**<br><sub>you</sub> | Color, subtitle edits and export in JianYing | Final video |

You confirm twice in total: the brief at step 0, and the page at step 6.

### Shooting script: write it before you go, cut to it afterwards

1. **Before shooting**: tell Claude where you are going, for how long and what the story is. It writes a shooting script:
   chapters, a shot list (shot size, length, tips), talking-to-camera points, and a narration draft per chapter if you will
   record your own narration. The script is published as a Claude Artifact page only you can open.
2. **On location**: open the page on your phone, tick each shot as you get it and jot notes; add, edit or remove shots on the spot.
3. **After shooting**: steps 1–3 run as usual, and step 4 does not invent a story: Claude matches footage to each planned shot
   and writes the matches in as the suggested pictures for each item. Switch the same page to "剪辑" (edit) to confirm item by
   item, swap pictures and change lengths; missed shots are flagged.

No script, just a story you told Claude, or a story Claude wrote? You confirm it on the same kind of page.

### Your own narration

1. **Record**: one long take (slips and retakes are fine) or one file per chapter. If the script has a narration draft, the page's
   "录音稿" (recording script) view works as a teleprompter.
2. **Transcribe and draft**: `transcribe.py --narration` transcribes sentence by sentence (with word timings) and
   `narrate.py --draft` builds a first draft: only the last take of a repeated sentence is kept, and with a narration draft the
   transcript is aligned to it sentence by sentence, so slips and chatter are skipped by default.
3. **Pick footage**: Claude chooses footage for each sentence, drops in live sound where it matters and visual segments where
   nobody speaks; the voice-over pauses there.
4. **Lay out the timeline**: `narrate.py` sets every shot's length from the voice-over and cuts the picture 0.3 s before each
   sentence starts (J-cut); pauses are shortened in proportion, cut in the middle so the room tone survives; the same clip never
   appears twice in a row.
5. **Mix**: speech from each recording source is normalised to -16 LUFS, the footage's own sound sits underneath, and the music
   holds one steady ducked level for the whole film, rising only in long gaps without speech. Every sentence is checked to be
   at least 12 LU above the music.

Full rules in [`references/narration.md`](skills/jianying-autocut/references/narration.md) (Chinese).

## Features

Main features:

| Feature | Status | Notes |
|---|---|---|
| First-draft story script | ✅ | Tell it the episode's theme, the background and how you want the story told; it writes a complete first draft (chapters, shots, talking points and narration) and publishes it as a page for you to keep editing |
| Story structure suggestions | ✅ (you decide) | The opening hook, the contrasts and turns in the middle, the lift at the end: the agent works these out from the footage and proposes them, often from an angle you hadn't thought of; how the story is finally told is still settled by talking it through with you |
| BGM matching | ✅ | Picks songs from your local music library to fit the footage and the story: tempo, lyrics and the story behind the song; cuts in segments without speech land on beats, and the music ducks while people talk |
| Opening sequence | ✅ fast-cut | The opening style is an option. One style for now: a fast-cut opening that cuts faster and faster, with its own original music and title, optionally starting on a line of live sound; or choose no opening. The film's BGM starts after the opening automatically |
| ↳ More opening styles | 🚧 Planned | (placeholder, to be added) |
| Xiaohongshu cover | ✅ | Hero image + title + thumbnails, grabbed from the footage the film uses, or from your photos |

Also:

| Feature | Status | Notes |
|---|---|---|
| Sort your footage before you start | You do it | Before handing over to the agent, go through the footage folder yourself and move out what you know you won't use; start once everything left might be used |
| Footage understanding | ✅ | Claude writes scene notes from sampled frames, local Whisper transcribes speech; blurry, overexposed and tilted footage is avoided automatically |
| Condensed footage | ✅ | Hand over a pile of clips and let it pick: only the best few shots of each clip are kept and poor-quality clips are dropped, so the kept shots set the length; or say how long the segment should be |
| Four voice options | ✅ | Live sound only, your own narration (footage picked per sentence; retakes and slips skipped automatically), or no voice with BGM only; speech and music are balanced by measured loudness |
| Speech subtitles | ✅ | Claude picks the meaningful live lines and adds bottom subtitles |
| Transitions, effects, filters | ✅ | Claude suggests them only at story beats and you confirm each one on the page |
| Xiaohongshu hashtags | ✅ | 10 picked from the episode's theme |
| AI voice-over (TTS) | 🚧 option reserved | Not implemented yet; choosing it reports clearly that it is unsupported |
| Color, speed ramps, export | ❌ | Left to JianYing |

## Input and output

**Input**

- Footage folder: `.mp4` `.mov` `.m4v` `.mkv` `.avi` `.mts` `.m2ts` `.mxf` (subfolders are scanned recursively)
- The episode's theme and a one-line background (helps with understanding the footage and reduces transcription errors); which voice, and whether you want the fast-cut opening
- BGM (optional): local `.mp3` / `.flac` / `.m4a` (NetEase Cloud Music `.ncm` files are encrypted and cannot be used)
- Voice-over recordings (when you record your own narration): `.m4a` `.mp3` `.wav` `.aac` `.flac`, one file or a folder (sorted by file name)
- Shooting script (optional): ask Claude for one before you go, keep the link and hand it back when you edit

**Output**: a JianYing Pro draft in JianYing's "Global settings → Draft location" (default `~/Movies/JianyingPro/User Data/Projects/com.lveditor.draft/<draft name>/`)

| File | Contents |
|---|---|
| `draft_info.json` | Draft body (plaintext JSON, version matching the local JianYing, `164.0.0` for 11.6): main video track, subtitle track (optional), voice-over audio track (with your own narration), BGM audio track, effect track (optional) |
| `draft_meta_info.json` | Draft metadata |

Footage is **not copied** into the draft; only absolute paths are recorded, so don't move or rename footage after building. JianYing encrypts these files itself the first time it opens them.

All intermediate files live in `<footage folder>/_autocut/`, and every step can be rerun on its own.

## Requirements

| Requirement | Notes |
|---|---|
| macOS | The draft encryption library only supports Windows, so this project writes plaintext drafts that JianYing for macOS encrypts on first open |
| JianYing Pro 11.6 (VideoFusion-macOS) | The version number is read from the local install each time, so JianYing upgrades need no code changes, but rerun the self-check after upgrading |
| Python ≥ 3.10 + [uv](https://docs.astral.sh/uv/) | Each script declares its dependencies in its header (PEP 723) and `uv run --script` installs them on first run: numpy, pillow, pymediainfo, pyJianYingDraft (pinned at commit `69cee12`) |
| ffmpeg / ffprobe | `brew install ffmpeg` recommended (needs `h264_videotoolbox` and `silencedetect`; loudness is measured with `ebur128`) |
| About 500 MB of disk space | Local Whisper small model, downloaded on the first transcription |
| Claude Code (or another coding agent that reads Agent Skills) | Orchestrates the steps and writes the story script |
| A claude.ai account (optional) | The shooting-script page is a Claude Artifact; open it on your phone signed in to claude.ai. Without it, edit the JSON directly |

## Install and use

Pick one of three ways:

```bash
# 1. skills CLI: copies the skill to ~/.claude/skills/jianying-autocut; update later with `npx skills update -g`
npx skills add BeenLi/jianying-autocut -g -a claude-code
```

```text
# 2. Claude Code plugin: run inside Claude Code; the skill name gets the plugin prefix (jianying-autocut:jianying-autocut)
/plugin marketplace add BeenLi/jianying-autocut
/plugin install jianying-autocut@jianying-autocut
```

```bash
# 3. git clone + symlink, for development: repo changes take effect immediately
git clone https://github.com/BeenLi/jianying-autocut.git && cd jianying-autocut
mkdir -p ~/.claude/skills
ln -sfn "$PWD/skills/jianying-autocut" ~/.claude/skills/jianying-autocut
```

The skills CLI copies only the `skills/jianying-autocut/` folder (skill instructions, scripts, vendored modules), without the promo video and design docs in `docs/`; the plugin clones the whole repo and reads the skill from that folder.

Then tell Claude Code:

```text
Cut the ~/Videos/my-trip folder into a travel vlog with live sound only and a fast-cut opening. Background: a two-day hike. Use ~/Music/xxx.mp3 as BGM.
I'm going to Gouqi Island for two days next week. Write me a shooting script.
I'm back; the footage is in ~/Videos/gouqi. Cut it to the shooting script.
My voice-over is in ~/Voice/gouqi/ and the footage in ~/Videos/gouqi. Cut it to the voice-over, with ~/Music/xxx.mp3 as BGM.
```

You can also run the steps by hand (`S=~/.claude/skills/jianying-autocut/scripts`, `W=<footage folder>/_autocut`):

```bash
uv run --script $S/probe.py ~/Videos/my-trip
uv run --script $S/frames.py --work $W
uv run --script $S/transcribe.py --work $W --context "two-day hike" --language en     # default is zh; auto also works
# Claude reads the $W/contact/ sheets, writes $W/scene_notes.json, and checks orientation
uv run --script $S/notes.py --work $W
uv run --script $S/orient.py --work $W --flip c012 --bad c005@12
# Claude writes $W/narration_plan.json (format in skills/jianying-autocut/references/narration.md), or publishes it as a page for you to confirm
# Optional: fast-cut opening (Claude writes $W/opening_plan.json, see references/opening.md)
uv run --script $S/opening.py --work $W --check                # check in/out points, print the timeline
uv run --script $S/opening.py --work $W                        # 1080p preview
uv run --script $S/opening.py --work $W --res 2160 --register   # 4K clip, registered; the arrangement says "opening": {"style": "fastcut"}
# Optional: analyse the beats of a song to sync to; the arrangement says "bgm": [{"path": "…", "beatsync": true}]
uv run --script $S/beatsync.py --work $W --song ~/Music/xxx.mp3 --analyze
uv run --script $S/narrate.py --work $W --dry-run     # trial layout: length of each item, shots picked, clips left unused
uv run --script $S/narrate.py --work $W
# Fully quit JianYing with ⌘Q
uv run --script $S/build.py --work $W --name my-trip-rough-cut --narration $W/narration_track.json --subs $W/subtitles.json
# Optional: Xiaohongshu cover (images are written as clip@seconds or a file path)
uv run --script $S/cover.py --work $W --hero c018@3.7 --title 枸杞岛骑行 --sub 因祸得福 --thumb c027@3.9:祸
```

With your own narration, two extra steps come before the arrangement is written:

```bash
uv run --script $S/transcribe.py --work $W --narration ~/Voice/my-trip/ --context "two-day hike"
uv run --script $S/narrate.py --work $W --draft          # add --script $W/narration_script.json if you have a narration draft
# Claude picks footage for each sentence of the draft; feels rushed? add --pause-ratio 0.8 to the trial layout
```

Run the tests: `./run_tests.sh`

## Current limitations

- **Once JianYing opens a draft it encrypts it, and this project cannot read it back.** The scripts can't see or build on edits you make in JianYing; rebuilding overwrites the draft folder of the same name, so save a copy in JianYing first if you want to keep manual edits. To keep working from an edited version, export the video from JianYing and feed it back in as footage.
- **JianYing must be fully quit (⌘Q) while the draft is written**, or it overwrites the draft when it exits.
- macOS + JianYing Pro only; CapCut is untested.
- Claude reads contact sheets (one frame every 8 seconds by default), so it misses action between frames; `frames.py --every 4` samples more densely.
- Claude cannot hear: speech comes from Whisper, and it cannot judge ambient sound or the mood of music; loudness is an ffmpeg measurement, not a judgement of how it sounds.
- Speech is only safe from cuts when it is written as a live segment; automatically picked visual segments don't look at whether anyone is talking.
- Orientation is sampled one frame every 8 seconds, so frames between samples can be missed.
- When several devices were used and their clocks weren't in sync, sorting by capture time goes wrong; fix capture times yourself first.
- When a chapter's footage is very fragmented (all short shots), rhythm adjustment can't avoid three short shots in a row.
- Whether JianYing 11.6 honours volumes above 100% written in the draft is not yet verified; the report lists those places, so listen to them once.
- Sentence boundaries come from Whisper and can be off by 0.2–0.5 s; the scripts only widen them, never narrow them, but you may still need to fix a timing on the page.
- Beat sync only moves visual segments, which have no voice: the length of a narration line or a live segment is set by the line itself. To land a chapter exactly on the chorus you adjust the visual segment before it yourself; the script only reports how many seconds you are off.
- The BGM always fades out when the film ends; the cut is not adjusted to finish on the song's own ending.
- A song shorter than the stretch it covers is not an error: it loops from where it entered, with a warning, and cuts after the loop point are no longer on the beat. Add another song to stay beat-synced throughout.
- AI voice-over is not implemented yet. On the page you cannot drop a single automatically picked shot (add a must-have moment instead, or say so in the chat).
- The shooting-script page needs a network connection and a claude.ai sign-in; shot order on the page only affects the script, and shots within a chapter are still ordered by capture time in the cut.
- Drafts contain video / subtitle / voice-over / BGM / effect tracks, plus transitions, filters and animations on segments; no chapter-title text is added, and color is done in JianYing.

## Repository layout

```text
skills/jianying-autocut/                The skill itself (what npx skills / the plugin installs)
  SKILL.md                              Instructions for the agent (skill entry point)
  scripts/                              probe · frames · transcribe · notes · orient · story · match · plan · narrate · beatsync · loudness · build · opening · cover · common
  references/                           How to think about the story (story_plan.md), shooting-script page (shoot_plan.md), arrangement format (narration.md), fast-cut opening (opening.md), field-tested pitfalls (pitfalls.md)
  assets/                               Shooting-script page template (shoot_plan_page.html)
  vendor/video-script-refs/             Vendored directing-method docs from video-script (MIT, see Acknowledgements)
.claude-plugin/marketplace.json         Claude Code plugin manifest
tests/                                  pytest (./run_tests.sh)
docs/                                   Design spec, implementation plans, workflow diagram, promo video
```

Skill instructions and docs are written in Chinese.

## Acknowledgements

- **[GuanYixuan/pyJianYingDraft](https://github.com/GuanYixuan/pyJianYingDraft)** (Apache-2.0): Python library for generating JianYing drafts, the foundation for writing drafts here.
- **[aoguai/pyJianYingDraft](https://github.com/aoguai/pyJianYingDraft)** (Apache-2.0): maintained fork supporting the new draft format of JianYing 7+ / 11.6; this project pins its commit `69cee12`.
- **[zenstory-ai/video-recap-skills](https://github.com/zenstory-ai/video-recap-skills)** (MIT, © 2026 PiteChen): this project vendors the directing-method document from `video-script`. License text in [`vendor/LICENSE-video-recap-skills`](skills/jianying-autocut/vendor/LICENSE-video-recap-skills).
- **[cathrynlavery/diagram-design](https://github.com/cathrynlavery/diagram-design)** (MIT): the workflow diagram uses its design system.
- **[faster-whisper](https://github.com/SYSTRAN/faster-whisper)** (MIT): local speech transcription.
- **[FFmpeg](https://ffmpeg.org/)** (LGPL/GPL, installed on your system, not distributed with this project): inventory, silence detection, EBU R128 loudness measurement.
- The online tutorial 《剪映自动化粗剪 · 即抄提示词（适配剪映 11.6）》 (JianYing automated rough cut, copy-paste prompts for 11.6): source of lessons on version alignment, zero-copy footage and other pitfalls.

## License

The code is released under [MIT](LICENSE); vendored code under `vendor/` keeps its original MIT license.
