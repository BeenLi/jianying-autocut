import { Audio } from "@remotion/media";
import { AbsoluteFill, interpolate, Sequence, staticFile, useCurrentFrame } from "remotion";
import { WorkflowMap } from "./map/WorkflowMap";
import { Cold, Draft, End, Polish, Publish, Shoot, ShootPlan, Story, Tone, Understand, Voice } from "./scenes/Scenes";
import { SCENES, TOTAL, type Scene } from "./timeline";
import { C, Caption, clamp, FONT } from "./ui";

const BODY: Record<string, React.FC<{ s: Scene }>> = { Cold, ShootPlan, Shoot, Tone, Understand, Story, Voice, Draft, Polish, Publish, End };

// 每一段：开头先在整张工作流图上流到这一步，然后图缩到右上角当小地图，光点继续流
const Shell: React.FC<{ s: Scene }> = ({ s }) => {
  const f = useCurrentFrame();
  const Body = BODY[s.id];
  if (!s.step) return <Body s={s} />;
  const k = interpolate(f, [s.lead - 12, s.lead + 2], [0, 1], clamp);
  const scale = 1 - 0.78 * k;
  return (
    <AbsoluteFill>
      <AbsoluteFill style={{ opacity: interpolate(f, [s.lead - 10, s.lead + 2], [0, 1], clamp) }}>
        <Body s={s} />
      </AbsoluteFill>
      <AbsoluteFill style={{ transformOrigin: "100% 0%", transform: `translate(${-48 * k}px, ${48 * k}px) scale(${scale})`, borderRadius: 24 * k, overflow: "hidden", boxShadow: k > 0 ? `0 10px 40px rgba(45,49,66,${0.25 * k})` : undefined, border: k > 0.5 ? `3px solid rgba(45,49,66,0.15)` : undefined }}>
        <WorkflowMap step={s.step} delay={2} loop={20} />
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

// 10 总结和展望：整张图，Agent 和本地脚本两行换成「未来的 Agent · 自主编排」，「你」这一行保留
const Future: React.FC<{ s: Scene }> = ({ s }) => {
  const f = useCurrentFrame();
  const l = s.lines;
  const p = interpolate(f, [l[1].from - 10, l[1].from + 50], [0, 1], clamp);
  const human = interpolate(f, [l[2].from, l[2].from + 15], [0, 1], clamp);
  return (
    <AbsoluteFill style={{ background: C.bg }}>
      <WorkflowMap future={p} />
      <svg viewBox="0 0 1280 720" style={{ position: "absolute", inset: 0 }}>
        <rect x={40} y={40} width={1216} height={144} fill="none" stroke={C.blue} strokeWidth={4} rx={6} opacity={human * (0.6 + 0.4 * Math.sin(f / 7))} />
        <text x={1248} y={202} fontSize={16} fill={C.blue} textAnchor="end" opacity={human} fontFamily={FONT}>人：故事 · 拍摄 · 审美</text>
      </svg>
    </AbsoluteFill>
  );
};

export const Promo: React.FC = () => {
  const polish = SCENES.find((x) => x.id === "Polish")!;
  const cold = SCENES[0];
  const p = polish.pauses[0];
  const quiet = [[0, cold.pre + 10], [polish.from + p.from - 10, polish.from + p.from + p.dur + 10]];
  return (
    <AbsoluteFill style={{ background: C.bg }}>
      {SCENES.map((s) => (
        <Sequence key={s.id} name={s.title} from={s.from} durationInFrames={s.dur}>
          {s.id === "Future" ? <Future s={s} /> : <Shell s={s} />}
        </Sequence>
      ))}
      {/* 旁白位置：先用旁白稿原文做字幕，录音放进来后按录音重排 */}
      {SCENES.flatMap((s) => s.lines.map((l) => (
        <Sequence key={l.id} name={`${l.id} 旁白`} from={s.from + l.from} durationInFrames={l.dur}>
          <Caption text={l.text} dur={l.dur} />
        </Sequence>
      )))}
      {/* 本机合成的原创配乐；放快切开场原片时让开 */}
      <Sequence name="配乐" from={cold.pre - 10} durationInFrames={TOTAL - cold.pre + 10}>
        <Audio src={staticFile("music.wav")} volume={(fr) => {
          const g = cold.pre - 10 + fr;
          const duck = quiet.some(([a, b]) => g > a && g < b) ? 0.05 : 0.32;
          return duck * interpolate(fr, [0, 30], [0, 1], clamp);
        }} />
      </Sequence>
    </AbsoluteFill>
  );
};
