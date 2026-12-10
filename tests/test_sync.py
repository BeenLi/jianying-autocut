"""本地文件同步：JSON ↔ 拍摄脚本.md / 剪辑确认.md。往返不变；用户的勾选和改动能读回；看不懂的行不悄悄丢。"""
import copy
import json

import pytest

import sync
from sync import Unparsed, edit_to_md, md_to_edit, md_to_shoot, shoot_to_md


# ====================== 拍摄脚本 ======================

def _shoot():
    return {"meta": {"title": "标毅线 · 拉练", "theme": "拉练", "intent": "走完毕业线", "place": "杭州", "days": 1,
                     "voice": "record", "opening": {"style": "fastcut"}},
            "chapters": [{"id": "ch1", "title": "开场", "function": "hook", "rhythm": "fast"},
                         {"id": "ch2", "title": "上山", "function": "setup", "rhythm": ""}],
            "shots": [
                {"id": "S01", "chapter": "ch1", "kind": "visual", "desc": "山脊上一排人往前走", "size": "远景", "duration": 6,
                 "narr_hint": "这条线为什么叫毕业线", "tips": "逆光", "done": False, "note": ""},
                {"id": "S02", "chapter": "ch1", "kind": "talk", "desc": "领队说今天的计划", "duration": 10,
                 "talk": "几点出发、多少公里", "done": True, "note": "第二遍好"},
                {"id": "S03", "chapter": "ch2", "kind": "visual", "desc": "石阶", "size": "中景", "duration": 4, "done": False,
                 "note": ""}]}


def test_shoot_md_layout_has_hints_but_no_script():
    md = shoot_to_md(_shoot())
    assert "# 标毅线 · 拉练" in md and "- 本期主题：拉练" in md
    assert "声音" not in md and "- 开场：" not in md                 # 声音、开场拍完再定，拍摄脚本里不列
    assert "## 1 开场（钩子，快） {#ch1}" in md and "## 2 上山（铺垫） {#ch2}" in md
    assert "- [ ] **S01** 远景 · 6s｜山脊上一排人往前走" in md
    assert "  - 旁白提示：这条线为什么叫毕业线" in md and "  - 贴士：逆光" in md and "  - 备注：" in md
    assert "- [x] **S02** 口播 · 10s｜领队说今天的计划" in md and "  - 口播要点：几点出发、多少公里" in md
    assert "旁白稿" not in md and "L01" not in md            # 拍摄前没有旁白稿


def test_shoot_md_has_no_place_or_days():
    """地点、天数已经包含在主题、背景和故事里；声音、开场拍完再定。拍摄脚本顶上都不列，旧文件里留着的这几行读回时忽略，不报错。"""
    plan = _shoot()
    md = shoot_to_md(plan)
    assert "地点" not in md and "天数" not in md
    old = md.replace("- 意图：走完毕业线\n", "- 意图：走完毕业线\n- 地点：杭州\n- 天数：2\n- 声音：只用原声\n- 开场：不要开场\n")
    new, changes = md_to_shoot(old, plan)
    assert changes == [] and new["meta"]["days"] == 1


def test_shoot_roundtrip_is_identity():
    plan = _shoot()
    md = shoot_to_md(plan)
    new, changes = md_to_shoot(md, plan)
    assert changes == [] and new == plan and shoot_to_md(new) == md


def test_shoot_reads_back_ticks_notes_and_edits():
    plan = _shoot()
    md = shoot_to_md(plan)
    md = md.replace("- [ ] **S01** 远景 · 6s｜山脊上一排人往前走", "- [x] **S01** 全景 · 8s｜山脊上的队伍")
    md = md.replace("  - 旁白提示：这条线为什么叫毕业线", "  - 旁白提示：为什么叫毕业线")
    md = md.replace("  - 备注：第二遍好", "  - 备注：第三遍最好")
    new, changes = md_to_shoot(md, plan)
    s1, s2 = new["shots"][0], new["shots"][1]
    assert (s1["done"], s1["size"], s1["duration"], s1["desc"], s1["narr_hint"]) == (True, "全景", 8, "山脊上的队伍", "为什么叫毕业线")
    assert s1["edited_by_user"] == ["desc", "duration", "narr_hint", "size"]
    assert s2["note"] == "第三遍最好" and s2["done"] is True
    text = "\n".join(changes)
    assert "S01：已拍" in text and "S02：备注「第三遍最好」" in text
    assert plan["shots"][0]["done"] is False                 # 入参不被改


def test_shoot_add_delete_move_and_rename():
    plan = _shoot()
    md = shoot_to_md(plan)
    md = md.replace("## 2 上山（铺垫） {#ch2}", "## 2 进山（铺垫） {#ch2}")
    md = md.replace("- [ ] **S03** 中景 · 4s｜石阶\n  - 备注：\n", "- [ ] 特写 · 3s｜登山杖戳进泥里\n  - 贴士：低机位\n")
    md = md.replace("- [x] **S02**", "## 夜路\n\n- [x] **S02**")      # 新章节，S02 挪进去
    new, changes = md_to_shoot(md, plan)
    assert [c["id"] for c in new["chapters"]] == ["ch1", "ch3", "ch2"] and new["chapters"][1]["title"] == "夜路"
    assert new["chapters"][2]["title"] == "进山"
    by = {s["id"]: s for s in new["shots"]}
    assert set(by) == {"S01", "S02", "S04"} and by["S02"]["chapter"] == "ch3"
    assert (by["S04"]["desc"], by["S04"]["size"], by["S04"]["duration"], by["S04"]["tips"], by["S04"]["done"]) == \
        ("登山杖戳进泥里", "特写", 3, "低机位", False)
    text = "\n".join(changes)
    assert "删掉镜头 S03" in text and "新加镜头 S04" in text and "新加章节 ch3「夜路」" in text and "章节 ch2 改名" in text


def test_shoot_removed_subline_clears_field():
    plan = _shoot()
    md = shoot_to_md(plan).replace("  - 贴士：逆光\n", "")
    new, changes = md_to_shoot(md, plan)
    assert new["shots"][0]["tips"] == "" and any("去掉了贴士" in c for c in changes)


def test_shoot_unparsed_lines_are_reported_not_dropped():
    plan = _shoot()
    md = shoot_to_md(plan) + "\n这是我随手写的一行\n- [ ] **S99** 远景｜不存在的编号\n"
    with pytest.raises(Unparsed) as e:
        md_to_shoot(md, plan)
    whys = [w for _, _, w in e.value.problems]
    assert len(whys) == 2 and "没有 S99" in whys[1]
    md = shoot_to_md(plan).replace("远景 · 6s", "大远景 · 6s")
    with pytest.raises(Unparsed, match="1 行"):
        md_to_shoot(md, plan)


# ====================== 剪辑确认 ======================

def _edit():
    return {"voice": "record", "opening": {"style": "fastcut"},
            "bgm": [{"path": "/m/The Process.mp3", "beatsync": True}, {"path": "/m/夜.mp3", "from": "ch2"}],
            "files": {"n1": "/v/1.m4a"},
            "intro": {"type": "渐显", "reason": "片头", "confirmed": False},
            "chapters": [{"id": "ch1", "title": "出发"}, {"id": "ch2", "title": "夜路"}],
            "items": [
                {"id": "L01", "type": "line", "chapter": "ch1", "file": "n1", "start": 0.4, "end": 5.2,
                 "text": "凌晨四点，我们从山脚出发。", "confirmed": True,
                 "visuals": [{"clip_id": "c003", "at": 12.0, "mute": True, "filter": {"type": "复古", "intensity": 80, "confirmed": False}},
                             {"clip_id": "c004"}],
                 "transition": {"type": "叠化", "dur": 0.6, "reason": "章节交界", "confirmed": False}},
                {"id": "L02", "type": "line", "chapter": "ch1", "text": "还没录的一句", "visuals": [], "confirmed": False},
                {"id": "V01", "type": "live", "chapter": "ch1", "clip_id": "c007", "start": 30.6, "end": 36.8,
                 "reason": "到顶时大家的欢呼", "bgm": "drop", "confirmed": False},
                {"id": "V02", "type": "live", "chapter": "ch1", "clip_id": "c010", "start": 4, "end": 9, "ambient": True,
                 "confirmed": True},
                {"id": "P01", "type": "visual", "chapter": "ch2", "text": "地图和空镜", "dur": 12, "confirmed": True,
                 "visuals": [{"clip_id": "c001", "at": 8}, {"clip_id": "c002"}]},
                {"id": "P02", "type": "visual", "chapter": "ch2", "text": "夜里的头灯", "pool": ["c010", "c011", "c012"],
                 "pins": [{"clip_id": "c012", "at": 31}], "rhythm": "fast", "confirmed": False}]}


NOTES = {"c003": [{"start": 0, "end": 30, "description": "石阶上山，雾很大"}], "c010": [{"start": 0, "end": 20, "description": "林间的脚步声"}]}
TRIAL = {"total_s": 490.7, "shots": 92, "items": {"P02": {"dur_s": 37.46, "picked": [{"clip_id": "c010", "at": 4.4, "dur": 15.5}]}},
         "dropped": [{"item": "P02", "clip_id": "c011", "reason": "画面得分低"}]}


def test_edit_md_layout():
    md = edit_to_md(_edit(), NOTES, TRIAL, "标毅线")
    for want in ["# 标毅线 — 剪辑确认", "- 声音：自己录旁白 · 开场：快切开场", "- BGM：The Process（卡点）、夜（从 ch2 起）",
                 "- 试排：成片 8:10.7，92 个镜头", "- 待确认 3 项 · 待录 1 句",
                 "## 片头片尾", "- [ ] 片头：渐显｜片头",
                 "## 1 出发 {#ch1}",
                 "- [x] **L01** 旁白｜凌晨四点，我们从山脚出发。", "  - 录音：n1 0.4–5.2",
                 "  - 画面：c003@0:12（消音）〔石阶上山，雾很大〕；c004",
                 "  - [ ] 转场：叠化 0.6s｜章节交界", "  - [ ] 滤镜 1：复古 强度 80",
                 "- [ ] **L02** 旁白｜还没录的一句", "  - 录音：待录",
                 "- [ ] **V01** 原声｜c007 0:30.6–0:36.8｜到顶时大家的欢呼", "  - BGM：淡出",
                 "- [x] **V02** 原声（环境声）｜c010 0:04–0:09〔林间的脚步声〕",
                 "- [x] **P01** 画面（点名）｜地图和空镜", "  - 时长：12s", "  - 画面：c001@0:08；c002",
                 "- [ ] **P02** 画面（自动挑）｜夜里的头灯", "  - 时长：由镜头决定（试排 37.5s）", "  - 素材：c010〔林间的脚步声〕；c011；c012",
                 "  - 必选：c012@0:31", "  - 节奏：快", "  - 挑中：c010@0:04.4〔林间的脚步声〕 +15.5s",
                 "## 没用上的素材", "- c011（P02）画面得分低"]:
        assert want in md, want


def test_edit_roundtrip_is_identity():
    plan = _edit()
    md = edit_to_md(plan, NOTES, TRIAL, "标毅线")
    new, changes = md_to_edit(md, plan)
    assert changes == [] and new == plan
    assert edit_to_md(new, NOTES, TRIAL, "标毅线") == md


def test_old_plan_without_confirmed_fields_roundtrips_unchanged():
    plan = _edit()
    for it in plan["items"]:
        it.pop("confirmed")
    plan["intro"].pop("confirmed")
    plan["items"][0]["transition"].pop("confirmed")
    plan["items"][0]["visuals"][0]["filter"].pop("confirmed")
    plan["items"][1].update(file="n1", start=6, end=8)
    md = edit_to_md(plan)
    assert "- [ ]" not in md                                # 旧文件没有确认状态：都当作已确认
    new, changes = md_to_edit(md, plan)
    assert changes == [] and new == plan


def test_edit_reads_back_confirmations():
    plan = _edit()
    md = edit_to_md(plan)
    md = md.replace("- [ ] **V01**", "- [x] **V01**").replace("  - [ ] 转场：叠化 0.6s", "  - [x] 转场：叠化 0.6s")
    md = md.replace("- [ ] 片头：渐显", "- [x] 片头：渐显").replace("- [x] **V02**", "- [ ] **V02**")
    new, changes = md_to_edit(md, plan)
    by = {it["id"]: it for it in new["items"]}
    assert by["V01"]["confirmed"] is True and by["V02"]["confirmed"] is False
    assert by["L01"]["transition"]["confirmed"] is True and by["L01"]["visuals"][0]["filter"]["confirmed"] is False
    assert new["intro"]["confirmed"] is True
    text = "\n".join(changes)
    assert "V01：确认" in text and "V02：取消确认" in text and "L01：确认转场 叠化" in text and "确认片头 渐显" in text


def test_edit_text_skip_ambient_and_reason():
    plan = _edit()
    md = edit_to_md(plan)
    md = md.replace("旁白｜凌晨四点，我们从山脚出发。", "旁白｜凌晨四点，出发。")
    md = md.replace("**L02** 旁白｜", "**L02** 旁白（跳过）｜")
    md = md.replace("**V01** 原声｜c007 0:30.6–0:36.8｜到顶时大家的欢呼", "**V01** 原声（环境声）｜c007 0:30.6–0:36.8")
    new, changes = md_to_edit(md, plan)
    by = {it["id"]: it for it in new["items"]}
    assert by["L01"]["text"] == "凌晨四点，出发。" and by["L01"]["confirmed"] is True      # 改字不用重新试排
    assert by["L02"]["skip"] is True and by["V01"]["ambient"] is True and "reason" not in by["V01"]
    assert any("L02：跳过" in c for c in changes) and any("V01：标成环境声" in c for c in changes)


def test_edit_changes_that_need_retrial_unconfirm_the_item():
    plan = _edit()
    md = edit_to_md(plan)
    md = md.replace("  - 时长：12s", "  - 时长：20s").replace("  - 画面：c001@0:08；c002", "  - 画面：c001@0:09；c005（消音）")
    md = md.replace("**V02** 原声（环境声）｜c010 0:04–0:09", "**V02** 原声（环境声）｜c010 0:04–0:11")
    new, changes = md_to_edit(md, plan)
    by = {it["id"]: it for it in new["items"]}
    assert by["P01"]["dur"] == 20 and by["P01"]["visuals"] == [{"clip_id": "c001", "at": 9}, {"clip_id": "c005", "mute": True}]
    assert by["P01"]["confirmed"] is False and by["V02"]["end"] == 11 and by["V02"]["confirmed"] is False
    assert sum("变回待确认" in c for c in changes) == 2


def test_edit_auto_segment_fields():
    plan = _edit()
    md = edit_to_md(plan)
    md = md.replace("  - 时长：由镜头决定", "  - 时长：45").replace("  - 素材：c010；c011；c012", "  - 素材：c010，c012 c013")
    md = md.replace("  - 必选：c012@0:31", "  - 必选：c012@0:31；c013@1:05").replace("  - 节奏：快\n", "")
    new, _ = md_to_edit(md, plan)
    p = next(it for it in new["items"] if it["id"] == "P02")
    assert p["dur"] == 45 and p["pool"] == ["c010", "c012", "c013"] and "rhythm" not in p
    assert p["pins"] == [{"clip_id": "c012", "at": 31}, {"clip_id": "c013", "at": 65}]
    md2 = edit_to_md(plan).replace("  - 必选：c012@0:31\n", "")
    p2 = next(it for it in md_to_edit(md2, plan)[0]["items"] if it["id"] == "P02")
    assert "pins" not in p2


def test_edit_removed_effect_becomes_null_and_changed_clip_drops_filter():
    plan = _edit()
    md = edit_to_md(plan).replace("  - [ ] 转场：叠化 0.6s｜章节交界\n", "")
    new, changes = md_to_edit(md, plan)
    assert new["items"][0]["transition"] is None and any("去掉了转场 叠化" in c for c in changes)
    assert edit_to_md(new) == edit_to_md(md_to_edit(edit_to_md(new), new)[0])       # null 的效果不显示，再同步也不回来
    md = edit_to_md(plan).replace("  - 画面：c003@0:12（消音）；c004", "  - 画面：c009；c004").replace("  - [ ] 滤镜 1：复古 强度 80\n", "")
    new, _ = md_to_edit(md, plan)
    assert new["items"][0]["visuals"] == [{"clip_id": "c009"}, {"clip_id": "c004"}]


def test_edit_new_effect_and_filter_edit():
    plan = _edit()
    md = edit_to_md(plan).replace("  - BGM：淡出", "  - BGM：淡出\n  - [x] 特效：丁达尔光线｜高潮")
    md = md.replace("  - [ ] 滤镜 1：复古 强度 80", "  - [x] 滤镜 1：胶片 强度 60")
    new, changes = md_to_edit(md, plan)
    by = {it["id"]: it for it in new["items"]}
    assert by["V01"]["effect"] == {"type": "丁达尔光线", "reason": "高潮", "confirmed": True}
    assert by["L01"]["visuals"][0]["filter"] == {"type": "胶片", "intensity": 60, "confirmed": True}
    assert any("V01：特效加了 丁达尔光线" in c for c in changes)


def test_edit_delete_and_add_items():
    plan = _edit()
    md = edit_to_md(plan)
    a, b = md.index("- [x] **L01**"), md.index("- [ ] **L02**")
    md = md[:a] + md[b:]                                    # 删掉 L01（连它的子行）
    a, b = md.index("- [x] **P01**"), md.index("- [ ] **P02**")
    md = md[:a] + "- [ ] 旁白｜新加的一句\n- [ ] 原声｜c020 3–8｜小狗\n- [ ] 画面（点名）｜茶园\n  - 时长：6s\n  - 画面：c055\n" + md[b:]
    new, changes = md_to_edit(md, plan)
    ids = [it["id"] for it in new["items"]]
    assert ids == ["L01", "L02", "V01", "V02", "L03", "V03", "P03", "P02"]
    by = {it["id"]: it for it in new["items"]}
    assert by["L01"]["skip"] is True and by["L01"]["file"] == "n1"           # 旁白句删掉 = 标成跳过，录音还在
    assert by["L03"] == {"type": "line", "id": "L03", "chapter": "ch2", "confirmed": False, "text": "新加的一句", "visuals": []}
    assert (by["V03"]["clip_id"], by["V03"]["start"], by["V03"]["end"], by["V03"]["reason"]) == ("c020", 3, 8, "小狗")
    assert by["P03"]["dur"] == 6 and by["P03"]["visuals"] == [{"clip_id": "c055"}] and by["P03"]["text"] == "茶园"
    text = "\n".join(changes)
    assert "L01：删掉了，标成跳过" in text and "删掉 P01" in text and "新加 L03" in text and "新加 P03" in text


def test_edit_order_and_chapter_follow_the_markdown():
    plan = _edit()
    md = edit_to_md(plan)
    a, b = md.index("- [x] **V02**"), md.index("## 2 夜路")
    block = md[a:b]
    md = md[:a] + md[b:] + block
    new, changes = md_to_edit(md, plan)
    assert [it["id"] for it in new["items"]][-1] == "V02" and new["items"][-1]["chapter"] == "ch2"
    assert any("V02：挪到 ch2" in c for c in changes)


def test_edit_unparsed_lines():
    plan = _edit()
    md = edit_to_md(plan)
    cases = [("- [ ] **V01** 原声｜c007 0:30.6–0:36.8", "- [ ] **V01** 原声｜c007 0:36.8–0:30.6", "结束要晚于开始"),
             ("  - 时长：12s", "  - 时长：很长", "时长写秒数"),
             ("  - 画面：c001@0:08；c002", "  - 画面：第一个镜头", "素材「第一个镜头」找不到"),
             ("- [x] **P01** 画面（点名）", "- [x] **P01** 原声", "类型不能在这里改"),
             ("  - 必选：c012@0:31", "  - 必选：c012", "必选要写到秒"),
             ("## 2 夜路 {#ch2}", "## 2 夜路 {#ch9}", "这一章没有对上"),
             ("  - 节奏：快", "  - 节奏：飞快", "节奏只能写")]
    for old, new_, why in cases:
        assert old in md, old
        with pytest.raises(Unparsed) as e:
            md_to_edit(md.replace(old, new_), plan)
        assert any(why in w for _, _, w in e.value.problems), why
    with pytest.raises(Unparsed):
        md_to_edit(md + "\n随手写的一行\n", plan)


def test_readonly_lines_are_ignored_on_import():
    plan = _edit()
    md = edit_to_md(plan, NOTES, TRIAL).replace("  - 挑中：c010@0:04.4〔林间的脚步声〕 +15.5s", "  - 挑中：我改了也没用")
    md = md.replace("- 待确认 3 项 · 待录 1 句", "- 待确认 0 项")
    new, changes = md_to_edit(md, plan)
    assert new == plan and changes == []


# ====================== 命令行 ======================

def _work(tmp_path, shoot=True, edit=True):
    W = tmp_path / "_autocut"
    W.mkdir()
    if shoot:
        (W / "shoot_plan.json").write_text(json.dumps(_shoot(), ensure_ascii=False))
    if edit:
        (W / "narration_plan.json").write_text(json.dumps(_edit(), ensure_ascii=False))
    return W


def test_main_generates_both_files_next_to_footage(tmp_path, capsys):
    W = _work(tmp_path)
    assert sync.main(["--work", str(W)]) == 0
    assert (tmp_path / "拍摄脚本.md").exists() and (tmp_path / "剪辑确认.md").exists()
    assert "# 标毅线 · 拉练 — 剪辑确认" in (tmp_path / "剪辑确认.md").read_text(encoding="utf-8")
    state = json.loads((W / "sync_state.json").read_text())
    assert set(state) == {"md_dir", "shoot", "edit"}
    before = (W / "shoot_plan.json").read_text()
    assert sync.main(["--work", str(W)]) == 0                 # 没改过：JSON 不动
    assert (W / "shoot_plan.json").read_text() == before


def test_main_pulls_user_edits_then_regenerates(tmp_path, capsys):
    W = _work(tmp_path)
    sync.main(["--work", str(W)])
    p = tmp_path / "拍摄脚本.md"
    p.write_text(p.read_text(encoding="utf-8").replace("- [ ] **S03**", "- [x]   **S03**").replace("  - 备注：\n", "  - 备注：  雾太大  \n", 1),
                 encoding="utf-8")
    capsys.readouterr()
    assert sync.main(["--work", str(W), "--check"]) == 0
    out = capsys.readouterr().out
    assert "S03：已拍" in out and "S01：备注「雾太大」" in out
    assert json.loads((W / "shoot_plan.json").read_text())["shots"][2]["done"] is False     # --check 不写
    assert sync.main(["--work", str(W)]) == 0
    plan = json.loads((W / "shoot_plan.json").read_text())
    assert plan["shots"][2]["done"] is True and plan["shots"][0]["note"] == "雾太大"
    assert "- [x] **S03**" in p.read_text(encoding="utf-8") and "  - 备注：雾太大\n" in p.read_text(encoding="utf-8")   # 重新生成成规范写法


def test_main_refuses_to_overwrite_when_markdown_is_unparseable(tmp_path, capsys):
    W = _work(tmp_path, shoot=False)
    sync.main(["--work", str(W)])
    p = tmp_path / "剪辑确认.md"
    broken = p.read_text(encoding="utf-8") + "\n我想在这里加一段夜景\n"
    p.write_text(broken, encoding="utf-8")
    before = (W / "narration_plan.json").read_text()
    capsys.readouterr()
    assert sync.main(["--work", str(W)]) == 1
    out = capsys.readouterr().out
    assert "看不懂" in out and "我想在这里加一段夜景" in out
    assert p.read_text(encoding="utf-8") == broken and (W / "narration_plan.json").read_text() == before


def test_main_md_dir_is_remembered_and_thumbs_are_relative(tmp_path):
    W = _work(tmp_path, shoot=False)
    (W / "thumbs").mkdir()
    (W / "thumbs" / "c003_0011.50.jpg").write_bytes(b"0")
    (W / "thumbs" / "c003_0040.00.jpg").write_bytes(b"0")
    vault = tmp_path / "vault" / "vlog"
    assert sync.main(["--work", str(W), "--md-dir", str(vault), "--thumbs"]) == 0
    md = (vault / "剪辑确认.md").read_text(encoding="utf-8")
    assert "![c003 0:12](thumbs/c003_0011.50.jpg)" in md and (vault / "thumbs" / "c003_0011.50.jpg").exists()   # 素材目录以外：复制过去
    plan = json.loads((W / "narration_plan.json").read_text())
    assert md_to_edit(md, plan) == (plan, [])                  # 图片行不影响读回
    assert sync.main(["--work", str(W)]) == 0 and not (tmp_path / "剪辑确认.md").exists()   # 记住了放哪


def test_main_without_any_plan(tmp_path, capsys):
    W = tmp_path / "_autocut"
    W.mkdir()
    assert sync.main(["--work", str(W)]) == 1 and "先写拍摄脚本或编排" in capsys.readouterr().err


def test_inputs_are_not_mutated():
    plan = _edit()
    snap = copy.deepcopy(plan)
    md = edit_to_md(plan).replace("  - 时长：12s", "  - 时长：20s")
    md_to_edit(md, plan)
    assert plan == snap


# ====================== 两边都改过：三方合并 ======================

def test_numbers_keep_millisecond_precision():
    assert sync._num(1234.567) == "1234.567" and sync._num(30.0) == "30" and sync._num(0.4) == "0.4"
    plan = _edit()
    plan["items"][2].update(start=1234.567, end=1240.001)
    new, changes = md_to_edit(edit_to_md(plan), plan)
    assert new == plan and changes == []


def test_chapter_title_keeps_users_own_parentheses():
    plan = _shoot()
    plan["chapters"][1].update(title="上山（北高峰）", function="", rhythm="")
    md = shoot_to_md(plan)
    assert "## 2 上山（北高峰） {#ch2}" in md
    assert md_to_shoot(md, plan) == (plan, [])
    plan["chapters"][1].update(function="turn")
    assert md_to_shoot(shoot_to_md(plan), plan) == (plan, [])           # 上山（北高峰）（转折）：只去掉脚本加的那一层


def test_merge3_keeps_agent_additions_and_user_edits():
    base = _edit()
    md = edit_to_md(base).replace("- [ ] **V01**", "- [x] **V01**")
    from_user, _ = md_to_edit(md, base)
    cur = copy.deepcopy(base)
    cur["items"].insert(3, {"id": "P09", "type": "visual", "chapter": "ch1", "text": "Agent 新加的", "dur": 5,
                            "visuals": [{"clip_id": "c030"}], "confirmed": False})
    cur["items"][0]["reason"] = "Agent 补的理由"
    cur["bgm"][0]["gain"] = 0.1
    out = sync.merge3(base, from_user, cur, ("items",))
    by = {it["id"]: it for it in out["items"]}
    assert [it["id"] for it in out["items"]] == ["L01", "L02", "V01", "P09", "V02", "P01", "P02"]
    assert by["V01"]["confirmed"] is True                     # 用户勾的
    assert by["P09"]["text"] == "Agent 新加的"                 # Agent 加的没有因为 Markdown 里没有而被删
    assert by["L01"]["reason"] == "Agent 补的理由" and out["bgm"][0]["gain"] == 0.1


def test_merge3_user_deletion_and_addition_with_agent_changes():
    base = _edit()
    md = edit_to_md(base)
    a, b = md.index("- [x] **P01**"), md.index("- [ ] **P02**")
    md = md[:a] + "- [ ] 原声｜c020 3–8｜小狗\n" + md[b:]
    from_user, _ = md_to_edit(md, base)
    cur = copy.deepcopy(base)
    cur["items"][0]["text"] = "Agent 改过的字"
    out = sync.merge3(base, from_user, cur, ("items",))
    ids = [it["id"] for it in out["items"]]
    assert "P01" not in ids and ids.index("V03") == ids.index("V02") + 1
    assert out["items"][0]["text"] == "Agent 改过的字"


def test_merge3_conflict_when_both_changed_the_same_item():
    base = _edit()
    from_user, _ = md_to_edit(edit_to_md(base).replace("  - 时长：12s", "  - 时长：20s"), base)
    cur = copy.deepcopy(base)
    next(it for it in cur["items"] if it["id"] == "P01")["dur"] = 15
    with pytest.raises(sync.Conflict) as e:
        sync.merge3(base, from_user, cur, ("items",))
    assert e.value.where == ["P01"]
    same = copy.deepcopy(from_user)                            # 两边改成一样的：不算冲突
    assert sync.merge3(base, from_user, same, ("items",)) == same


def test_main_three_way_merge_and_conflict(tmp_path, capsys):
    W = _work(tmp_path, shoot=False)
    sync.main(["--work", str(W)])
    assert json.loads((W / "sync_base_edit.json").read_text()) == _edit()
    # 用户在 Markdown 里勾了 V01；Agent 没先同步就往 JSON 里加了一项
    p = tmp_path / "剪辑确认.md"
    p.write_text(p.read_text(encoding="utf-8").replace("- [ ] **V01**", "- [x] **V01**"), encoding="utf-8")
    plan = _edit()
    plan["items"].append({"id": "P09", "type": "visual", "chapter": "ch2", "text": "新加的", "dur": 5,
                          "visuals": [{"clip_id": "c030"}], "confirmed": False})
    (W / "narration_plan.json").write_text(json.dumps(plan, ensure_ascii=False))
    assert sync.main(["--work", str(W)]) == 0
    got = {it["id"]: it for it in json.loads((W / "narration_plan.json").read_text())["items"]}
    assert got["V01"]["confirmed"] is True and "P09" in got
    assert "**P09** 画面（点名）｜新加的" in p.read_text(encoding="utf-8")
    # 两边都改了 P01 的时长：停下，什么都不写
    md = p.read_text(encoding="utf-8").replace("  - 时长：12s", "  - 时长：20s")
    p.write_text(md, encoding="utf-8")
    plan = json.loads((W / "narration_plan.json").read_text())
    next(it for it in plan["items"] if it["id"] == "P01")["dur"] = 15
    (W / "narration_plan.json").write_text(json.dumps(plan, ensure_ascii=False))
    before = (W / "narration_plan.json").read_text()
    capsys.readouterr()
    assert sync.main(["--work", str(W)]) == 1
    assert "都改了同一处（P01）" in capsys.readouterr().out
    assert (W / "narration_plan.json").read_text() == before and p.read_text(encoding="utf-8") == md


# ====================== 同框（画中画） ======================

def _edit_pip():
    plan = _edit()
    plan["items"][2]["pip"] = {"layout": "split", "side": "right", "clip_id": "c020", "at": 12, "focus": 0.3, "audio": True}
    plan["items"][4]["pip"] = {"layout": "window", "corner": "br", "size": 0.3, "clip_id": "c021", "at": 0}
    return plan


def test_pip_lines_roundtrip():
    plan = _edit_pip()
    md = edit_to_md(plan)
    assert "  - 同框：分屏 右 c020@0:12 取景 0.3 带声音" in md and "  - 同框：小窗 右下 30% c021@0:00" in md
    assert md_to_edit(md, plan) == (plan, [])


def test_pip_edit_add_and_remove():
    plan = _edit_pip()
    md = edit_to_md(plan)
    md = md.replace("  - 同框：分屏 右 c020@0:12 取景 0.3 带声音", "  - 同框：分屏 上 c022@1:05 主取景 0.7")
    md = md.replace("  - 同框：小窗 右下 30% c021@0:00\n", "")
    md = md.replace("  - 录音：待录", "  - 录音：待录\n  - 同框：小窗 左上 25% c030@3")
    new, changes = md_to_edit(md, plan)
    by = {it["id"]: it for it in new["items"]}
    assert by["V01"]["pip"] == {"layout": "split", "side": "top", "clip_id": "c022", "at": 65, "main_focus": 0.7}
    assert "pip" not in by["P01"] and any("P01：去掉了同框" in c for c in changes)
    assert by["L02"]["pip"] == {"layout": "window", "corner": "tl", "size": 0.25, "clip_id": "c030", "at": 3}


def test_pip_unparsed_forms():
    plan = _edit_pip()
    md = edit_to_md(plan)
    for new_, why in [("同框：分屏 中间 c020@0:12", "位置「中间」不认识"), ("同框：并排 右 c020@0:12", "同框写成"),
                      ("同框：分屏 右 第二段", "素材「第二段」找不到"), ("同框：分屏 右 c020@0:12 取景 3", "0–1 之间"),
                      ("同框：分屏 右 c020@0:12 慢放", "「慢放」不认识")]:
        with pytest.raises(Unparsed) as e:
            md_to_edit(md.replace("同框：分屏 右 c020@0:12 取景 0.3 带声音", new_), plan)
        assert any(why in w for _, _, w in e.value.problems), why


def _edit_cap():
    plan = _edit()
    plan["items"][3]["caption"] = "最后 1 公里 · 4'30"
    plan["items"][4]["caption"] = {"text": "第 9 公里", "at": 2, "dur": 4}
    return plan


def test_caption_lines_roundtrip():
    plan = _edit_cap()
    md = edit_to_md(plan)
    assert "  - 文字：最后 1 公里 · 4'30" in md and "  - 文字：第 9 公里｜第 2s 起 4s" in md
    assert md_to_edit(md, plan) == (plan, [])


def test_caption_edit_add_change_and_remove():
    plan = _edit_cap()
    md = edit_to_md(plan)
    md = md.replace("  - 文字：最后 1 公里 · 4'30\n", "")
    md = md.replace("  - 文字：第 9 公里｜第 2s 起 4s", "  - 文字：第 9 公里 · 提速｜3s")
    md = md.replace("  - 录音：待录", "  - 录音：待录\n  - 文字：热身")
    new, changes = md_to_edit(md, plan)
    by = {it["id"]: it for it in new["items"]}
    assert "caption" not in by["V02"] and any("V02：去掉了说明文字" in c for c in changes)
    assert by["P01"]["caption"] == {"text": "第 9 公里 · 提速", "dur": 3.0}
    assert any("P01：说明文字改成「第 9 公里 · 提速」" in c for c in changes)
    assert by["L02"]["caption"] == "热身"
    with pytest.raises(Unparsed) as e:
        md_to_edit(md.replace("  - 文字：热身", "  - 文字：热身｜很久"), plan)
    assert any("第 2s 起 4s" in w for _, _, w in e.value.problems)


# ====================== 素材写得让人看得懂 ======================

NAMES = {"c003": "IMG_5672.MOV", "c007": "VID_20261205_112556.mp4", "c010": "IMG_5700.MOV", "c020": "DJI_0042.MP4"}


def test_every_clip_shows_file_name_time_and_description():
    md = edit_to_md(_edit_pip(), NOTES, TRIAL, names=NAMES)
    assert "c003@0:12（消音）〔IMG_5672.MOV · 石阶上山，雾很大〕" in md
    assert "原声｜c007 0:30.6–0:36.8〔VID_20261205_112556.mp4〕｜到顶时大家的欢呼" in md
    assert "c010 0:04–0:09〔IMG_5700.MOV · 林间的脚步声〕" in md
    assert "同框：分屏 右 c020@0:12〔DJI_0042.MP4〕 取景 0.3 带声音" in md
    assert "素材：c010〔IMG_5700.MOV · 林间的脚步声〕；c011；c012" in md
    assert "挑中：c010@0:04.4〔IMG_5700.MOV · 林间的脚步声〕 +15.5s" in md
    plan = _edit_pip()
    assert md_to_edit(edit_to_md(plan, NOTES, TRIAL, names=NAMES), plan, NAMES) == (plan, [])     # 〔〕里的说明不影响读回


def test_user_can_write_file_names_instead_of_ids():
    plan = _edit_pip()
    md = edit_to_md(plan, names=NAMES)
    md = md.replace("  - 画面：c001@0:08；c002", "  - 画面：IMG_5672.MOV@1:02.5；IMG_5700")             # 带不带扩展名都认
    md = md.replace("原声｜c007 0:30.6–0:36.8〔VID_20261205_112556.mp4〕", "原声｜DJI_0042.MP4 0:03–0:08")
    md = md.replace("同框：分屏 右 c020@0:12〔DJI_0042.MP4〕", "同框：分屏 右 IMG_5700.MOV@0:20")
    new, _ = md_to_edit(md, plan, NAMES)
    by = {it["id"]: it for it in new["items"]}
    assert by["P01"]["visuals"] == [{"clip_id": "c003", "at": 62.5}, {"clip_id": "c010"}]
    assert (by["V01"]["clip_id"], by["V01"]["start"], by["V01"]["end"]) == ("c020", 3, 8)
    assert (by["V01"]["pip"]["clip_id"], by["V01"]["pip"]["at"]) == ("c010", 20)


def test_unknown_or_ambiguous_file_name_is_reported():
    plan = _edit()
    md = edit_to_md(plan).replace("  - 画面：c001@0:08；c002", "  - 画面：IMG_9999.MOV@0:01")
    with pytest.raises(Unparsed) as e:
        md_to_edit(md, plan, NAMES)
    assert any("IMG_9999.MOV」找不到" in w for _, _, w in e.value.problems)
    dup = dict(NAMES, c030="IMG_5672.MOV")                 # 两个文件夹里有同名文件
    md = edit_to_md(plan).replace("  - 画面：c001@0:08；c002", "  - 画面：IMG_5672.MOV")
    with pytest.raises(Unparsed) as e:
        md_to_edit(md, plan, dup)
    assert any("有重名（c003、c030）" in w for _, _, w in e.value.problems)


def test_clock_format_roundtrips():
    for x in (0, 9.5, 12, 59.999, 60, 65.25, 3725.5):
        assert sync.to_seconds(sync._clock(x)) == round(x, 3)
    assert sync._clock(65.25) == "1:05.25" and sync._clock(9) == "0:09" and sync._clock(0) == "0:00"


def test_thumbnails_are_on_by_default_and_cover_pip_and_picked(tmp_path):
    W = _work(tmp_path, shoot=False)
    plan = _edit_pip()
    (W / "narration_plan.json").write_text(json.dumps(plan, ensure_ascii=False))
    (W / "narration_trial.json").write_text(json.dumps(TRIAL, ensure_ascii=False))
    (W / "thumbs").mkdir()
    for f in ("c003_0011.50.jpg", "c020_0012.00.jpg", "c010_0004.00.jpg", "c007_0033.00.jpg"):
        (W / "thumbs" / f).write_bytes(b"0")
    assert sync.main(["--work", str(W)]) == 0
    md = (tmp_path / "剪辑确认.md").read_text(encoding="utf-8")
    assert "![c003 0:12](_autocut/thumbs/c003_0011.50.jpg)" in md
    assert "  - 缩略图：![c007 0:33.7](_autocut/thumbs/c007_0033.00.jpg) ![c020 0:12](_autocut/thumbs/c020_0012.00.jpg)" in md   # 原声段 + 同框
    assert "![c010 0:04.4](_autocut/thumbs/c010_0004.00.jpg)" in md                                                 # 自动挑中的镜头
    assert sync.main(["--work", str(W), "--no-thumbs"]) == 0
    assert "![" not in (tmp_path / "剪辑确认.md").read_text(encoding="utf-8")


def test_main_reads_names_from_inventory(tmp_path):
    from common import write_csv
    W = _work(tmp_path, shoot=False)
    write_csv(str(W / "inventory.csv"), [{"clip_id": "c003", "name": "IMG_5672.MOV", "path": "/x/IMG_5672.MOV"}],
              ["clip_id", "name", "path"])
    assert sync.main(["--work", str(W)]) == 0
    p = tmp_path / "剪辑确认.md"
    md = p.read_text(encoding="utf-8")
    assert "c003@0:12（消音）〔IMG_5672.MOV〕" in md
    p.write_text(md.replace("  - 画面：c001@0:08；c002", "  - 画面：IMG_5672.MOV@0:40"), encoding="utf-8")
    assert sync.main(["--work", str(W)]) == 0
    got = {it["id"]: it for it in json.loads((W / "narration_plan.json").read_text())["items"]}
    assert got["P01"]["visuals"] == [{"clip_id": "c003", "at": 40}]


def test_thumbnails_are_copied_next_to_markdown_outside_footage_folder(tmp_path):
    W = _work(tmp_path, shoot=False)
    (W / "thumbs").mkdir()
    (W / "thumbs" / "c003_0011.50.jpg").write_bytes(b"jpg")
    vault = tmp_path / "vault"
    (vault / ".obsidian").mkdir(parents=True)
    (vault / ".obsidian" / "app.json").write_text(json.dumps({"attachmentFolderPath": "./00_assets"}))
    notes = vault / "999 Vlog" / "trip"
    assert sync.main(["--work", str(W), "--md-dir", str(notes)]) == 0
    md = (notes / "剪辑确认.md").read_text(encoding="utf-8")
    assert "![c003 0:12](00_assets/c003_0011.50.jpg)" in md
    assert (notes / "00_assets" / "c003_0011.50.jpg").read_bytes() == b"jpg"
    assert not (notes / "00_assets" / "c010_0004.00.jpg").exists()            # 只复制用到的
    other = tmp_path / "plain"                                                 # 不是 Obsidian 库：放 thumbs
    assert sync.main(["--work", str(W), "--md-dir", str(other)]) == 0
    assert "![c003 0:12](thumbs/c003_0011.50.jpg)" in (other / "剪辑确认.md").read_text(encoding="utf-8")
    assert sync.assets_dir(str(W), str(tmp_path)) is None                       # 素材目录里：直接引用，不复制



# ====================== 旁白稿（只读，录音用） ======================

def test_script_md_lists_lines_and_cues():
    md = sync.script_to_md(_edit(), "标毅线")
    assert md.startswith("# 标毅线 — 旁白稿")
    assert "共 2 句" in md and "已录 1 句，待录 1 句" in md
    assert "**L01** 凌晨四点，我们从山脚出发。" in md and "✓ 约 3 秒" in md
    assert "**L02** 还没录的一句" in md and "待录 · 约 2 秒" in md
    assert "*（这里停一下，放原声：到顶时大家的欢呼）*" in md
    assert "## 2 夜路" not in md                      # 这一章没有旁白句：不列
    plan = _edit()
    plan["items"] = [it for it in plan["items"] if it["type"] != "line"]
    assert sync.script_to_md(plan) is None


def test_main_writes_script_md_only_for_recorded_narration(tmp_path, capsys):
    W = _work(tmp_path)
    assert sync.main(["--work", str(W)]) == 0
    p = tmp_path / "旁白稿.md"
    assert p.exists() and "# 标毅线 · 拉练 — 旁白稿" in p.read_text(encoding="utf-8")
    plan = _edit()
    plan["voice"] = "live"
    plan["items"] = [it for it in plan["items"] if it["type"] != "line"]
    (W / "narration_plan.json").write_text(json.dumps(plan, ensure_ascii=False))
    p.unlink()
    assert sync.main(["--work", str(W)]) == 0 and not p.exists()
