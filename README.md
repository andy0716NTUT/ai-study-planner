# AI 智慧讀書規劃與學習進度追蹤系統

期末專案：輸入考試科目、考試日期、每日可讀書時間與弱項單元，系統以兩階段
Planning Agent 產生讀書計畫，追蹤完成進度，未完成時動態重新排程，並提供
各科目完成率統計。

在時間表點選任務旁的「📖 學習」，即可查看重點、例題、練習題與解析。程式碼可直接複製，學習資源會快取在本機 SQLite 資料庫。

## 快速開始（本機）

新版介面零額外依賴（Python 標準函式庫 + 客製 HTML/CSS/JS），不用裝套件：

```bash
python app.py                    # 開啟 http://127.0.0.1:7860
```

使用 LLM 模式時需安裝 AISuite 的 Groq 套件並設定金鑰（見下）。
舊版 Gradio 介面保留在 `app_gradio.py`。

介面支援響應式設計（RWD）：手機瀏覽器開啟會自動切換單欄版面，
科目/單元標籤與任務列觸控區加大。手機與電腦連同一 Wi-Fi 時，
用下面方式啟動，手機開 `http://<電腦區網IP>:7860` 即可使用：

```bash
HOST=0.0.0.0 python app.py
```

## LLM 模式（選用）

在 Windows PowerShell 中，首次安裝並啟動本機網頁版可執行下列指令。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install "aisuite[groq]==0.2.0" python-dotenv
if (!(Test-Path .env)) { Copy-Item .env.example .env }
.\.venv\Scripts\python.exe -X utf8 app.py
```

在與 `planner.py` 同一層的 `.env` 填入金鑰，第一階段任務拆解就能透過 AISuite 呼叫 Groq。

```dotenv
GROQ_API_KEY=
GROQ_MODEL=groq:openai/gpt-oss-120b
```

首次填入金鑰後，存檔並重新整理網頁即可。更換已載入的金鑰或模型後，請重新啟動程式。系統環境變數優先於 `.env`。

未設定金鑰時自動使用規則式規劃器，功能完整可用，介面上會標示目前模式。
金鑰請勿寫入程式碼或提交到公開儲存庫。

## 分享與資料儲存

本機網頁版預設只在 `127.0.0.1` 執行。共用同一台伺服器的人員會使用同一份讀書計畫。啟用 Groq 後，產生計畫或學習資源時會將相關輸入送往 Groq。

如需分享舊版 Gradio 介面，可安裝 `requirements.txt` 中的套件，再以 `SHARE=1 python app_gradio.py` 啟動（Bash）。請只與信任的人分享連結。

## 檔案說明

| 檔案 | 說明 |
|---|---|
| `app.py` + `static/index.html` | 本機客製網頁介面（零依賴） |
| `app_gradio.py` | 舊版 Gradio 介面（備份） |
| `planner.py` | 核心邏輯：兩階段規劃、排程、重新排程、SQLite 持久化、統計 |
| `tests/test_planner.py` | 自動化測試（8 項） |
| `.env.example` | Groq 設定範例，請將個人金鑰保留在本機的 `.env` |
| `build_presentation.py` + `links.json` | 填入連結後重建 PDF |
| `DEMO_SCRIPT.md` | 3 分鐘 Demo 影片腳本 |
| `screenshots-new/`、`screenshots/` | 新版與舊版介面截圖 |
| `fonts/OFL.txt` | 簡報使用的 Noto Sans TC 字型授權 |

## 測試

```bash
python -m pip install pytest pandas
python -m pytest tests/ -q
```

## 把連結填入簡報首頁

1. 錄製 Demo 影片並上傳 YouTube（見 `DEMO_SCRIPT.md`）。
2. 用上面任一方式取得可執行連結。
3. 複製 `links.json.example` 為 `links.json`，填入兩個連結。
4. 執行 `python build_presentation.py`，PDF 首頁即更新。
