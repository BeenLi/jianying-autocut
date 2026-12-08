// 工作流图（docs/workflow.html，viewBox 1280×720）里各个框和箭头的坐标，照抄自那个 SVG。
export type Rect = { x: number; y: number; w: number; h: number };
const big = (x: number): Rect => ({ x, y: 56, w: 136, h: 112 });
const small = (x: number, y: number): Rect => ({ x, y, w: 136, h: 56 });

export const NODES = {
  think: big(152), shoot: big(312), tone: big(472), voice: big(632), polish: big(952), publish: big(1112),
  script: small(152, 228), understand: small(472, 228), story: small(632, 228), opening: small(792, 228),
  probe: small(472, 372), trial: small(792, 372), draft: small(952, 372),
  whisper: small(472, 516), beats: small(792, 516),
} satisfies Record<string, Rect>;
export type NodeId = keyof typeof NODES;

export const EDGES = {
  "think>shoot": "M 288,112 H 310",
  "think>script": "M 220,168 V 226",
  "script>shoot": "M 288,256 H 322 Q 330,256 330,248 V 170",
  "shoot>tone": "M 448,98 H 470",
  "tone>story": "M 608,98 H 612 Q 620,98 620,106 V 232 Q 620,240 628,240 H 630",
  "shoot>probe": "M 416,168 V 392 Q 416,400 424,400 H 470",
  "probe>whisper": "M 540,428 V 514",
  "probe>understand": "M 540,372 V 286",
  "understand>story": "M 608,266 H 630",
  "whisper>story": "M 608,544 H 644 Q 652,544 652,536 V 286",
  "beats>story": "M 792,544 H 708 Q 700,544 700,536 V 286",
  "beats>trial": "M 860,516 V 430",
  "story>trial": "M 724,284 V 392 Q 724,400 732,400 H 792",
  "story>opening": "M 768,256 H 790",
  "opening>trial": "M 860,284 V 370",
  "story>voice": "M 684,228 V 170",
  "voice>story": "M 716,168 V 226",
  "trial>draft": "M 928,400 H 950",
  "draft>polish": "M 1020,372 V 170",
  "polish>publish": "M 1088,112 H 1110",
  "polish>trial": "M 964,168 V 320 Q 964,328 956,328 H 908 Q 900,328 900,336 V 370",
} as const;
export type EdgeId = keyof typeof EDGES;

// 每一步在图上亮哪些框、光点依次流过哪些箭头（同一组里的箭头同时流）
export type MapStep = { nodes: NodeId[]; flow: EdgeId[][] };
export const STEPS: Record<string, MapStep> = {
  ShootPlan: { nodes: ["think", "script"], flow: [["think>script"]] },
  Shoot: { nodes: ["shoot"], flow: [["think>shoot", "script>shoot"]] },
  Tone: { nodes: ["tone"], flow: [["shoot>tone"]] },
  Understand: { nodes: ["probe", "understand", "whisper"], flow: [["shoot>probe"], ["probe>understand", "probe>whisper"]] },
  Story: { nodes: ["story", "beats"], flow: [["tone>story", "understand>story", "whisper>story", "beats>story"]] },
  Voice: { nodes: ["voice"], flow: [["story>voice"], ["voice>story"]] },
  Draft: { nodes: ["trial", "draft", "opening"], flow: [["story>opening", "story>trial", "beats>trial"], ["opening>trial"], ["trial>draft"]] },
  Polish: { nodes: ["polish"], flow: [["draft>polish"], ["polish>trial"], ["trial>draft"], ["draft>polish"]] },
  Publish: { nodes: ["publish"], flow: [["polish>publish"]] },
};

// 「Agent」和「本地脚本」两行（展望那一段要整块换掉的区域）
export const MACHINE_LANES: Rect = { x: 136, y: 184, w: 1120, h: 432 };
