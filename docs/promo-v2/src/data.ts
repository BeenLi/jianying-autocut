// 本期真实数据（标毅线 2026-12-05），由 prepare.py 从 _autocut/ 读出后写入；这里先手填核对过的值
export const EPISODE = {
  title: "标毅线 · 拉练",
  rawClips: 101,
  rawSources: { 运动相机: 68, 手机: 30, 同行人: 3 },
  rawMinutes: 23,
  rawGB: 12,
  finalDuration: "8 分 26 秒",
  shots: 87,
  chapters: ["开场", "出发", "老和山 → 北高峰", "美人峰 → 龙门山", "天竺山 · 最高点", "十里琅珰", "五云山 → 九溪", "天黑以后", "毕业"],
  narrationTakes: 6,
  openingSeconds: 22.1,
};

export const FPS = 30;

// 分镜：秒数和文档里的方案一致（共 92 秒）
export const SCENES = [
  { id: "Cold", stage: "冷开场", sec: 6, lines: [`这条 ${EPISODE.finalDuration}的越野跑 vlog，是怎么剪出来的？`] },
  { id: "ShootPlan", stage: "拍摄前 · 想拍什么", sec: 7, lines: ["出发前，让 Agent 写一份拍摄脚本", "勾不勾都行：剪的时候 Agent 只看素材"] },
  { id: "Shoot", stage: "拍摄 · 重点", sec: 12, lines: ["拍摄是最重要的一步", "拍得越多，能讲的故事越多"] },
  { id: "Tone", stage: "第 0 步 · 定调", sec: 12, lines: ["好玩的瞬间 · 剪辑思路 · 故事核心", "补不补旁白 · 开场 · BGM"] },
  { id: "Understand", stage: "Agent 看懂素材", sec: 10, lines: ["Agent 看联系表写画面描述", "语音在本机转写", "原片和音频不离开你的 Mac，Agent 只看联系表缩略图"] },
  { id: "Story", stage: "写故事 · 选 BGM", sec: 10, lines: ["钩子、铺垫、转折、高潮、收尾", "从本地曲库挑歌，在本机分析拍点和段落"] },
  { id: "Voice", stage: "录旁白", sec: 6, lines: ["拍完再写旁白稿，照着录"] },
  { id: "Draft", stage: "试排 · 生成剪映草稿", sec: 8, lines: ["先试排，出一份剪辑大纲", "再生成剪映草稿"] },
  { id: "Polish", stage: "打磨", sec: 11, lines: ["大纲在 Markdown 里看，观感在剪映里看", "提意见，再改，直到满意"] },
  { id: "Cover", stage: "封面 · 话题标签", sec: 4, lines: ["从成片用的素材里截帧做封面", "按本期主题给 10 个标签"] },
  { id: "Publish", stage: "发布", sec: 6, lines: ["发到小红书、B 站", "支持 Claude Code、Codex、Antigravity", "剪辑和渲染都在你的 Mac 上"] },
] as const;

export const TOTAL_SEC = SCENES.reduce((s, x) => s + x.sec, 0);
