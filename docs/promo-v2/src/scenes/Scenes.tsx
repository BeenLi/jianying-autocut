import { Audio, Video } from "@remotion/media";
import { AbsoluteFill, Img, interpolate, Sequence, staticFile, useCurrentFrame } from "remotion";
import { DATA, type Scene } from "../timeline";
import { C, Card, clamp, fadeIn, FONT, MONO, Paper, StageTag, Typed, useSpring, Waveform } from "../ui";

const ft = (p: string) => staticFile(`footage/${p}`);

/* 0 开场：标题卡，亮出这次要讲什么 */
export const Cold: React.FC<{ s: Scene }> = () => {
  const f = useCurrentFrame();
  const o = fadeIn(f, 0, 18);
  return (
    <AbsoluteFill style={{ background: C.bg }}>
      <AbsoluteFill style={{ opacity: o }}>
        <Paper>
          <AbsoluteFill style={{ justifyContent: "center", alignItems: "center", gap: 26 }}>
            <div style={{ fontSize: 34, letterSpacing: 8, color: C.accent }}>VLOG-AUTOCUT 2.0</div>
            <div style={{ fontSize: 96, fontWeight: 700 }}>一次完整的出片</div>
            <div style={{ fontSize: 40, color: C.sub }}>拍摄前 → 拍摄 → 定调 → Agent 剪 → 打磨 → 发布</div>
          </AbsoluteFill>
        </Paper>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

/* 1 拍摄前（可选）：手机里的拍摄脚本.md（示例）；这次跳过了，随性地拍 */
export const ShootPlan: React.FC<{ s: Scene }> = ({ s }) => {
  const f = useCurrentFrame();
  const sp = useSpring(s.lead);
  const l2 = s.lines[1];
  const skip = interpolate(f, [l2.from + 10, l2.from + 24], [0, 1], clamp);
  return (
    <Paper>
      <StageTag title="拍摄前 · 想拍什么" who="你 + Agent" />
      <div style={{ position: "absolute", left: 150, top: 230, width: 760, fontSize: 40, lineHeight: 1.7, color: C.sub, opacity: sp }}>
        <div style={{ display: "flex", alignItems: "center", gap: 20, marginBottom: 20 }}>
          <span style={{ fontSize: 54, color: C.ink, fontWeight: 600 }}>拍摄脚本.md</span>
          <span style={{ fontSize: 30, padding: "2px 18px", borderRadius: 24, border: `2px dashed ${C.sub}` }}>可选</span>
        </div>
        <div>Agent 按你想讲的故事，写出每个镜头</div>
        <div>和「大概可以说什么」</div>
        <div style={{ marginTop: 14, fontSize: 26 }}>示例：虚构的两天徒步</div>
        <div style={{ marginTop: 40, color: C.accent, opacity: skip, transform: `translateY(${(1 - skip) * 20}px)` }}>
          <div style={{ fontWeight: 600 }}>这次没走这一步</div>
          <div>在山上随性地拍，看到有意思的就拍</div>
        </div>
      </div>
      <div style={{ position: "absolute", right: 560, top: 200, width: 460, height: 653, borderRadius: 56, background: "#111", padding: 16, transform: `translateY(${(1 - sp) * 80}px)`, opacity: sp * (1 - 0.55 * skip), boxShadow: "0 30px 80px rgba(0,0,0,0.25)" }}>
        <div style={{ width: "100%", height: "100%", borderRadius: 42, overflow: "hidden", background: "#fff" }}>
          <Img src={staticFile("examples/shoot.png")} style={{ width: "100%", display: "block" }} />
        </div>
      </div>
      <div style={{ position: "absolute", right: 610, top: 470, fontSize: 64, fontWeight: 700, color: C.accent, border: `6px solid ${C.accent}`, borderRadius: 16, padding: "6px 28px", background: "rgba(245,245,245,0.9)", opacity: skip, transform: `rotate(-12deg) scale(${1.4 - 0.4 * skip})` }}>这次跳过</div>
    </Paper>
  );
};

/* 2 拍摄：101 段素材一段段铺开（打码）；讲到大巴故障时，画中画放那一段 */
const WALL = Array.from({ length: 101 }, (_, i) => `c${String(i + 1).padStart(3, "0")}`);
export const Shoot: React.FC<{ s: Scene }> = ({ s }) => {
  const f = useCurrentFrame();
  const a = s.lead, b = s.lines[1].from + 10;
  const n = Math.round(interpolate(f, [a, b], [0, 101], clamp));
  const cnt = (to: number) => Math.round(interpolate(f, [a, b], [0, to], clamp));
  const pip = s.lines[1].from + Math.round(s.lines[1].dur * 0.4);
  const po = interpolate(f, [pip, pip + 10], [0, 1], clamp);
  return (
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
      <Sequence from={pip} layout="none">
        <div style={{ position: "absolute", left: 380, top: 300, width: 760, background: "#1c1e24", borderRadius: 18, padding: 14, opacity: po, transform: `scale(${0.85 + 0.15 * po})`, boxShadow: "0 30px 80px rgba(0,0,0,0.35)" }}>
          <div style={{ fontSize: 22, color: "#ccd", marginBottom: 10 }}><span style={{ fontFamily: MONO, color: "#f0a080" }}>c001</span> · 大巴半路出故障</div>
          <div style={{ width: "100%", aspectRatio: "16/9", borderRadius: 8, overflow: "hidden", position: "relative" }}>
            <Video src={ft("c001.mp4")} muted loop style={{ position: "absolute", inset: 0, width: "100%", height: "100%", objectFit: "cover" }} />
          </div>
        </div>
      </Sequence>
    </Paper>
  );
};

/* 3 定调：你当时对 Agent 说的话（摘自这一期），右边三个选择 */
const TONE: [string, string][] = [
  ["素材", "「2026_12_05 杭州标毅越野跑」，主题：拉练。没写脚本，先拍后剪，按 GPX 轨迹的顺序讲。"],
  ["故事核心", "领队的反差：开头说来遛弯，最后带大家走完，评价「走过最恶心的路」。"],
  ["意外", "大巴半路故障，晚到一小时；这一小时，后来在夜路里还。"],
  ["好玩的瞬间", "越野玩具车、下坡喝啤酒、平路一起跑起来、一起走夜路。"],
  ["美景", "茶园航拍、远眺西湖和城市、钱塘江夜景。"],
  ["收尾", "诙谐一点：博士还没毕业，标毅先毕业了。"],
];
const CHOICES: [string, string][] = [
  ["片头要不要定制？", "要：快切开场"],
  ["补后期旁白，还是沉浸式原声？", "原声为主，旁白只留开头结尾"],
  ["BGM 用什么？", "给曲库让它挑（200+ 首），或者直接点名"],
];
export const Tone: React.FC<{ s: Scene }> = ({ s }) => {
  const f = useCurrentFrame();
  const sp = useSpring(s.lead);
  const cps = 30;
  let at = s.lead + 4;
  const choiceAt = s.lines[1].from;
  return (
    <Paper>
      <StageTag title="定调" who="你" />
      <Card style={{ position: "absolute", left: 96, top: 190, width: 1120, padding: "28px 40px", opacity: sp }}>
        <div style={{ fontSize: 24, color: C.sub, marginBottom: 14 }}>你 → Agent（摘自这一期）</div>
        {TONE.map(([k, t]) => {
          const start = at;
          at += Math.ceil((t.length / cps) * 30) + 6;
          return (
            <div key={k} style={{ display: "flex", gap: 18, fontSize: 30, lineHeight: 1.5, marginBottom: 12, minHeight: 45, opacity: f >= start ? 1 : 0 }}>
              <b style={{ color: C.accent, width: 150, flexShrink: 0 }}>{k}</b>
              <span><Typed text={t} start={start} cps={cps} /></span>
            </div>
          );
        })}
      </Card>
      <div style={{ position: "absolute", right: 70, top: 320, width: 560, display: "flex", flexDirection: "column", gap: 22 }}>
        {CHOICES.map(([q, a], i) => {
          const o = fadeIn(f, choiceAt + i * 22);
          const pick = fadeIn(f, choiceAt + i * 22 + 14);
          return (
            <Card key={q} style={{ padding: "20px 26px", opacity: o }}>
              <div style={{ fontSize: 28, fontWeight: 600, marginBottom: 10 }}>{q}</div>
              <div style={{ display: "inline-block", fontSize: 24, padding: "6px 16px", borderRadius: 20, background: C.accent, color: "#fff", opacity: pick }}>{a}</div>
            </Card>
          );
        })}
      </div>
    </Paper>
  );
};

/* 4 看懂素材：挑不露脸的 12 段（不打码，才看得出 Agent 理解得准不准）；画面描述逐条滚动；转写带片段编号和秒数 */
export const Understand: React.FC<{ s: Scene }> = ({ s }) => {
  const f = useCurrentFrame();
  const sp = useSpring(s.lead);
  const lines = DATA.brief;
  const per = Math.max(14, Math.floor((s.dur - s.lead - 30) / lines.length));
  const pos = interpolate(f, [s.lead, s.lead + per * lines.length], [0, lines.length], clamp);
  const cur = Math.min(lines.length - 1, Math.floor(pos));
  const LH = 42, VIS = 5;
  const scroll = Math.max(0, pos - VIS + 0.6) * LH;
  return (
    <Paper>
      <StageTag title="Agent 看懂素材" who="Agent" />
      <div style={{ position: "absolute", left: 96, top: 190, width: 840, display: "grid", gridTemplateColumns: "repeat(4, 1fr)", gap: 8, opacity: sp, background: "#111", padding: 10, borderRadius: 10 }}>
        {lines.map((l, i) => (
          <div key={l.clip} style={{ position: "relative" }}>
            <Img src={ft(`brief/${l.clip}.jpg`)} style={{ width: "100%", aspectRatio: "16/9", objectFit: "cover", display: "block", opacity: i <= cur ? 1 : 0.55 }} />
            <div style={{ position: "absolute", left: 5, bottom: 3, fontSize: 16, color: "#fff", fontFamily: MONO, textShadow: "0 0 4px #000" }}>{l.clip}</div>
            {i === cur ? <div style={{ position: "absolute", inset: -3, border: `4px solid ${C.accent}` }} /> : null}
          </div>
        ))}
      </div>
      <div style={{ position: "absolute", left: 96, top: 585, width: 860, fontSize: 30, color: C.ink, lineHeight: 1.5, opacity: fadeIn(f, s.lead + 6) }}>
        <b style={{ color: C.accent }}>画面靠截图看懂</b>：每段素材抽几张截图，<br />Agent 看图写画面描述
        <div style={{ fontSize: 24, color: C.sub, marginTop: 14 }}>原片和音频不离开你的电脑，Agent 只看截图</div>
      </div>
      <div style={{ position: "absolute", left: 950, top: 430, fontSize: 40, color: C.accent, opacity: fadeIn(f, s.lead + 10) }}>→</div>
      <Card style={{ position: "absolute", left: 990, top: 310, width: 834, height: 300, padding: "20px 30px", opacity: sp }}>
        <div style={{ fontSize: 22, color: C.sub, marginBottom: 10 }}><span style={{ fontFamily: MONO }}>footage_brief.md</span> · 画面描述</div>
        <div style={{ height: LH * VIS, overflow: "hidden", WebkitMaskImage: "linear-gradient(to bottom, transparent 0, #000 22px)" }}>
          <div style={{ transform: `translateY(${-scroll}px)` }}>
            {lines.map((l, i) => (
              <div key={l.clip} style={{ height: LH, fontSize: 24, lineHeight: `${LH}px`, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis", opacity: f >= s.lead + i * per ? 1 : 0, background: i === cur ? "rgba(191,69,32,0.07)" : undefined }}>
                <b style={{ fontFamily: MONO, color: C.accent }}>{l.clip}</b> <Typed text={l.text} start={s.lead + i * per} cps={40} />
              </div>
            ))}
          </div>
        </div>
      </Card>
      <Card style={{ position: "absolute", left: 990, top: 630, width: 834, padding: "18px 30px", opacity: sp }}>
        <div style={{ display: "flex", justifyContent: "space-between", fontSize: 22, color: C.sub, marginBottom: 8 }}><span><b style={{ color: C.accent }}>说话声靠本地语音模型</b> 转成文字（Whisper，原样带错字）</span><span style={{ color: C.green }}>● 本机运行</span></div>
        {DATA.speech.map((t, i) => (
          <div key={t.clip} style={{ fontSize: 24, lineHeight: 1.5, opacity: fadeIn(f, s.lead + 20 + i * 16) }}>
            <b style={{ fontFamily: MONO, color: C.accent }}>{t.clip}</b> <span style={{ fontFamily: MONO, color: C.sub }}>@0:{String(Math.floor(t.at)).padStart(2, "0")}</span>　「{t.text}」
          </div>
        ))}
      </Card>
    </Paper>
  );
};

/* 5 写故事 · 选 BGM：九章按成片里的长短排开；四首 BGM 首尾接力铺满，和章节对齐 */
const BGM_COLORS = ["#3a6ea5", "#5b8cc4", "#7a6cc4", "#bf4520"];
export const Story: React.FC<{ s: Scene }> = ({ s }) => {
  const f = useCurrentFrame();
  const ch = DATA.chapters;
  const st = DATA.chapter_starts;
  const total = st[st.length - 1];
  const W = 1728;
  const x = (t: number) => (t / total) * W;
  const ph = interpolate(f, [s.lead + 20, s.dur - 8], [0, total], clamp);
  let acc = 0;
  const segs = DATA.bgm.map((b, i) => { const a = acc; acc += b.len; return { ...b, a, i }; });
  const last = segs[segs.length - 1];
  return (
    <Paper>
      <StageTag title="写故事 · 选 BGM" who="Agent" />
      <div style={{ position: "absolute", left: 96, top: 320, width: W, height: 120 }}>
        {ch.map((c, i) => {
          const sp = interpolate(f, [s.lead + i * 4, s.lead + i * 4 + 10], [0, 1], clamp);
          const on = ph >= st[i] && ph < st[i + 1];
          const fn = i === 0 ? "钩子" : i < 3 ? "铺垫" : i === 4 ? "转折" : i === 7 ? "高潮" : i === 8 ? "收尾" : "";
          return (
            <Card key={c} style={{ position: "absolute", left: x(st[i]) + 3, width: x(st[i + 1]) - x(st[i]) - 6, top: 0, height: 110, padding: "10px 8px", textAlign: "center", opacity: sp, transform: `translateY(${(1 - sp) * 30}px)`, borderTop: fn ? `5px solid ${C.accent}` : undefined, outline: on ? `3px solid ${C.accent}` : undefined }}>
              <div style={{ fontSize: 18, color: C.accent, height: 24 }}>{fn}</div>
              <div style={{ fontSize: 21, fontWeight: 600, lineHeight: 1.25 }}>{c}</div>
            </Card>
          );
        })}
      </div>
      <div style={{ position: "absolute", left: 96, top: 470, fontSize: 26, color: C.sub }}>BGM：从你的曲库（200+ 首）挑，首尾接力铺满全片 · 本机分析拍点（这里只画波形，不放歌）</div>
      <div style={{ position: "absolute", left: 96, top: 530, width: W, height: 200 }}>
        {segs.map((b) => {
          const w = x(b.len);
          const prog = interpolate(ph, [b.a, b.a + b.len], [0, 1], clamp);
          const beats = b === last && b.tempo ? Array.from({ length: 60 }, (_, k) => (13.8 + k * (60 / b.tempo!) * 4) / b.len).filter((v) => v < 1) : undefined;
          return (
            <div key={b.name} style={{ position: "absolute", left: x(b.a), width: w, top: 0, opacity: fadeIn(f, s.lead + 10 + b.i * 5) }}>
              <div style={{ fontSize: 19, lineHeight: 1.25, height: 50, marginBottom: 6, color: prog > 0 ? C.ink : C.sub }}><div>{b.name.split(" · ")[0]}{b.tempo ? <span style={{ color: C.accent, fontSize: 16 }}> {b.tempo} BPM</span> : null}</div><div style={{ whiteSpace: "nowrap" }}>{b.name.split(" · ").slice(1).join(" · ")}</div></div>
              <Waveform peaks={b.peaks} w={w - 4} h={90} color={BGM_COLORS[b.i]} progress={prog} beats={beats} />
            </div>
          );
        })}
        <div style={{ position: "absolute", left: x(ph), top: -230, width: 3, height: 360, background: C.accent, opacity: ph > 0 && ph < total ? 0.8 : 0 }} />
      </div>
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
      <Card style={{ position: "absolute", left: 96, top: 180, width: 1300, height: 360, padding: "20px 34px", opacity: fadeIn(f, s.lead), overflow: "hidden" }}>
        <div style={{ fontSize: 24, color: C.sub, fontFamily: MONO, marginBottom: 10 }}>剪辑确认.md · ## 2 出发（这一期的真实条目，按文件顺序）</div>
        {DATA.plan.map((it, i) => (
          <div key={it.id} style={{ display: "flex", gap: 14, fontSize: 24, lineHeight: 1.4, marginBottom: 6, opacity: fadeIn(f, s.lead + 6 + i * 6) }}>
            <span style={{ color: C.green }}>☑</span><b style={{ fontFamily: MONO }}>{it.id}</b><span style={{ color: C.accent }}>{it.type}</span>
            <span style={{ flex: 1, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{it.text}</span>
            <span style={{ fontFamily: MONO, color: C.sub }}>{it.clips.join(" ")}</span>
          </div>
        ))}
        <div style={{ fontSize: 20, color: C.sub, marginTop: 4 }}>L = 每一项的编号，给你改稿时指着说；初稿按顺序编，后来加的接着往后编（L51 起），所以不连续</div>
      </Card>
      <div style={{ position: "absolute", left: 96, top: 560, width: 1728, background: "#1c1e24", borderRadius: 18, padding: "26px 30px", opacity: fadeIn(f, half - 10) }}>
        <div style={{ fontSize: 24, color: "#aab", marginBottom: 18 }}>剪映专业版 · 草稿：标毅线_拉练（写完读回自检）</div>
        {TRACKS.map((t) => {
          const tot = t.segs.reduce((a, b) => a + b, 0);
          let x = 0;
          return (
            <div key={t.name} style={{ display: "flex", alignItems: "center", marginBottom: 8 }}>
              <div style={{ width: 90, fontSize: 22, color: "#ccd" }}>{t.name}</div>
              <div style={{ position: "relative", flex: 1, height: 36 }}>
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

/* 8 打磨：剪辑确认.md（带缩略图）和剪映草稿并排；改一处 → 重新生成 → 在剪映里看（放 4 秒快切开场原片） */
export const Polish: React.FC<{ s: Scene }> = ({ s }) => {
  const f = useCurrentFrame();
  const p = s.pauses[0];
  const edit = s.lead + 24;
  const done = f > edit + 8;
  const th = (src: string, label: string, struck = false) => (
    <div style={{ width: 196, position: "relative" }}>
      <Img src={ft(`brief/${src}.jpg`)} style={{ width: "100%", aspectRatio: "16/9", objectFit: "cover", borderRadius: 6, display: "block", opacity: struck ? 0.3 : 1 }} />
      <div style={{ fontSize: 18, fontFamily: MONO, color: struck ? "#999" : C.ink, textDecoration: struck ? "line-through" : "none", marginTop: 4 }}>{label}</div>
    </div>
  );
  return (
    <Paper>
      <StageTag title="打磨" who="你 + Agent" />
      <Card style={{ position: "absolute", left: 96, top: 200, width: 700, padding: "24px 30px", opacity: fadeIn(f, s.lead) }}>
        <div style={{ fontSize: 22, color: C.sub, fontFamily: MONO, marginBottom: 12 }}>剪辑确认.md <span style={{ fontFamily: FONT }}>（改动是示意）</span></div>
        <div style={{ fontSize: 26, lineHeight: 1.5 }}><b style={{ fontFamily: MONO }}>L02</b> 旁白｜标毅线，杭州户外圈的“毕业线”…</div>
        <div style={{ fontSize: 24, lineHeight: 1.5, color: C.sub, margin: "8px 0" }}>画面（缩略图）</div>
        <div style={{ display: "flex", gap: 12 }}>
          {th("md_c017", "c017")}
          {done ? th("c100", "c100@0:03") : th("md_c055", "c055", f > edit)}
          {th("md_c095", "c095@0:30")}
        </div>
        <div style={{ fontSize: 24, lineHeight: 1.5, marginTop: 12 }}>时长：<span style={{ fontFamily: MONO }}>{f > edit + 20 ? <span style={{ color: C.accent }}>4.0 s</span> : "3.2 s"}</span></div>
        <div style={{ fontSize: 22, color: C.sub, marginTop: 10, opacity: fadeIn(f, edit + 30) }}>→ 告诉 Agent 同步 → 重新试排、重新生成</div>
      </Card>
      <div style={{ position: "absolute", left: 840, top: 480, fontSize: 56, color: C.accent, opacity: fadeIn(f, edit + 30) }}>⇄</div>
      <div style={{ position: "absolute", left: 960, top: 300, width: 840, background: "#1c1e24", borderRadius: 18, padding: 18, opacity: fadeIn(f, s.lead + 10) }}>
        <div style={{ display: "flex", justifyContent: "space-between", fontSize: 22, color: "#aab", marginBottom: 12 }}><span>剪映专业版 · 草稿预览</span><span style={{ color: "#f0a080" }}>所见即所得</span></div>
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
        <div style={{ fontSize: 110, fontWeight: 700, fontFamily: FONT }}>vlog-autocut</div>
        <div style={{ fontSize: 40, color: C.sub }}>Claude Code · Codex · Antigravity 都能用</div>
        <div style={{ fontSize: 40, color: C.accent }}>剪辑和渲染，都在你自己的电脑上</div>
        <div style={{ marginTop: 30, fontSize: 40, fontFamily: MONO, background: "#1c1e24", color: "#e8e8e8", padding: "18px 40px", borderRadius: 14 }}>github.com/siliconhiker/vlog-autocut</div>
      </AbsoluteFill>
    </Paper>
  );
};

export { Audio };
