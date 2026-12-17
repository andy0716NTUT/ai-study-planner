# 學習資源功能 Patch 安裝說明

為 AI 智慧讀書規劃系統新增「完整學習資源」：每個任務旁有「📖 學習」按鈕，
點開學習面板，顯示該單元的重點整理、例題講解、練習題（提示與答案可摺疊展開）、
延伸關鍵字。

- **LLM 模式**（有設定 `GROQ_API_KEY` 或 `Groq` 環境變數）：用 Groq
  （AISuite，`groq:llama-3.3-70b-versatile`）即時生成該單元的完整學習內容。
- **規則模式**（未設定 key）：給範本式學習指引（學習流程、自我檢核題），功能完整可用。
- 生成內容快取在 SQLite `learning_cache` 表，同一任務第二次點開直接讀快取；
  規則式快取在之後設定 key 時會自動升級為 LLM 生成。面板上有「重新生成」按鈕可強制更新。

## 套用方式

在專案根目錄（`app.py`、`planner.py` 所在資料夾）執行其一：

```bash
# 方法一：git（推薦，會檢查衝突）
git apply learning-resources.patch

# 方法二：patch 指令
patch -p1 < learning-resources.patch
```

套用後照常啟動即可，不需要額外安裝套件（LLM 模式沿用既有 aisuite）：

```bash
python app.py        # http://127.0.0.1:7860
```

驗證：`python -m pytest tests/ -q`（應為 8 passed）；
產生計畫後點任一任務的「📖 學習」按鈕，應開啟學習面板。

若 patch 套用失敗（程式已被改過），請把 `learning-resources.patch` 交給 Codex，
請它依 patch 內容把相同變更套進現有程式，重點是下面四個檔案的變更。

## 改了哪些檔

| 檔案 | 變更 |
|---|---|
| `planner.py` | 檔尾新增學習資源模組：`extract_unit()` 從任務標題反推單元、`rule_based_learning()` 範本指引、`llm_learning()` Groq 生成（JSON 驗證）、`get_learning()` 快取邏輯（SQLite `learning_cache` 表，自動建表） |
| `app.py` | 新增 `POST /api/learning` 端點（body：`{subject, title, force}`） |
| `static/index.html` | 任務列加「📖 學習」按鈕、學習面板 overlay（重點/例題/練習題摺疊答案/關鍵字/重新生成）、對應 CSS |
| `tests/test_planner.py` | 新增 1 個測試：規則模式生成 + 快取命中 + 單元反推 |

## 注意

- 快取存在既有 `study_planner.db`（新增 `learning_cache` 表，不影響原有任務資料）。
- LLM 生成失敗（key 無效、網路問題、格式錯誤）會自動 fallback 規則式指引，不會讓介面壞掉。
- 學習內容由 LLM 生成，可能有錯誤，重要觀念請對照教材確認。
