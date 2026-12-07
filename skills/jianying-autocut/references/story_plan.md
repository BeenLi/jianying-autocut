# 写故事（第 4 步）

故事写成一项一项的编排（原声段、纯画面段、旁白句），格式见 `narration.md`，流程见 SKILL.md「第 4 步」。这一篇只讲故事怎么想。

## 写故事的思路

借 video-script 的导演方法，按 vlog 收窄。原文见 `vendor/video-script-refs/creative-editing-playbook.md`，只借其中的方法；文中的 `recap_story_plan.json`、`clip_plan.json` 等文件格式本技能不用。

1. 先定本期主题 `theme`：一个词或短语（"拉练""因祸得福"），每期 vlog 只有一个；用户没给就先问。
   再定一句 `director_intent`：看完这条片子，观众得到什么。
2. 找最强的画面或瞬间做 `hook`，哪怕它在时间上发生在中间。
3. 其余按时间或路线走，中间至少有一个 `turn`（天气变了、迷路、累了），结尾落在 `payoff`。
4. 与主题无关的素材不写进任何一项，它们就不会被用到（开工前用户已经自己筛过一遍素材）。每章都问一句：这一章和主题有什么关系；答不上来就删或并。
5. 每章定一个 `rhythm`（`slow / normal / fast / montage`）：这一拍该冲过去，还是该多停一会让它落地。它决定自动挑镜头的纯画面段里镜头的快慢。

## 旧格式 `story_plan.json`（不再用来起新片）

`story.py`、`plan.py`、`match.py` 和 `beatsync.py` 的事后卡点还在，旧的 `story_plan.json` 仍然能跑完；新片子一律写编排（`narration.md`）。
旧格式里的 `intercut`（平行蒙太奇）已经去掉，写了会报错；`story.py --exclude` 也去掉了，无关素材由用户开工前自己挪走。
