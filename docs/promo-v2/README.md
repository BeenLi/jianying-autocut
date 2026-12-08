# 宣传片 2.0（Remotion）

`promo.mp4` 是 README 里那支 2 分 44 秒的宣传片。它用一期真实的越野跑 vlog（杭州标毅线），把整个流程走了一遍：拍摄前 → 拍摄 → 定调 → Agent 看懂素材 → 写故事、选 BGM → 录旁白 → 试排、生成剪映草稿 → 打磨 → 封面和话题标签 → 发布，最后是总结和展望。

所有处理和渲染都在本机完成。素材、录音和配乐不进仓库。

## 文件

| 路径 | 是什么 |
|:--|:--|
| `make_narration.py` → `旁白稿.md` | 旁白稿：每句话和估算时长 |
| `tools/prepare_data.py` | 从这一期的 `_autocut/` 里取画面描述、转写、章节、BGM 波形，写到 `src/generated/data.json` |
| `tools/voice.py` | 把录好的旁白按句切开、统一响度，写出每句时长（`src/generated/voice.json`） |
| `tools/mask_video.py`、`tools/stills.py` | 本机人脸检测加马赛克，切出代理片段和截帧，放到 `public/footage/` |
| `tools/extract_workflow.py` | 从 `docs/workflow.html` 取出工作流图，供动画使用 |
| `src/` | Remotion 工程：`timeline.ts` 按旁白排时间轴，`scenes/` 是各段画面，`map/` 是工作流图上的流动动画 |

## 重新渲染

```bash
npm install
python3 tools/prepare_data.py <素材目录>
python3 tools/voice.py <录音文件夹>
python3 ../promo/music.py public/music.wav --seconds 180
npx remotion render Promo out/宣传片2.0.mp4
```

`public/footage/` 里的代理片段要先用 `tools/` 里的脚本从素材生成，生成后逐张检查人脸是否都已打码。
