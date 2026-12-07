// 合并流程的页面：纯画面段（点名 / 自动挑）、声音和开场的显示、只用原声的片子没有录音稿
const fs = require("fs");
const html = fs.readFileSync(process.argv[2], "utf8");
const src = html.split("<script>")[1].split("</script>")[0];
const listeners = {};
const app = { innerHTML: "", addEventListener: (t, f) => (listeners[t] = f) };
const els = {};
const writes = [];
const db = {
  doc: (path) => ({ update: async (d) => writes.push([path, d]), set: async (d) => writes.push([path, d]), delete: async () => {} }),
  collection: (c) => ({ onSnapshot: (cb) => (snapCbs[c] = cb), add: async () => {} }),
};
const snapCbs = {};
global.document = { getElementById: (id) => (id === "app" ? app : (els[id] = els[id] || { id, value: "" })), activeElement: null };
global.window = { claude: { use: async (n) => (n === "db" ? db : null) } };
global.setTimeout = () => 0; global.clearTimeout = () => {};
eval(src);
const tick = () => new Promise((r) => setImmediate(r));
const click = (dataset) => listeners.click({ target: { closest: () => ({ dataset }) } });
const fire = (c, data) => snapCbs[c] && snapCbs[c]({ docs: Object.entries(data).map(([id, d]) => ({ id, exists: true, data: () => d })), metadata: { fromCache: false } });
const dotOf = (id) => ((app.innerHTML.match(new RegExp(`data-id="${id}"[^>]*><span class="dot (\\w+)"`)) || [])[1]);
const last = () => writes[writes.length - 1];
const results = {};
(async () => {
  await tick(); await tick();
  fire("plan", { meta: { title: "t", kind: "narration", stage: "editing", voice: "live", opening: { style: "fastcut" },
    dropped: [{ clip_id: "c009", reason: "画面得分低" }] } });
  fire("chapters", { ch1: { order: 1, title: "上山", function: "setup" } });
  fire("shots", {});
  fire("clips", { c001: { desc: "石阶", duration: 30 }, c002: { desc: "茶园", duration: 40 }, c009: { desc: "糊掉的树", duration: 20 } });
  for (const c of ["matches", "extras", "requests"]) fire(c, {});
  fire("lines", {
    P01: { chapter: "ch1", order: 1, kind: "visual", text: "一路往上的空镜", shots: [] },
    V01: { chapter: "ch1", order: 2, kind: "live", text: "领队说话", shots: [] },
    P02: { chapter: "ch1", order: 3, kind: "visual", text: "茶园的远景", shots: [] },
    P03: { chapter: "ch1", order: 4, kind: "visual", text: "还没配的一段", shots: [] },
  });
  fire("nmatch", {
    P01: { pool: ["c001", "c002"], pins: [{ clip_id: "c002", at: 12 }], picked: [{ clip_id: "c001", at: 3, dur: 4.5 }, { clip_id: "c002", at: 10, dur: 6 }],
      actual_dur: 10.5, confirmed: false, by: "claude" },
    V01: { clip_id: "c001", start: 4, end: 8, confirmed: true, by: "claude" },
    P02: { dur: 8, visuals: [{ clip_id: "c002", at: 20 }], confirmed: true, by: "claude" },
  });

  // 1. 顶部显示声音和开场；只用原声的片子没有「录音稿」，也不显示录音进度
  let h = app.innerHTML;
  results.voiceShown = h.includes("声音：只用原声") && h.includes("开场：快切开场");
  results.noScriptTab = !h.includes('data-v="script"') && !h.includes("已录");

  // 2. 清单：纯画面段带〔画面〕，状态按确认与否；没配的是红点
  results.listLabels = h.includes("〔画面〕一路往上的空镜") && h.includes("〔原声〕领队说话");
  results.dots = dotOf("P01") === "warn" && dotOf("P02") === "ok" && dotOf("P03") === "bad";

  // 3. 自动挑的段：显示必选瞬间、挑中的镜头和试排时长
  click({ act: "sel", id: "P01" });
  h = app.innerHTML;
  results.autoPanel = h.includes("自动挑镜头（从 2 段素材里）") && h.includes("自动挑中的镜头（2 个）") && h.includes("试排 10.5s")
    && h.includes("由留下的镜头决定") && h.includes("c001 @ 0:03 · 4.5s");
  // 加一个必选瞬间：写进 pins，并清掉确认
  els["p-clip-P01"] = { id: "p-clip-P01", value: "c001" }; els["p-at-P01"] = { id: "p-at-P01", value: "0:15" };
  click({ act: "pin-add", id: "P01" }); await tick();
  results.pinAdded = last()[0] === "nmatch/P01" && JSON.stringify(last()[1].pins) === JSON.stringify([{ clip_id: "c002", at: 12 }, { clip_id: "c001", at: 15 }])
    && last()[1].confirmed === false && last()[1].by === "user";
  click({ act: "pin-del", id: "P01", i: "0" }); await tick();
  results.pinRemoved = JSON.stringify(last()[1].pins) === "[]" && last()[1].confirmed === false;
  // 时长：自动的段可以留空（由镜头决定）；写了就是数字
  els["n-dur-P01"] = { id: "n-dur-P01", value: "20" };
  click({ act: "dur-n", id: "P01" }); await tick();
  results.durSet = last()[1].dur === 20 && last()[1].confirmed === false;
  els["n-dur-P01"].value = "";
  click({ act: "dur-n", id: "P01" }); await tick();
  results.durCleared = last()[1].dur === null;

  // 4. 点名的段：显示画面和时长；时长不能留空、不能小于 2 秒
  click({ act: "sel", id: "P02" });
  h = app.innerHTML;
  results.namedPanel = h.includes("点名的画面") && h.includes("要 8s") && h.includes("c002 @ 0:20") && !h.includes("<h3>必选瞬间</h3>");
  const before = writes.length;
  els["n-dur-P02"] = { id: "n-dur-P02", value: "" };
  click({ act: "dur-n", id: "P02" }); await tick();
  els["n-dur-P02"].value = "1";
  click({ act: "dur-n", id: "P02" }); await tick();
  results.badDurRejected = writes.length === before;
  // 换第 1 个画面（同一素材只改秒数）、再加一个、去掉一个
  els["v-i-P02"] = { id: "v-i-P02", value: "0" }; els["v-clip-P02"] = { id: "v-clip-P02", value: "c002" }; els["v-at-P02"] = { id: "v-at-P02", value: "25" };
  click({ act: "vset-n", id: "P02" }); await tick();
  results.picSwapped = last()[0] === "nmatch/P02" && JSON.stringify(last()[1].visuals) === JSON.stringify([{ clip_id: "c002", at: 25 }]) && last()[1].confirmed === true;
  els["v-i-P02"].value = "new"; els["v-clip-P02"].value = "c001"; els["v-at-P02"].value = "";
  click({ act: "vset-n", id: "P02" }); await tick();
  results.picAdded = JSON.stringify(last()[1].visuals) === JSON.stringify([{ clip_id: "c002", at: 25 }, { clip_id: "c001" }]);
  click({ act: "vdel-n", id: "P02", i: "0" }); await tick();
  results.picRemoved = JSON.stringify(last()[1].visuals) === JSON.stringify([{ clip_id: "c001" }]);
  click({ act: "confirm-n", id: "P01" }); await tick();
  results.confirm = last()[0] === "nmatch/P01" && last()[1].confirmed === true;

  // 5. 没用上的素材列在底部
  results.dropped = app.innerHTML.includes("没用上的素材（1 段）") && app.innerHTML.includes("画面得分低") && app.innerHTML.includes("糊掉的树");

  // 6. 自己录旁白的片子：纯画面段不算待录，录音稿里是一句提示
  fire("plan", { meta: { title: "t", kind: "narration", stage: "editing", voice: "record" } });
  fire("lines", {
    L01: { chapter: "ch1", order: 1, kind: "narr", text: "凌晨四点出发", shots: [] },
    P01: { chapter: "ch1", order: 2, kind: "visual", text: "一路往上的空镜", shots: [] },
  });
  fire("nmatch", { L01: { file: "n1", start: 1, end: 4, visuals: [{ clip_id: "c001" }], confirmed: true } });
  click({ act: "view", v: "script" });
  h = app.innerHTML;
  results.recordCount = h.includes('已录 <b class="mono">1/1</b>');
  results.scriptCue = h.includes("（这里停一下，只放画面：一路往上的空镜）") && !h.includes("todo-tag");
  results.ttsLabel = (() => { fire("plan", { meta: { title: "t", kind: "narration", voice: "tts" } }); return app.innerHTML.includes("AI 配音（即将支持）"); })();

  console.log(JSON.stringify(results));
  process.exit(Object.values(results).every(Boolean) ? 0 : 1);
})();
