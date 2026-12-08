import { Audio, Video } from "@remotion/media";
import { AbsoluteFill, Img, interpolate, Sequence, staticFile, useCurrentFrame } from "remotion";
import { DATA, type Scene } from "../timeline";
import { C, Card, clamp, fadeIn, FONT, MONO, Paper, StageTag, Typed, useSpring, Waveform } from "../ui";

const ft = (p: string) => staticFile(`footage/${p}`);

/* 0 冷开场：快切开场的后半段（夜路 → 黑场 → 标题，带它自己的原创音乐），然后亮出这次要讲什么 */
export const Cold: React.FC<{ s: Scene }> = ({ s }) => {
  const f = useCurrentFrame();
  const o = fadeIn(f, s.pre - 6, 14);
  return (
    <AbsoluteFill style={{ background: "#000" }}>
      <Sequence durationInFrames={s.pre + 12}>
        <Video src={ft("opening.mp4")} trimBefore={348} style={{ width: "100%", height: "100%" }} volume={(fr) => interpolate(fr, [s.pre - 12, s.pre + 10], [1, 0], clamp)} />
      </Sequence>
      <AbsoluteFill style={{ opacity: o }}>
        <Paper>
          <AbsoluteFill style={{ justifyContent: "center", alignItems: "center", gap: 26 }}>
            <div style={{ fontSize: 34, letterSpacing: 8, color: C.accent }}>JIANYING-AUTOCUT 2.0</div>
            <div style={{ fontSize: 96, fontWeight: 700 }}>一次完整的出片</div>
            <div style={{ fontSize: 40, color: C.sub }}>拍摄前 → 拍摄 → 定调 → Agent 剪 → 打磨 → 发布</div>
          </AbsoluteFill>
        </Paper>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

/* 1 拍摄前：手机里的拍摄脚本.md（示例），慢慢往下滚 */
export const ShootPlan: React.FC<{ s: Scene }> = ({ s }) => {
  const sp = useSpring(s.lead);
  return (
    <Paper>
      <StageTag title="拍摄前 · 想拍什么" who="你 + Agent" />
      <div style={{ position: "absolute", left: 150, top: 230, width: 760, fontSize: 40, lineHeight: 1.7, color: C.sub, opacity: sp }}>
        <div style={{ fontSize: 54, color: C.ink, fontWeight: 600, marginBottom: 20 }}>拍摄脚本.md</div>
        <div>Agent 按你想讲的故事，写出每个镜头</div>
        <div>和「大概可以说什么」</div>
        <div style={{ marginTop: 30, color: C.accent }}>拍的时候想勾就勾，不勾也行</div>
        <div style={{ color: C.accent }}>剪的时候，Agent 只看素材</div>
        <div style={{ marginTop: 30, fontSize: 26 }}>示例：虚构的两天徒步</div>
      </div>
      <div style={{ position: "absolute", right: 560, top: 200, width: 460, height: 653, borderRadius: 56, background: "#111", padding: 16, transform: `translateY(${(1 - sp) * 80}px)`, opacity: sp, boxShadow: "0 30px 80px rgba(0,0,0,0.25)" }}>
        <div style={{ width: "100%", height: "100%", borderRadius: 42, overflow: "hidden", background: "#fff" }}>
          <Img src={staticFile("examples/shoot.png")} style={{ width: "100%", display: "block" }} />
        </div>
      </div>
    </Paper>
  );
};

/* 2 拍摄：先走几个原速的现场镜头，再铺开 101 段素材的素材墙 */
const CLIPS = [
  { src: "c009.mp4", trim: 0 }, { src: "c010.mp4", trim: 12 }, { src: "c017.mp4", trim: 0 }, { src: "c012.mp4", trim: 0 },
];
const WALL = Array.from({ length: 101 }, (_, i) => `c${String(i + 1).padStart(3, "0")}`);
export const Shoot: React.FC<{ s: Scene }> = ({ s }) => {
  const f = useCurrentFrame();
  const per = Math.round(s.pre / CLIPS.length) + 10;
  const wallStart = s.lead + s.pre;
  const n = Math.round(interpolate(f, [wallStart, wallStart + 70], [0, 101], clamp));
  const cnt = (to: number) => Math.round(interpolate(f, [wallStart, wallStart + 70], [0, to], clamp));
  return (
    <Paper>
      {CLIPS.map((c, i) => (
        <Sequence key={c.src} from={s.lead + i * (per - 10)} durationInFrames={per}>
          <AbsoluteFill style={{ opacity: Math.min(1, interpolate(f - s.lead - i * (per - 10), [0, 6], [0, 1], clamp)) }}>
            <Video src={ft(c.src)} trimBefore={c.trim} muted style={{ width: "100%", height: "100%", objectFit: "cover" }} />
          </AbsoluteFill>
        </Sequence>
      ))}
      <Sequence from={wallStart - 8}>
        <Paper>
          <StageTag title="拍摄 · 重点" who="你" />
          <div style={{ position: "absolute", left: 96, top: 190, width: 1310, display: "grid", gridTemplateColumns: "repeat(13, 1fr)", gap: 6 }}>
            {WALL.map((id, i) => (
              <Img key={id} src={ft(`wall/${id}.jpg`)} style={{ width: "100%", aspectRatio: "16/9", objectFit: "cover", borderRadius: 4, opacity: i < n ? 1 : 0, transform: `scale(${i < n ? 1 : 0.6})` }} />
            ))}
          </div>
          <div style={{ position: "absolute", right: 60, top: 330, width: 430, fontSize: 34, color: C.sub, lineHeight: 1.5 }}>
            <div><span style={{ fontSize: 110, fontWeight: 700, color: C.accent }}>{cnt(101)}</span> 段素材</div>
            <div>约 <b style={{ color: C.ink, fontSize: 52 }}>{cnt(23)}</b> 分钟 · <b style={{ color: C.ink, fontSize: 52 }}>{cnt(12)}</b> GB</div>
            <div style={{ fontSize: 25, marginTop: 14, whiteSpace: "nowrap" }}>运动相机 68 · 手机 30 · 同行人 3</div>
            <div style={{ fontSize: 40, marginTop: 40, color: C.ink, fontWeight: 600 }}>拍得越多，<br />能讲的故事越多</div>
          </div>
        </Paper>
      </Sequence>
    </Paper>
  );
};

/* 3 定调：你的话一句句打出来，右边三个开关 */
const TONE = [
  "素材在「2026_12_05 杭州标毅越野跑」，主题：拉练。",
  "好玩的瞬间：大巴半路坏了；领队说「我本来是来标毅拉练的」；天黑以后打着头灯下撤。",
  "剪辑思路：白天快，夜里慢下来，最后落在「毕业」。",
  "故事核心：标毅线是杭州户外圈的毕业线，走完要勇气，下撤更要勇气。",
];
export const Tone: React.FC<{ s: Scene }> = ({ s }) => {
  const f = useCurrentFrame();
  const sp = useSpring(s.lead);
  let at = s.lead + 6;
  const toggles = [["补旁白", "自己录"], ["开场", "快切开场"], ["BGM", "本地曲库 · 4 首"]];
  return (
    <Paper>
      <StageTag title="定调" who="你" />
      <Card style={{ position: "absolute", left: 96, top: 200, width: 1080, padding: "36px 44px", opacity: sp }}>
        <div style={{ fontSize: 26, color: C.sub, marginBottom: 18 }}>你 → Agent</div>
        {TONE.map((t) => {
          const start = at;
          at += Math.ceil((t.length / 16) * 30) + 10;
          return <div key={t} style={{ fontSize: 36, lineHeight: 1.55, marginBottom: 14, minHeight: 56 }}><Typed text={t} start={start} cps={16} /></div>;
        })}
      </Card>
      <div style={{ position: "absolute", right: 96, top: 330, width: 520, display: "flex", flexDirection: "column", gap: 26 }}>
        {toggles.map(([k, v], i) => {
          const on = f > at + i * 14;
          return (
            <Card key={k} style={{ padding: "24px 30px", display: "flex", alignItems: "center", justifyContent: "space-between", opacity: fadeIn(f, s.lead + 10 + i * 6) }}>
              <div><div style={{ fontSize: 38, fontWeight: 600 }}>{k}</div><div style={{ fontSize: 26, color: C.sub }}>{v}</div></div>
              <div style={{ width: 96, height: 52, borderRadius: 26, background: on ? C.accent : "#d6d8de", position: "relative" }}>
                <div style={{ position: "absolute", top: 5, left: on ? 49 : 5, width: 42, height: 42, borderRadius: 21, background: "#fff" }} />
              </div>
            </Card>
          );
        })}
      </div>
    </Paper>
  );
};

/* 4 看懂素材：联系表被逐格扫过，旁边打出画面描述；下面是本机转写 */
const SHEET = ["c011", "c012", "c013", "c017", "c020", "c021", "c029", "c031", "c034", "c035", "c036", "c038", "c055", "c057", "c063", "c084", "c095", "c100"];
export const Understand: React.FC<{ s: Scene }> = ({ s }) => {
  const f = useCurrentFrame();
  const sp = useSpring(s.lead);
  const cur = Math.floor(interpolate(f, [s.lead, s.dur], [0, SHEET.length], clamp));
  const lines = DATA.brief;
  const per = Math.max(20, Math.floor((s.dur - s.lead) / lines.length));
  return (
    <Paper>
      <StageTag title="Agent 看懂素材" who="Agent" />
      <div style={{ position: "absolute", left: 96, top: 200, width: 820, display: "grid", gridTemplateColumns: "repeat(6, 1fr)", gap: 6, opacity: sp, background: "#111", padding: 10, borderRadius: 10 }}>
        {SHEET.map((id, i) => (
          <div key={id} style={{ position: "relative" }}>
            <Img src={ft(`wall/${id}.jpg`)} style={{ width: "100%", aspectRatio: "16/9", objectFit: "cover", display: "block" }} />
            <div style={{ position: "absolute", left: 4, bottom: 2, fontSize: 14, color: "#fff", fontFamily: MONO }}>{id}</div>
            {i === cur ? <div style={{ position: "absolute", inset: -3, border: `4px solid ${C.accent}` }} /> : null}
          </div>
        ))}
      </div>
      <div style={{ position: "absolute", left: 96, top: 640, fontSize: 24, color: C.sub }}>联系表：每 8 秒抽一帧，糊的、过曝的自动标出来</div>
      <Card style={{ position: "absolute", left: 980, top: 310, width: 844, height: 320, padding: "26px 32px", overflow: "hidden", opacity: sp }}>
        <div style={{ fontSize: 24, color: C.sub, fontFamily: MONO, marginBottom: 12 }}>footage_brief.md</div>
        {lines.map((l, i) => (
          <div key={l.clip} style={{ fontSize: 26, lineHeight: 1.5, marginBottom: 8, opacity: fadeIn(f, s.lead + i * per) }}>
            <b style={{ fontFamily: MONO, color: C.accent }}>{l.clip}</b> <Typed text={l.text.slice(0, 34)} start={s.lead + i * per} cps={30} />
          </div>
        ))}
      </Card>
      <Card style={{ position: "absolute", left: 980, top: 650, width: 844, padding: "18px 32px", opacity: sp }}>
        <div style={{ display: "flex", justifyContent: "space-between", fontSize: 24, color: C.sub, marginBottom: 10 }}><span style={{ fontFamily: MONO }}>Whisper · 语音转写</span><span style={{ color: C.green }}>● 本机运行</span></div>
        {DATA.speech.map((t, i) => <div key={t} style={{ fontSize: 25, lineHeight: 1.45, opacity: fadeIn(f, s.lead + 20 + i * 18) }}>「{t}」</div>)}
      </Card>
      <div style={{ position: "absolute", left: 96, top: 700, width: 820, fontSize: 30, color: C.ink, lineHeight: 1.5, opacity: fadeIn(f, s.lead + 40) }}>原片和音频不离开你的 Mac，<br />Agent 只看联系表缩略图</div>
    </Paper>
  );
};

/* 5 写故事 · 选 BGM：九章排开，下面是 BGM 波形、拍点和段落 */
export const Story: React.FC<{ s: Scene }> = ({ s }) => {
  const f = useCurrentFrame();
  const ch = DATA.chapters;
  const bg = DATA.bgm;
  const prog = interpolate(f, [s.lead + 40, s.dur - 10], [0, 1], clamp);
  const last = bg[bg.length - 1];
  const beats = last.tempo && last.dur ? Array.from({ length: 40 }, (_, i) => (13.8 + i * (60 / last.tempo!) * 4) / last.dur!).filter((x) => x < 1) : [];
  return (
    <Paper>
      <StageTag title="写故事 · 选 BGM" who="Agent" />
      <div style={{ position: "absolute", left: 96, top: 310, right: 96, display: "flex", gap: 12 }}>
        {ch.map((c, i) => {
          const sp = interpolate(f, [s.lead + i * 5, s.lead + i * 5 + 10], [0, 1], clamp);
          const fn = i === 0 ? "钩子" : i < 3 ? "铺垫" : i === 4 ? "转折" : i === 7 ? "高潮" : i === 8 ? "收尾" : "";
          return (
            <Card key={c} style={{ flex: 1, padding: "18px 14px", textAlign: "center", opacity: sp, transform: `translateY(${(1 - sp) * 30}px)`, borderTop: fn ? `5px solid ${C.accent}` : undefined }}>
              <div style={{ fontSize: 20, color: C.accent, height: 28 }}>{fn}</div>
              <div style={{ fontSize: 26, fontWeight: 600, lineHeight: 1.3 }}>{c}</div>
            </Card>
          );
        })}
      </div>
      <div style={{ position: "absolute", left: 96, top: 455, fontSize: 28, color: C.sub }}>BGM：从本地曲库挑 · 在本机分析拍点和段落（这里只画波形，不放歌）</div>
      {bg.map((b, i) => (
        <div key={b.name} style={{ position: "absolute", left: 96, top: 505 + i * 94, display: "flex", alignItems: "center", gap: 24, opacity: fadeIn(f, s.lead + 20 + i * 6) }}>
          <div style={{ width: 420, fontSize: 28 }}>{b.name}{b.tempo ? <span style={{ color: C.accent, fontSize: 22 }}>  {b.tempo} BPM</span> : null}</div>
          <Waveform peaks={b.peaks} w={1270} h={72} color={i === bg.length - 1 ? C.accent : C.blue} progress={prog} beats={i === bg.length - 1 ? beats : undefined} />
        </div>
      ))}
    </Paper>
  );
};

/* 6 录旁白：旁白稿.md（示例）+ 这一期 6 段真实录音的波形 */
export const Voice: React.FC<{ s: Scene }> = ({ s }) => {
  const f = useCurrentFrame();
  const sp = useSpring(s.lead);
  const prog = interpolate(f, [s.lead, s.dur], [0, 1], clamp);
  return (
    <Paper>
      <StageTag title="录旁白" who="你" />
      <Card style={{ position: "absolute", left: 96, top: 190, width: 620, height: 820, overflow: "hidden", opacity: sp }}>
        <Img src={staticFile("examples/narration.png")} style={{ width: "100%" }} />
      </Card>
      <div style={{ position: "absolute", left: 790, top: 200, fontSize: 30, color: C.sub }}>这一期的 6 段录音</div>
      {DATA.voice.map((v, i) => (
        <div key={v.name} style={{ position: "absolute", left: 790, top: 320 + i * 96, display: "flex", alignItems: "center", gap: 20, opacity: fadeIn(f, s.lead + i * 5) }}>
          <div style={{ width: 240, fontSize: 26, whiteSpace: "nowrap" }}>{v.name}.m4a</div>
          <Waveform peaks={v.peaks} w={790} h={68} color={C.blue} progress={prog * 1.2 - i * 0.03} />
        </div>
      ))}
    </Paper>
  );
};

/* 7 试排 · 生成草稿：剪辑大纲（这一期的真实条目）→ 剪映时间线四条轨道 */
const TRACKS = [
  { name: "视频", color: "#3a6ea5", segs: [3, 2, 4, 2, 3, 5, 2, 3, 2, 4, 3, 2, 3] },
  { name: "字幕", color: "#7a6cc4", segs: [3, 1, 4, 3, 2, 5, 3, 4, 2, 4, 3] },
  { name: "旁白", color: "#bf4520", segs: [4, 1, 5, 2, 6, 1, 4, 3, 5] },
  { name: "BGM", color: "#2e7d5a", segs: [12, 14, 9] },
];
export const Draft: React.FC<{ s: Scene }> = ({ s }) => {
  const f = useCurrentFrame();
  const half = s.lead + Math.round((s.dur - s.lead) * 0.45);
  const fill = interpolate(f, [half, s.dur - 10], [0, 1], clamp);
  return (
    <Paper>
      <StageTag title="试排 · 生成剪映草稿" who="本地脚本" />
      <Card style={{ position: "absolute", left: 96, top: 190, width: 1300, height: 340, padding: "24px 34px", opacity: fadeIn(f, s.lead), overflow: "hidden" }}>
        <div style={{ fontSize: 24, color: C.sub, fontFamily: MONO, marginBottom: 12 }}>剪辑确认.md · 这一期的真实条目</div>
        {DATA.plan.map((it, i) => (
          <div key={it.id} style={{ display: "flex", gap: 14, fontSize: 25, lineHeight: 1.45, marginBottom: 8, opacity: fadeIn(f, s.lead + 6 + i * 6) }}>
            <span style={{ color: C.green }}>☑</span><b style={{ fontFamily: MONO }}>{it.id}</b><span style={{ color: C.accent }}>{it.type}</span>
            <span style={{ flex: 1, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{it.text}</span>
            <span style={{ fontFamily: MONO, color: C.sub }}>{it.clips.join(" ")}</span>
          </div>
        ))}
      </Card>
      <div style={{ position: "absolute", left: 96, top: 560, width: 1728, background: "#1c1e24", borderRadius: 18, padding: "26px 30px", opacity: fadeIn(f, half - 10) }}>
        <div style={{ fontSize: 24, color: "#aab", marginBottom: 18 }}>剪映专业版 · 草稿：标毅线_拉练（写完读回自检）</div>
        {TRACKS.map((t) => {
          const tot = t.segs.reduce((a, b) => a + b, 0);
          let x = 0;
          return (
            <div key={t.name} style={{ display: "flex", alignItems: "center", marginBottom: 10 }}>
              <div style={{ width: 90, fontSize: 22, color: "#ccd" }}>{t.name}</div>
              <div style={{ position: "relative", flex: 1, height: 44 }}>
                {t.segs.map((w, i) => {
                  const left = x / tot; x += w;
                  return left < fill ? <div key={i} style={{ position: "absolute", left: `${left * 100}%`, width: `calc(${(w / tot) * 100}% - 4px)`, top: 0, bottom: 0, background: t.color, borderRadius: 6, opacity: 0.9 }} /> : null;
                })}
              </div>
            </div>
          );
        })}
      </div>
    </Paper>
  );
};

/* 8 打磨：改一处 → 重新试排 → 剪映里看（放 4 秒快切开场原片） */
export const Polish: React.FC<{ s: Scene }> = ({ s }) => {
  const f = useCurrentFrame();
  const p = s.pauses[0];
  const edit = s.lead + 20;
  return (
    <Paper>
      <StageTag title="打磨" who="你 + Agent" />
      <Card style={{ position: "absolute", left: 96, top: 200, width: 820, padding: "28px 34px", opacity: fadeIn(f, s.lead) }}>
        <div style={{ fontSize: 24, color: C.sub, fontFamily: MONO, marginBottom: 14 }}>剪辑确认.md <span style={{ fontFamily: FONT }}>（改动是示意）</span></div>
        <div style={{ fontSize: 30, lineHeight: 1.6 }}><b style={{ fontFamily: MONO }}>L02</b> 旁白｜标毅线，杭州户外圈的“毕业线”…</div>
        <div style={{ fontSize: 30, lineHeight: 1.6, fontFamily: MONO }}>
          画面：<span style={{ textDecoration: f > edit ? "line-through" : "none", color: f > edit ? "#999" : C.ink }}>c017</span>
          {f > edit + 8 ? <span style={{ color: C.accent }}> c029@0:04</span> : null}；c055
        </div>
        <div style={{ fontSize: 30, lineHeight: 1.6, marginTop: 6 }}>时长：<span style={{ fontFamily: MONO }}>{f > edit + 22 ? <span style={{ color: C.accent }}>4.0 s</span> : "3.2 s"}</span></div>
        <div style={{ fontSize: 26, color: C.sub, marginTop: 18, opacity: fadeIn(f, edit + 34) }}>→ 告诉 Agent 同步 → 重新试排、重新生成</div>
      </Card>
      <div style={{ position: "absolute", left: 96, top: 600, width: 820, fontSize: 40, lineHeight: 1.6, fontWeight: 600, opacity: fadeIn(f, edit + 40) }}>
        大纲在 Markdown 里看，<br />观感在剪映里看
        <div style={{ fontSize: 30, color: C.accent, fontWeight: 400, marginTop: 10 }}>改了重排，来回几轮，直到满意</div>
      </div>
      <div style={{ position: "absolute", left: 980, top: 310, width: 844, background: "#1c1e24", borderRadius: 18, padding: 18, opacity: fadeIn(f, s.lead + 10) }}>
        <div style={{ fontSize: 22, color: "#aab", marginBottom: 12 }}>剪映 · 播放器 · 快切开场</div>
        <div style={{ width: "100%", aspectRatio: "16/9", background: "#000", borderRadius: 8, overflow: "hidden", position: "relative" }}>
          <Img src={ft("opening_poster.jpg")} style={{ position: "absolute", inset: 0, width: "100%", height: "100%", opacity: p && f >= p.from && f < p.from + p.dur ? 0 : 0.85 }} />
          {p ? (
            <Sequence from={p.from - 6} durationInFrames={p.dur + 12} layout="none">
              <Video src={ft("opening.mp4")} style={{ position: "absolute", inset: 0, width: "100%", height: "100%" }} volume={(fr) => interpolate(fr, [0, 6, p.dur + 4, p.dur + 12], [0, 1, 1, 0], clamp)} />
            </Sequence>
          ) : null}
        </div>
      </div>
    </Paper>
  );
};

/* 9 封面 · 标签 · 发布 */
const TAGS = ["#标毅线", "#杭州徒步", "#越野跑", "#户外拉练", "#西湖群山", "#徒步vlog", "#夜爬", "#杭州周末去哪儿", "#户外毕业线", "#vlog日常"];
export const Publish: React.FC<{ s: Scene }> = ({ s }) => {
  const f = useCurrentFrame();
  const sp = useSpring(s.lead);
  const swap = s.lead + Math.round((s.dur - s.lead) * 0.5);
  const a = interpolate(f, [swap - 8, swap + 8], [1, 0], clamp);
  return (
    <Paper>
      <StageTag title="封面 · 话题标签 · 发布" who="你 + Agent" />
      <AbsoluteFill style={{ opacity: a }}>
        <Card style={{ position: "absolute", left: 96, top: 190, width: 860, padding: 14, opacity: sp, transform: `scale(${0.94 + 0.06 * sp})` }}>
          <Img src={ft("cover.jpg")} style={{ width: "100%", borderRadius: 10, display: "block" }} />
        </Card>
        <div style={{ position: "absolute", left: 1020, top: 320, width: 800 }}>
          <div style={{ fontSize: 30, color: C.sub, marginBottom: 18 }}>小红书封面 · 4:3（人脸已打码）</div>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 14 }}>
            {TAGS.map((t, i) => <div key={t} style={{ fontSize: 30, padding: "8px 18px", borderRadius: 30, background: "rgba(191,69,32,0.10)", color: C.accent, opacity: fadeIn(f, s.lead + 14 + i * 4) }}>{t}</div>)}
          </div>
          <div style={{ fontSize: 22, color: C.sub, marginTop: 16 }}>话题标签：按本期主题生成，一行可直接复制</div>
        </div>
      </AbsoluteFill>
      <AbsoluteFill style={{ opacity: 1 - a }}>
        <div style={{ position: "absolute", left: 96, top: 300, display: "flex", gap: 60, alignItems: "flex-start" }}>
          <div style={{ width: 300, height: 540, borderRadius: 44, background: "#111", padding: 12 }}>
            <div style={{ width: "100%", height: "100%", borderRadius: 38, overflow: "hidden", background: "#fff", display: "flex", flexDirection: "column" }}>
              <div style={{ padding: "18px 20px", fontSize: 26, fontWeight: 600, color: "#ff2442" }}>小红书</div>
              <Img src={ft("cover.jpg")} style={{ width: "100%" }} />
              <div style={{ padding: 18, fontSize: 24, lineHeight: 1.5 }}>标毅线 · 拉练<br /><span style={{ color: "#3a6ea5", fontSize: 20 }}>{TAGS.slice(0, 4).join(" ")}</span></div>
            </div>
          </div>
          <div style={{ width: 1180, paddingTop: 20 }}>
            <div style={{ fontSize: 28, fontWeight: 600, color: "#00a1d6", marginBottom: 12 }}>bilibili</div>
            <div style={{ display: "grid", gridTemplateColumns: "2fr 1fr", gap: 14 }}>
              {[0, 1, 2].map((i) => <Img key={i} src={ft(`film_${i}.jpg`)} style={{ width: "100%", height: "100%", objectFit: "cover", borderRadius: 10, gridRow: i === 0 ? "span 2" : undefined }} />)}
            </div>
          </div>
        </div>
      </AbsoluteFill>
    </Paper>
  );
};

/* 11 片尾 */
export const End: React.FC<{ s: Scene }> = () => {
  const sp = useSpring(4);
  return (
    <Paper>
      <AbsoluteFill style={{ justifyContent: "center", alignItems: "center", gap: 30, opacity: sp }}>
        <div style={{ fontSize: 110, fontWeight: 700, fontFamily: FONT }}>jianying-autocut</div>
        <div style={{ fontSize: 40, color: C.sub }}>Claude Code · Codex · Antigravity 都能用</div>
        <div style={{ fontSize: 40, color: C.accent }}>剪辑和渲染，都在你自己的 Mac 上</div>
        <div style={{ marginTop: 30, fontSize: 40, fontFamily: MONO, background: "#1c1e24", color: "#e8e8e8", padding: "18px 40px", borderRadius: 14 }}>github.com/BeenLi/jianying-autocut</div>
      </AbsoluteFill>
    </Paper>
  );
};

export { Audio };
