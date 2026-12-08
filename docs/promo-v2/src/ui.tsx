import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";

export const C = { bg: "#f5f5f5", ink: "#2d3142", sub: "#4f5d75", accent: "#bf4520", blue: "#3a6ea5", green: "#2e7d5a", card: "#ffffff", line: "rgba(45,49,66,0.14)" };
export const FONT = "'PingFang SC', 'Noto Sans SC', sans-serif";
export const MONO = "'SF Mono', Menlo, monospace";

export const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;
export const fadeIn = (f: number, at: number, len = 10) => interpolate(f, [at, at + len], [0, 1], clamp);

export const useSpring = (delay = 0, damping = 18) => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  return spring({ frame: f - delay, fps, config: { damping } });
};

// 浅色底 + 点阵，和工作流图一个风格
export const Paper: React.FC<{ children?: React.ReactNode }> = ({ children }) => (
  <AbsoluteFill style={{ background: C.bg, fontFamily: FONT, color: C.ink }}>
    <AbsoluteFill style={{ backgroundImage: "radial-gradient(rgba(45,49,66,0.10) 1.2px, transparent 1.2px)", backgroundSize: "33px 33px" }} />
    {children}
  </AbsoluteFill>
);

export const Card: React.FC<{ style?: React.CSSProperties; children?: React.ReactNode }> = ({ style, children }) => (
  <div style={{ background: C.card, borderRadius: 18, border: `1.5px solid ${C.line}`, boxShadow: "0 18px 50px rgba(45,49,66,0.12)", ...style }}>{children}</div>
);

// 左上角：这是工作流里的哪一步
export const StageTag: React.FC<{ title: string; who: "你" | "Agent" | "本地脚本" | "你 + Agent" }> = ({ title, who }) => {
  const s = useSpring(4);
  const col = who === "你" ? C.blue : who === "本地脚本" ? C.sub : C.accent;
  return (
    <div style={{ position: "absolute", left: 96, top: 72, display: "flex", alignItems: "center", gap: 18, opacity: s, transform: `translateY(${(1 - s) * 20}px)` }}>
      <div style={{ fontSize: 26, color: "#fff", background: col, borderRadius: 10, padding: "6px 16px" }}>{who}</div>
      <div style={{ fontSize: 56, fontWeight: 600 }}>{title}</div>
    </div>
  );
};

// 底部字幕：先显示旁白稿原文（你录好后就是字幕）
export const Caption: React.FC<{ text: string; dur: number }> = ({ text, dur }) => {
  const f = useCurrentFrame();
  const o = Math.min(fadeIn(f, 0, 6), interpolate(f, [dur - 6, dur], [1, 0], clamp));
  return (
    <div style={{ position: "absolute", left: 0, right: 0, bottom: 64, display: "flex", justifyContent: "center", opacity: o }}>
      <div style={{ maxWidth: 1500, fontSize: 44, lineHeight: 1.4, color: "#fff", background: "rgba(20,22,30,0.78)", padding: "14px 34px", borderRadius: 14, textAlign: "center", fontFamily: FONT }}>{text}</div>
    </div>
  );
};

// 打字机：按帧显示前 n 个字
export const Typed: React.FC<{ text: string; start?: number; cps?: number; style?: React.CSSProperties }> = ({ text, start = 0, cps = 14, style }) => {
  const f = useCurrentFrame();
  const n = Math.max(0, Math.floor(((f - start) / 30) * cps));
  return <span style={style}>{text.slice(0, n)}{n < text.length && n > 0 ? <span style={{ opacity: 0.5 }}>▍</span> : null}</span>;
};

export const Waveform: React.FC<{ peaks: number[]; w: number; h: number; color: string; progress?: number; beats?: number[] }> = ({ peaks, w, h, color, progress = 1, beats }) => {
  const bw = w / peaks.length;
  return (
    <svg width={w} height={h}>
      {peaks.map((p, i) => {
        const bh = Math.max(2, p * h * 0.9);
        return <rect key={i} x={i * bw} y={(h - bh) / 2} width={Math.max(1, bw - 1.5)} height={bh} rx={1} fill={i / peaks.length <= progress ? color : "rgba(45,49,66,0.15)"} />;
      })}
      {beats?.map((b, i) => <line key={i} x1={b * w} x2={b * w} y1={0} y2={h} stroke={C.accent} strokeWidth={1.2} opacity={b <= progress ? 0.7 : 0} />)}
    </svg>
  );
};
