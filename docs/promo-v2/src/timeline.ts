import data from "./generated/data.json";
import type { STEPS } from "./map/graph";

export const FPS = 30;
export const s2f = (s: number) => Math.round(s * FPS);

// 各段：在工作流图上对应哪一步，开头先在整张图上流多久（秒）
const SCENE_META: { id: string; step?: keyof typeof STEPS; lead: number; pre?: number }[] = [
  { id: "Cold", lead: 0, pre: 6.4 }, // 先放 6.4 秒快切开场，再念第一句
  { id: "ShootPlan", step: "ShootPlan", lead: 1.6 },
  { id: "Shoot", step: "Shoot", lead: 1.6, pre: 3 }, // 现场镜头先走 3 秒
  { id: "Tone", step: "Tone", lead: 1.6 },
  { id: "Understand", step: "Understand", lead: 1.8 },
  { id: "Story", step: "Story", lead: 1.6 },
  { id: "Voice", step: "Voice", lead: 1.6 },
  { id: "Draft", step: "Draft", lead: 2.0 },
  { id: "Polish", step: "Polish", lead: 2.4 },
  { id: "Publish", step: "Publish", lead: 1.6 },
  { id: "Future", lead: 1.0 },
  { id: "End", lead: 0.4 },
];

export type Line = { id: string; text: string; from: number; dur: number };
export type Scene = {
  id: string; title: string; step?: keyof typeof STEPS;
  from: number; dur: number; lead: number; pre: number;
  lines: Line[]; pauses: { from: number; dur: number }[];
};

const GAP = 0.6;
const TAIL = 0.5;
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
      const dur = s2f(it.sec! + 0.2);
      lines.push({ id: it.id!, text: it.text!, from: at, dur });
      at += dur + s2f(GAP);
    }
  }
  const dur = Math.max(at + s2f(TAIL), lead + pre + s2f(2));
  const scene = { id: meta.id, title: sec.title.replace(/^\d+ /, ""), step: meta.step, from: t, dur, lead, pre, lines, pauses };
  t += dur;
  return scene;
});
export const TOTAL = t;
export const DATA = data;
