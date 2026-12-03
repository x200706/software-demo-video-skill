# software-demo-video-skill：網頁系統演示影片一條龍

適用 **Claude Code、OpenAI Codex CLI** 等能在本機執行指令的 AI 代理（Agent Skills 格式：`SKILL.md` ＋ `scripts/`）。

讓 AI 代理自動操作你的網頁並錄影，配上台灣中文女聲旁白、燒上字幕，輸出 1080p mp4。
錄影時會有游標移動、點擊漣漪、平滑捲動、圖表框選縮放、逐字打字等效果，最後還能把影片內嵌進 PowerPoint。
也可以把 TTS 換成你自己錄的聲音：自動對齊、替換補錄的句子、去掉呼吸聲和麥克風碰撞聲、讓音量均勻。

整條管線都在本機執行：**Edge（DevTools 錄影）→ Windows 內建語音（雅婷）→ ffmpeg 合成並加上字幕**。旁白不會傳到外部的 TTS 服務。

## 需求

- **Windows 10／11**，有裝 Microsoft Edge
- 能在本機跑指令的 AI 代理：[Claude Code](https://claude.com/claude-code)、Codex CLI 等（ChatGPT／Claude 網頁版的雲端環境不行）
- [ffmpeg](https://www.gyan.dev/ffmpeg/builds/)（full build，要加進 PATH）
- Python 3.10 以上：
  ```powershell
  pip install websocket-client numpy pillow
  ```
- 台灣中文語音：Windows 設定 → 時間與語言 → 語音 → 新增語音 → 中文（台灣）。會用到 Yating（女聲），另有 Zhiwei（男聲）、Hanhan（女聲）可選

## 安裝

```powershell
# Claude Code
git clone https://github.com/x200706/software-demo-video-skill "$env:USERPROFILE\.claude\skills\web-demo-video"
# OpenAI Codex CLI
git clone https://github.com/x200706/software-demo-video-skill "$env:USERPROFILE\.codex\skills\web-demo-video"
```

重開代理就能用。不支援 Skill 的工具，可以直接跟它說「照 `SKILL.md` 的流程做」。
macOS／Linux 的資料夾位置相同（`~/.claude/skills/`、`~/.codex/skills/`），但配音腳本只支援 Windows，要自己改成其他 TTS（例如 macOS 的 `say`）。

## 使用

直接跟 AI 代理說，例如：

> 幫我錄一支 2 分鐘內的系統演示影片，展示訓練和預測兩個功能，要配音和字幕

代理會依照 `SKILL.md` 的流程進行：

1. 啟動你的網頁
2. 寫旁白
3. 合成配音
4. 寫操作腳本並錄影
5. 合成影片，並自己看過縮圖檢查

需要授權碼或密碼的欄位，代理會停下來請你自己貼，不會代為輸入。

## 檔案

| 檔案 | 用途 |
|---|---|
| `SKILL.md` | 給 AI 代理看的完整流程和注意事項 |
| `scripts/demo_kit.py` | DevTools 操作與錄影：游標、點擊、拖曳、打字、捲動、等待，以及跟著旁白同步動作 |
| `scripts/tts.ps1` | 呼叫 Windows OneCore 語音合成一句話 |
| `scripts/gen_tts.py` | 依 `lines.py` 合成全部旁白，記錄每句長度 |
| `scripts/make_video.py` | 影格、配音、ASS 字幕合成 mp4 |
| `scripts/voice_process.py` | 換成人工配音：對齊第一個字、`--replace` 補錄、降噪、去呼吸聲、音量均勻，並可替換 PPT 內嵌影片 |
| `examples/` | 實際範例：[Rain Autoresearch](https://github.com/x200706/rain-autoresearch-ui)（Gradio）的訓練評估與線上預測演示 |

## 自己手動跑

```powershell
# 工作資料夾裡放 lines.py（旁白）和你的操作腳本 demo.py
python <skill>\scripts\gen_tts.py --voice Yating --rate 1.08
python demo.py
python <skill>\scripts\make_video.py demo.mp4
```

`lines.py` 的格式：

```python
LINES = [
    ('intro1', '這是我們開發的系統。', None),                       # (代號, 唸出來的字, 字幕；None 表示和唸的一樣)
    ('pred2', '例如二〇二六年八月九日早上六點。', '例如 2026 年 8 月 9 日 06:00。'),
]
```

## 換成自己的聲音

看著 TTS 版的字幕唸一遍（Windows 錄音機即可），然後：

```powershell
python <skill>\scripts\voice_process.py --video demo.mp4 --voice "錄製 (23).m4a" --out demo_voice.mp4
# 有一句唸錯、另外補錄：把那段（影片秒數）換掉
python <skill>\scripts\voice_process.py --video demo.mp4 --voice "錄製 (23).m4a" --replace "22.84-31.40=錄製 (27).m4a" --out demo_voice.mp4
```

處理：高通 90 Hz → 頻譜降噪 → 動態音量拉平＋壓縮 → 響度標準化 -14 LUFS；句子之間用人聲頻帶 gate 和基頻偵測去掉呼吸、碰撞聲（句中換氣保留）。漏掉的雜音用 `--mute "開始-結束"` 補。

## 授權

[MIT](LICENSE)：可自由使用、修改、再散布，保留版權聲明即可。
