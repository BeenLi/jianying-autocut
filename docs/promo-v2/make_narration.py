"""生成宣传片旁白稿：python3 make_narration.py → 旁白稿.md（时长按每秒 4.05 个汉字估算，来自标毅线那一期的实测语速）"""
import re
S=[("0 开场","标题卡出来后开始念",[
"上条八分多钟的越野跑 vlog，90% 的剪辑工作是 Agent 完成的。简单聊聊我是怎么做的，供大家参考。"]),
("1 拍摄前 · 想拍什么（可选）",None,[
"拍之前，可以先跟 Agent 聊聊想讲的故事，让它写一份拍摄脚本。",
"这一步可选。这次我就没看脚本，在山上随性地拍：反正有 Agent 帮我剪，拍的时候没负担，拍多了也不怕后期累。"]),
("2 拍摄 · 重点",None,[
"然后是最重要的一步：拍。",
"拍得越多，能讲的故事就越多。比如大巴半路出故障，我们慌忙下了车；等缓过神来，确认安全了，我好奇地凑过去拍了一段。"]),
("3 第 0 步 · 定调",None,[
"回来以后，我先删掉重复和拍坏的素材；再告诉 Agent 故事核心、好玩的瞬间、意外和美景。",
"片头要不要定制，补旁白还是做原声；BGM 给它一个曲库让它挑，或者直接点名哪几首。"]),
("4 Agent 看懂素材",None,[
"接下来交给 Agent：给每段素材写画面描述；人说的话在本机转写，记下哪段第几秒。"]),
("5 写故事 · 选 BGM",None,[
"然后它写故事：钩子、铺垫、转折、高潮、收尾，一共九章。",
"这次 BGM 从我的曲库里挑，白天、夜路、结尾各一首。"]),
("6 录旁白",None,[
"Agent 写好旁白稿，沟通对齐后我照着念，就像现在这样。"]),
("7 试排 · 生成剪映草稿",None,[
"试排出一份剪辑大纲，再生成剪映草稿：画面、字幕、旁白、BGM 都排好了。"]),
("8 打磨",None,[
"第一版很少是最终版。剪辑确认.md 能对着改，但我更爱在剪映里看，所见即所得，比如这段开场。",
"__PAUSE__放快切开场原片约 4 秒，带它自己的原创音乐",
"哪里不对就说，它重新排、重新生成，来回几轮，直到满意。"]),
("9 封面 · 话题标签 · 发布",None,[
"最后，它截帧拼一张小红书封面，再给十个话题标签；我导出发布。"]),
("10 总结和展望","回到整张工作流图",[
"回头看这张图：中间两行，今天靠 Agent 加本地脚本，再加一套 SOP。",
"以后，更聪明的 Agent 会自己编排这些活，用不着这些 SOP 和 harness。",
"但最上面这一行，故事、拍摄和审美，是创作者给作品注入的灵魂；至少现在，我还想自己留着。"]),
("11 片尾",None,[
"vlog-autocut，Claude Code、Codex、Antigravity 都能用；剪辑和渲染，都在你自己的电脑上。"]),
]
def est(t):
    words=re.findall(r"[A-Za-z][A-Za-z\-\.]*",t); rest=re.sub(r"[A-Za-z][A-Za-z\-\.]*","",t)
    han=len(re.findall(r"[一-鿿]",rest)); punct=len(re.findall(r"[，。：；、]",rest))
    return han/4.05+len(words)*0.45+punct*0.25
out=["# vlog-autocut 宣传片 2.0 — 旁白稿","","__SUM__","","> 照着念的稿子。一段录一个文件，文件名用段号开头（如 `03 定调.m4a`）；念错了停一下重说整句，剪的时候取最后一遍。语速按平时说话就行，画面跟着你的录音走，时长由录音决定。英文照常读：Agent、BGM、Whisper、Markdown、vlog-autocut（读作 vlog auto cut）。",""]
n=0; tot=0
for title,note,lines in S:
    out.append(f"## {title}"); out.append("")
    if note: out.append(f"*（{note}）*"); out.append("")
    for l in lines:
        if l.startswith("__PAUSE__"):
            out.append(f"*（这里停一下：{l[9:]}）*"); out.append(""); tot+=4; continue
        n+=1; s=est(l); tot+=s+0.4
        out.append(f"**L{n:02d}** {l}  "); out.append(f"<small>约 {round(s)} 秒</small>"); out.append("")
    tot+=0.9
tot+=3  # 标题卡 + 片尾
out[2]=f"- 共 {n} 句，旁白约 {round(sum(est(l) for _,_,ls in S for l in ls if not l.startswith('__'))) } 秒；加上停顿和画面，成片约 {int(tot//60)} 分 {int(tot%60):02d} 秒"
open(__import__("os").path.join(__import__("os").path.dirname(__file__),"旁白稿.md"),"w").write("\n".join(out)+"\n")
print("\n".join(out[:4]))
