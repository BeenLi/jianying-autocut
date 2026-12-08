import data from "./generated/data.json";
import voice from "./generated/voice.json";

// 有录音就按录音的真实长度排；没有就按语速估算
export const VOICE = voice as Record<string, number>;
import type { STEPS } from "./map/graph";

export const FPS = 30;
export const s2f = (s: number) => Math.round(s * FPS);

// 各段：在工作流图上对应哪一步，开头先在整张图上流多久（秒）
const SCENE_META: { id: string; step?: keyof typeof STEPS; lead: number; pre?: number }[] = [
  { id: "Cold", lead: 0, pre: 0.8 }, // 标题卡先亮 0.8 秒，再念第一句
  { id: "ShootPlan", step: "ShootPlan", lead: 1.2 },
  { id: "Shoot", step: "Shoot", lead: 1.2 },
  { id: "Tone", step: "Tone", lead: 1.2 },
  { id: "Understand", step: "Understand", lead: 1.2 },
  { id: "Story", step: "Story", lead: 1.2 },
  { id: "Voice", step: "Voice", lead: 1.2 },
  { id: "Draft", step: "Draft", lead: 1.4 },
  { id: "Polish", step: "Polish", lead: 1.6 },
  { id: "Publish", step: "Publish", lead: 1.2 },
  { id: "Future", lead: 0.6 },
  { id: "End", lead: 0.4 },
];

export type Line = { id: string; text: string; from: number; dur: number };
export type Scene = {
  id: string; title: string; step?: keyof typeof STEPS;
  from: number; dur: number; lead: number; pre: number;
  lines: Line[]; pauses: { from: number; dur: number }[];
};

const GAP = 0.3;
const TAIL = 0.2;
let t = 0;
export const SCENES: Scene[] = data.sections.map((sec, i) => {
  const meta = SCENE_META[i];
  const lead = s2f(meta.lead), pre = s2f(meta.pre ?? 0);
  let at = pre + Math.min(lead, s2f(0.6)); // 旁白在图上开始流的同时就开口，不额外占时长
  const lines: Line[] = [];
  const pauses: { from: number; dur: number }[] = [];
  for (const it of sec.items as { id?: string; text?: string; sec?: number; pause?: number }[]) {
    if (it.pause) {
      pauses.push({ from: at, dur: s2f(it.pause) });
      at += s2f(it.pause) + s2f(GAP);
    } else {
      const dur = VOICE[it.id!] ? s2f(VOICE[it.id!]) : s2f(it.sec! + 0.1);
      lines.push({ id: it.id!, text: it.text!, from: at, dur });
      at += dur + s2f(GAP);
    }
  }
  const dur = Math.max(at + s2f(TAIL), lead + pre + s2f(1.5));
  const scene = { id: meta.id, title: sec.title.replace(/^\d+ /, ""), step: meta.step, from: t, dur, lead, pre, lines, pauses };
  t += dur;
  return scene;
});
export const TOTAL = t;
export const DATA = data;
