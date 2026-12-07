import { AbsoluteFill, interpolate, useCurrentFrame } from "remotion";

// 占位场景：方案确认前先用它把时间线搭起来，之后逐个换成真正的场景组件
export const Placeholder: React.FC<{ stage: string; lines: readonly string[] }> = ({ stage, lines }) => {
  const f = useCurrentFrame();
  return (
    <AbsoluteFill style={{ background: "#0f1115", color: "#f2f2f2", padding: 160, justifyContent: "center", fontFamily: "PingFang SC, sans-serif" }}>
      <div style={{ fontSize: 40, color: "#e0623a", letterSpacing: 4 }}>{stage}</div>
      {lines.map((l, i) => (
        <div key={l} style={{ fontSize: i === 0 ? 84 : 48, marginTop: 28, opacity: interpolate(f, [8 + i * 10, 20 + i * 10], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" }) }}>{l}</div>
      ))}
    </AbsoluteFill>
  );
};
