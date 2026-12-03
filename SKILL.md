---
name: web-demo-video
description: 一條龍製作網頁系統演示影片：用 Edge＋DevTools 自動操作網頁並錄影（含假游標、點擊漣漪、平滑捲動、框選縮放、逐字打字），Windows 內建台灣女聲 TTS 配音，燒錄中文字幕，輸出 1080p mp4，並可替換 PPT 影片縮圖與連結；也能把配音換成使用者自己錄的人聲（對齊、補錄替換、去呼吸聲、音量均勻）。使用者說要「錄系統操作影片」「演示影片」「配音上字幕」「demo 影片」「換成我的錄音」「人工配音」時使用。
---

# 網頁操作演示影片（錄影＋TTS 配音＋字幕）

整條管線全在本機：**Edge（CDP 螢幕錄影）→ Windows OneCore TTS（雅婷）→ ffmpeg 合成＋燒字幕**。
腳本在本 skill 的 `scripts/`，完整範例在 `examples/`（Rain Autoresearch 的訓練評估＋線上預測，鞍部站，約 118 秒）。

## 需求檢查
- `ffmpeg` 在 PATH（要有 libass，full build 即可）。
- Python 套件：`websocket-client`、`numpy`、`pillow`。
- 台灣中文語音：`Yating`（女）、`Zhiwei`（男）、`Hanhan`（女）。確認方式：`scripts/tts.ps1` 試合成一句。
- 字型：`Microsoft JhengHei`（字幕用）。

## 流程

工作資料夾放在 scratchpad（例如 `<scratchpad>/video/`），以下指令都在那裡執行。`S` 代表本 skill 的 `scripts` 資料夾路徑。

1. **啟動受測網頁**：用 `preview_start` 啟動專案的開發伺服器。
2. **開一個有畫面的 Edge 視窗**（不要用 headless，因為使用者可能要貼授權碼，也可能想看錄影過程）：
   ```powershell
   Start-Process "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe" -ArgumentList "--remote-debugging-port=9334","--user-data-dir=<scratchpad>\edgeprof","--no-first-run","--no-default-browser-check","--disable-sync","--disable-backgrounding-occluded-windows","--disable-renderer-backgrounding","--disable-background-timer-throttling","--window-size=1400,900","--app=http://127.0.0.1:<port>/"
   ```
   錄影解析度由 `connect()` 模擬成 1920×1080，與視窗大小無關。
3. **機密欄位（API key、授權碼）一律請使用者自己貼**：先用 CDP 切到那個畫面並 focus 欄位，再用 AskUserQuestion 請使用者貼好後回覆。之後只能檢查 `value.length`，不能讀出內容。錄影裡 password 欄位只會顯示圓點。**之後不可以 reload 頁面**，否則要請使用者重貼。
4. **寫旁白** `lines.py`：`LINES = [(key, 唸出來的字, 字幕或 None), ...]`
   - 一句一個 key，一句約 4–7 秒，字幕一行放得下。
   - 唸法和字幕可以不同。例如唸「二〇二六年八月九日早上六點」，字幕寫「2026 年 8 月 9 日 06:00」；唸「L L M」「Light G B M」，字幕寫「LLM」「LightGBM」；「≥」要唸成「大於等於」。
   - 影片長度 ≈ 旁白總長 × 1.25。使用者有時間上限時，先算好旁白總長。
5. **合成配音**：`python $S/gen_tts.py --voice Yating --rate 1.08`。結果寫進 `tts/*.wav` 和 `tts/dur.json`，可以用 `--only key1 key2` 只重做某幾句。
6. **寫操作腳本**：參考 `examples/rain_ui_demo.py`，結構是：
   ```python
   import sys; sys.path.insert(0, r'<S>')
   from demo_kit import *
   connect(url_match='<port>')        # 選網址含這段字的分頁
   # 準備（不錄）：用真實點擊把畫面重設到起點，每步之後 wait_idle()
   start()                             # 開始錄
   say('intro1', lambda: move(1150, 520))
   def f(): click_el(label('線上預測')); hover_el(...)
   say('pred1', f)                     # 這句旁白開始的同時執行 f，然後等到旁白唸完
   finish()                            # 寫出 rec.json、frames/，並印出每段長度
   ```
   可用的工具：`move`、`click`、`click_el`、`hover_el`、`drag`（Plotly 框選縮放）、`type_keys`（逐字打字）、`scroll_to`（平滑捲動，被打斷會重試）、`wait_for`、`wait_idle`（等 Gradio 的處理中狀態消失）、`label`、`text_el`、`block_of`、`box`、`ev`（執行 JS）。
7. **錄影**：`python demo.py`。看印出的每段 `seg` 和 `tts`：某段明顯比旁白長，就是動作太多或等太久。
8. **合成影片**：`python $S/make_video.py demo.mp4`
9. **自己先檢查一遍**（每次都要做）：
   ```bash
   ffmpeg -i demo.mp4 -vf "fps=1/5,scale=480:-1,tile=4x6" -frames:v 1 sheet.png
   ```
   讀這張縮圖，確認畫面、游標、字幕都對；有問題的段落用 `-ss <秒> ... fps=1` 放大看。
10. **交付**：把 mp4 複製到使用者的資料夾。需要的話更新 PPT（見下一節）。

## PPT 縮圖與連結
- 縮圖從 `rec.json` 的影格挑：在某句旁白開始後約 3 秒的影格，沒有字幕、畫面也最乾淨。
- **內嵌影片（建議）**：`t.shapes.add_movie(mp4, left, top, w, h, poster_frame_image=poster.png, mime_type='video/mp4')`。用 PIL 把半透明暗化和播放鈕直接畫進 poster，不要在影片上面再疊形狀，否則放映時會擋住點擊。完成後用 PowerPoint COM 檢查：`Shape.Type==16`、`MediaFormat.IsEmbedded`、`MediaFormat.Length`。
- 改用外部連結時，python-pptx 對縮圖、遮罩、播放鈕加連結：`shape.click_action.hyperlink.address = '系統演示影片.mp4'`。用和 pptx 同資料夾的相對路徑，上傳 YouTube 之後再換成網址。
- **文字不要加超連結**：PowerPoint 會強制把連結文字變成主題的藍色加底線，破壞無彩色版面。

## 換成人工配音（`scripts/voice_process.py`）
使用者想用自己的聲音時，先給 TTS 版影片，請他**看著字幕跟著唸**（Windows 錄音機即可），錄好後：
```powershell
python $S/voice_process.py --video demo.mp4 --voice "錄製 (23).m4a" --out demo_voice.mp4
```
- **對齊**：找錄音裡第一個字（位準連續 0.2 秒高於 -35 dBFS，再往前退到軟起音），放到 `--align-to` 秒（預設讀同資料夾 `rec.json` 第一句旁白的開始時間，沒有就用 0.8）。開頭的留白、按錄音鍵的雜音會一起切掉。
- **某句唸錯、補錄一段**：`--replace "22.84-31.40=錄製 (27).m4a"`。那段（影片時間，用 `rec.json` 或字幕時間找）先清成靜音，補錄檔去頭尾留白後放在原句開口處。補錄比原句長時會被截掉並提示，要把區間放寬到下一句開始前。可重複。
- **處理鏈**：`highpass=90Hz` → `afftdn` 頻譜降噪 → `dynaudnorm`（逐段拉平音量）→ `acompressor` 3:1 → `loudnorm` 到 `--lufs`（預設 -14，網路影片的常見響度，真峰值 -1 dBFS）。
- **去呼吸聲、麥克風碰撞**：以 300–7500 Hz 人聲頻帶做 gate（-42 dB，忽略短於 50 ms 的突波，前留 120 ms、後留 200 ms，15 ms 淡入淡出）。另外，和其他語音隔開 ≥300 ms、不到 2 秒、幾乎沒有基頻（自相關 75–400 Hz，有聲比例 < 0.3）的片段當成呼吸或碰撞清掉。印出的清單要對照影片聽一下；漏網的用 `--mute "116.7-118.2"` 手動補。
- **句子中間的換氣保留不動**（硬切會讓句子斷掉）；印出的「phrase loudness spread」是各句響度最大最小差，處理後約 3–4 dB 算均勻。
- `--pptx deck.pptx` 會順便把簡報內嵌的同一支影片換掉（先備份成 `.bak`）。換完用 PowerPoint COM 檢查 `MediaFormat.Length`。
- 中間檔放在 `--workdir`（預設 `voice_work/`）：`spliced.wav`（對齊＋補錄）、`leveled.wav`、`final.wav`，可以拿來單獨試聽。
- 錄音建議（給使用者）：麥克風離嘴一個拳頭、偏一點避開氣流；句間停半秒；唸錯就停一下重唸整句，之後再用 `--replace` 換。

## 踩過的坑（一定要遵守）
- **CDP 收影格的執行緒要先 ack、資料先放記憶體**，錄完再寫檔。邊收邊寫檔會讓 screencast 變慢，CDP 回應延遲好幾秒，影片會拖長快一倍（`demo_kit.CDP` 已經這樣處理）。
- **Gradio 的 radio、tab 要用真實滑鼠點擊**（`click_el`）。JS 的 `label.click()` 有時只改了畫面，沒觸發後端的 change，之後再點同一個選項就不會有反應。
- **點擊前元件必須在畫面內**：被捲出去的元件座標是負的或 0，點了沒反應。先 `scroll_to`；切換模式前把左右兩欄都捲回頂端。
- **Plotly 框選**：框寬至少 10 px 才會生效，日期軸 `d.y` 可能是字串（比較前先 `+`），範圍太大時分兩次縮放（±30 天 → ±2.5 天）。
- **`<input type=date>` 逐字打字**：打到一半的日期會觸發 change，App 可能把日期改掉並跳警告。打字期間在 window capture 階段把 change 擋掉，打完再補送一次（見範例 `pred2`）。
- **上一輪的結果還留在畫面上**：不能 reload 時，用注入的 `<style>` 先把結果區藏起來，按下執行後再取消（見範例 `hidepred`）。
- **Edge 視窗被擋住或在背景時，Gradio 前端可能整個卡住**（大量元件 pending、伺服器卻是閒置的）：先 `c.call('Page.bringToFront')`。真的卡死只能 reload，機密欄位要請使用者重貼。
- **失敗重跑前先 `wait_idle()`**：前一次中斷時留下的事件可能還在排隊。
- 字幕用 ASS、`BorderStyle=3`（半透明黑底），放在畫面底部；1080p 用 46 號字。
- 不要替使用者輸入任何金鑰或密碼；也不要用外部 TTS 服務送出專案內容，除非使用者明確同意。
