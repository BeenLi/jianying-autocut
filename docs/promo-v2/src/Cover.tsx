import { AbsoluteFill, Img, staticFile } from "remotion";
import { C, FONT, MONO } from "./ui";

/* 小红书封面（4:3，1440×1080）：上面是 101 段打码素材墙，下面是大标题。
   宣传片是横屏，横屏视频笔记配 3:4 封面会被裁掉上下，所以出 4:3。 */
const WALL = Array.from({ length: 101 }, (_, i) => `c${String(i + 1).padStart(3, "0")}`);
const STEPS = ["拍摄", "定调", "Agent 剪", "打磨", "发布"];

export const Cover: React.FC = () => (
  <AbsoluteFill style={{ background: "#1d2130", fontFamily: FONT }}>
    <div style={{ position: "absolute", left: -20, top: -30, width: 1480, display: "grid", gridTemplateColumns: "repeat(11, 1fr)", gap: 6, transform: "rotate(-3deg)" }}>
      {[...WALL, ...WALL.slice(0, 20)].map((id, i) => (
        <Img key={i} src={staticFile(`footage/wall/${id}.jpg`)} style={{ width: "100%", aspectRatio: "16/9", objectFit: "cover", borderRadius: 4 }} />
      ))}
    </div>
    <AbsoluteFill style={{ background: "linear-gradient(180deg, rgba(29,33,48,0.15) 0%, rgba(29,33,48,0.55) 38%, rgba(29,33,48,0.96) 56%, #1d2130 70%)" }} />
    <div style={{ position: "absolute", left: 72, top: 56, padding: "10px 22px", borderRadius: 40, background: "rgba(0,0,0,0.55)", color: "#fff", fontSize: 34, fontWeight: 600 }}>
      101 段素材 → 一条 8 分钟 vlog
    </div>
    <div style={{ position: "absolute", left: 72, right: 72, top: 520 }}>
      <div style={{ fontSize: 132, fontWeight: 800, color: "#fff", lineHeight: 1.1, letterSpacing: 2 }}>
        剪 vlog 的活<br />
        <span style={{ color: "#ff8a5c" }}>90%</span> 交给 Agent
      </div>
      <div style={{ display: "flex", alignItems: "center", gap: 14, marginTop: 36, fontSize: 34, color: "#d6dbe8" }}>
        {STEPS.map((t, i) => (
          <span key={t} style={{ display: "flex", alignItems: "center", gap: 14 }}>
            <span style={{ padding: "6px 18px", borderRadius: 10, background: t.startsWith("Agent") ? C.accent : "rgba(255,255,255,0.12)", color: "#fff", fontWeight: t.startsWith("Agent") ? 700 : 500 }}>{t}</span>
            {i < STEPS.length - 1 && <span style={{ color: "#8a93ab" }}>→</span>}
          </span>
        ))}
      </div>
      <div style={{ marginTop: 34, fontSize: 30, color: "#aab3c8", fontFamily: MONO }}>vlog-autocut · 开源 · 剪辑和渲染都在本机</div>
    </div>
  </AbsoluteFill>
);
