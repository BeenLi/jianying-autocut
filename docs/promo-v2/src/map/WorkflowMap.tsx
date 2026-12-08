import { getLength, getPointAtLength } from "@remotion/paths";
import { AbsoluteFill, Img, interpolate, staticFile, useCurrentFrame } from "remotion";
import { EDGES, MACHINE_LANES, NODES, STEPS, type EdgeId, type NodeId } from "./graph";

const ACCENT = "#bf4520";
const GROUP = 18; // 一组箭头流完用多少帧

// 一条箭头上流动的光点：走过的部分描成强调色，前面一颗亮点带三颗拖尾
const Flow: React.FC<{ id: EdgeId; t: number }> = ({ id, t }) => {
  const d = EDGES[id];
  const len = getLength(d);
  if (t <= 0) return null;
  const head = Math.min(1, t);
  const dots = [0, 0.06, 0.12, 0.18].map((lag, i) => {
    const u = head - lag;
    if (u <= 0 || t >= 1.6) return null;
    const p = getPointAtLength(d, len * u);
    if (!p) return null;
    return <circle key={i} cx={p.x} cy={p.y} r={i === 0 ? 5 : 4 - i} fill={ACCENT} opacity={(1 - i * 0.25) * interpolate(t, [1.2, 1.6], [1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" })} />;
  });
  return (
    <g>
      <path d={d} fill="none" stroke={ACCENT} strokeWidth={2.4} strokeDasharray={len} strokeDashoffset={len * (1 - head)} strokeLinecap="round" />
      {dots}
    </g>
  );
};

export const WorkflowMap: React.FC<{
  step?: keyof typeof STEPS;
  /** 从第几帧开始流（相对本组件的 Sequence） */
  delay?: number;
  /** 流完一遍后隔多少帧再流一遍（小地图上一直有动静）；0 = 只流一遍 */
  loop?: number;
  /** 展望：0 → 1，Agent 和本地脚本两行换成一个「未来的 Agent」大框 */
  future?: number;
  dimOthers?: boolean;
}> = ({ step, delay = 0, loop = 0, future = 0, dimOthers = true }) => {
  const frame = useCurrentFrame();
  const s = step ? STEPS[step] : undefined;
  const total = s ? s.flow.length * GROUP + 24 : 0;
  let f = frame - delay;
  if (loop > 0 && f > total) f = (f - total) % (total + loop);
  const glow = 0.6 + 0.4 * Math.sin(frame / 6);
  const active: NodeId[] = s?.nodes ?? [];

  return (
    <AbsoluteFill>
      <Img src={staticFile("workflow.svg")} style={{ width: "100%", height: "100%" }} />
      <svg viewBox="0 0 1280 720" style={{ position: "absolute", inset: 0, width: "100%", height: "100%" }}>
        <defs>
          <mask id="holes">
            <rect width="1280" height="720" fill="white" />
            {active.map((n) => {
              const r = NODES[n];
              return <rect key={n} x={r.x - 4} y={r.y - 4} width={r.w + 8} height={r.h + 8} rx={8} fill="black" />;
            })}
          </mask>
          <filter id="glow" x="-20%" y="-20%" width="140%" height="140%">
            <feGaussianBlur stdDeviation="4" />
          </filter>
        </defs>
        {s && dimOthers ? <rect y={40} width="1280" height="576" fill="#f5f5f5" opacity={0.55} mask="url(#holes)" /> : null}
        {s?.flow.map((group, gi) =>
          group.map((e) => <Flow key={`${gi}-${e}`} id={e} t={(f - gi * GROUP) / GROUP} />),
        )}
        {active.map((n) => {
          const r = NODES[n];
          return (
            <g key={n} opacity={interpolate(f, [s!.flow.length * GROUP - 6, s!.flow.length * GROUP + 6], [0.25, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" })}>
              <rect x={r.x - 3} y={r.y - 3} width={r.w + 6} height={r.h + 6} rx={8} fill="none" stroke={ACCENT} strokeWidth={6} opacity={0.35 * glow} filter="url(#glow)" />
              <rect x={r.x - 3} y={r.y - 3} width={r.w + 6} height={r.h + 6} rx={8} fill="none" stroke={ACCENT} strokeWidth={2.5} />
            </g>
          );
        })}
        {future > 0 ? <Future p={future} frame={frame} /> : null}
      </svg>
    </AbsoluteFill>
  );
};

// 展望：Agent 和本地脚本两行（含左边的行名）被一块整体盖住，换成一个大框；「你」这一行不动
const Future: React.FC<{ p: number; frame: number }> = ({ p, frame }) => {
  const r = MACHINE_LANES;
  const cover = interpolate(p, [0, 0.45], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const box = interpolate(p, [0.35, 0.8], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const shimmer = (frame % 90) / 90;
  return (
    <g>
      <rect x={40} y={r.y + 1} width={1216} height={r.h - 1} fill="#f5f5f5" opacity={cover} />
      <g opacity={box} transform={`translate(0 ${(1 - box) * 16})`}>
        <defs>
          <linearGradient id="future" x1="0" x2="1">
            <stop offset="0" stopColor="#3a6ea5" />
            <stop offset={Math.max(0, shimmer - 0.15)} stopColor="#3a6ea5" />
            <stop offset={shimmer} stopColor="#7fb0e6" />
            <stop offset={Math.min(1, shimmer + 0.15)} stopColor="#3a6ea5" />
            <stop offset="1" stopColor="#3a6ea5" />
          </linearGradient>
        </defs>
        <text x={88} y={r.y + r.h / 2} fill="#4f5d75" fontSize={15} textAnchor="middle" fontFamily="PingFang SC, sans-serif">Agent</text>
        <rect x={152} y={r.y + 36} width={1096} height={r.h - 72} rx={14} fill="rgba(58,110,165,0.06)" stroke="url(#future)" strokeWidth={2.5} />
        <text x={700} y={r.y + r.h / 2 - 8} fill="#2d3142" fontSize={34} fontWeight={600} textAnchor="middle" fontFamily="PingFang SC, sans-serif">未来的 Agent · 自主编排</text>
        <text x={700} y={r.y + r.h / 2 + 32} fill="#4f5d75" fontSize={17} textAnchor="middle" fontFamily="PingFang SC, sans-serif">看懂素材 · 写故事 · 选 BGM · 开场 · 试排 · 生成草稿 · 封面和标签</text>
      </g>
    </g>
  );
};
