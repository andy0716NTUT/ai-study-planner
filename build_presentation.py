"""Build presentation PDF (16:9 slides). Edit links.json then re-run to insert real links.

Usage:
    cp links.json.example links.json   # fill in youtube / demo URLs
    python build_presentation.py
"""
import json
from pathlib import Path

from PIL import Image as PILImage
from reportlab.lib import colors
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

ROOT = Path(__file__).parent
W, H = 960, 540  # 16:9

# ---------- fonts (Noto Sans TC, embedded & subset by reportlab) ----------
def _register(name, candidates):
    for c in candidates:
        if (ROOT / c).exists():
            pdfmetrics.registerFont(TTFont(name, str(ROOT / c)))
            return
    raise FileNotFoundError(candidates)

_register("TC", ["fonts/NotoSansTC-Regular.ttf", "fonts/NotoSansTC.ttf"])
_register("TCB", ["fonts/NotoSansTC-Bold.ttf", "fonts/NotoSansTC.ttf"])
REG, BOLD = "TC", "TCB"

# ---------- palette ----------
NAVY = colors.HexColor("#0B2440")
NAVY2 = colors.HexColor("#123A63")
TEAL = colors.HexColor("#0E9594")
TEAL_D = colors.HexColor("#0B7473")
ACCENT = colors.HexColor("#F59E0B")
INK = colors.HexColor("#1E293B")
MUTED = colors.HexColor("#64748B")
BG = colors.HexColor("#F6F9FB")
CARD = colors.white
LINE = colors.HexColor("#DCE6EE")
LIGHT_TEAL = colors.HexColor("#E6F4F3")

links = {"youtube": "（待填入 YouTube Demo 影片連結）",
         "demo": "（待填入可執行連結：Gradio share / Hugging Face Spaces / Colab）"}
if (ROOT / "links.json").exists():
    links.update(json.loads((ROOT / "links.json").read_text(encoding="utf-8")))

TOTAL = 12
c = canvas.Canvas(str(ROOT / "AI智慧讀書規劃系統_期末專案簡報.pdf"),
                  pagesize=(W, H))
c.setTitle("AI 智慧讀書規劃與學習進度追蹤系統")

# ---------- text helpers ----------
def wrap(text, font, size, max_w):
    """Greedy wrap for CJK + latin mixed text (latin words stay intact)."""
    import re
    lines, cur = [], ""
    for tok in re.findall(r"[A-Za-z0-9][A-Za-z0-9_.\-+]*|\s+|.", text, re.S):
        if tok == "\n":
            lines.append(cur); cur = ""; continue
        if pdfmetrics.stringWidth(cur + tok, font, size) > max_w and cur.strip():
            lines.append(cur.rstrip()); cur = tok.lstrip()
        else:
            cur += tok
    if cur.strip():
        lines.append(cur.rstrip())
    return lines

def text(x, y, s, font=REG, size=15, color=INK, leading=None, max_w=None, align="left"):
    """Draw (possibly wrapped) text with top at y. Returns y below block."""
    leading = leading or size * 1.55
    lines = wrap(s, font, size, max_w) if max_w else s.split("\n")
    c.setFont(font, size); c.setFillColor(color)
    for ln in lines:
        if align == "center":
            c.drawCentredString(x, y - size, ln)
        elif align == "right":
            c.drawRightString(x, y - size, ln)
        else:
            c.drawString(x, y - size, ln)
        y -= leading
    return y

def bullets(x, y, items, max_w, size=15.5, gap=10, color=INK, dot=TEAL):
    for it in items:
        head, _, rest = it.partition("：")
        c.setFillColor(dot); c.circle(x + 4, y - size + 5, 3.2, stroke=0, fill=1)
        if rest:
            y = text(x + 18, y, head + "：", BOLD, size, NAVY2, max_w=max_w - 18)
            y = text(x + 18, y + 2, rest, REG, size, color, max_w=max_w - 18)
        else:
            y = text(x + 18, y, it, REG, size, color, max_w=max_w - 18)
        y -= gap
    return y

def rrect(x, y, w, h, r=12, fill=CARD, stroke=LINE, sw=1):
    c.setFillColor(fill)
    if stroke:
        c.setStrokeColor(stroke); c.setLineWidth(sw)
        c.roundRect(x, y, w, h, r, stroke=1, fill=1)
    else:
        c.roundRect(x, y, w, h, r, stroke=0, fill=1)

def header(num, kicker, title):
    """Standard content-slide chrome."""
    c.setFillColor(BG); c.rect(0, 0, W, H, stroke=0, fill=1)
    c.setFillColor(NAVY); c.rect(0, H - 8, W, 8, stroke=0, fill=1)
    c.setFillColor(TEAL); c.rect(0, H - 8, 220, 8, stroke=0, fill=1)
    text(56, H - 34, kicker, BOLD, 12.5, TEAL_D)
    text(56, H - 58, title, BOLD, 29, NAVY)
    c.setStrokeColor(ACCENT); c.setLineWidth(3)
    c.line(58, H - 108, 118, H - 108)
    # footer
    text(56, 40, "AI 智慧讀書規劃與學習進度追蹤系統", REG, 10.5, MUTED)
    text(W - 56, 40, f"{num} / {TOTAL}", REG, 10.5, MUTED, align="right")

def shot(name, x, y_top, max_w, max_h, caption):
    """Screenshot in a framed card with caption. y_top = top of card."""
    p = ROOT / "screenshots" / name
    iw, ih = PILImage.open(p).size
    scale = min((max_w - 16) / iw, (max_h - 44) / ih)
    dw, dh = iw * scale, ih * scale
    card_w, card_h = dw + 16, dh + 44
    cx = x + (max_w - card_w) / 2
    y_top -= (max_h - card_h) / 2  # vertically centre card in its area
    # shadow + card
    c.setFillColor(colors.HexColor("#D9E4EC"))
    c.roundRect(cx + 4, y_top - card_h - 4, card_w, card_h, 12, stroke=0, fill=1)
    rrect(cx, y_top - card_h, card_w, card_h, 12)
    c.saveState()
    clip = c.beginPath(); clip.roundRect(cx + 8, y_top - 8 - dh, dw, dh, 8)
    c.clipPath(clip, stroke=0, fill=0)
    c.drawImage(ImageReader(str(p)), cx + 8, y_top - 8 - dh, dw, dh)
    c.restoreState()
    text(cx + card_w / 2, y_top - card_h + 30, caption, REG, 11.5, MUTED, align="center")
    return y_top - card_h

def chip(x, y, label, fill=LIGHT_TEAL, color=TEAL_D, size=12.5):
    w = pdfmetrics.stringWidth(label, BOLD, size) + 26
    rrect(x, y - 26, w, 26, 13, fill=fill, stroke=None)
    text(x + w / 2, y - 3, label, BOLD, size, color, align="center")
    return x + w + 10

def arrow(x1, y, x2, color=TEAL):
    c.setStrokeColor(color); c.setFillColor(color); c.setLineWidth(2.4)
    c.line(x1, y, x2 - 8, y)
    p = c.beginPath(); p.moveTo(x2, y); p.lineTo(x2 - 10, y + 5); p.lineTo(x2 - 10, y - 5)
    p.close(); c.drawPath(p, stroke=0, fill=1)

# ================= 1 · Cover =================
c.setFillColor(NAVY); c.rect(0, 0, W, H, stroke=0, fill=1)
# decorative shapes
c.setFillColor(NAVY2); c.circle(W - 60, H - 40, 260, stroke=0, fill=1)
c.setFillColor(colors.HexColor("#0E3A5D")); c.circle(W - 60, H - 40, 185, stroke=0, fill=1)
c.setStrokeColor(TEAL); c.setLineWidth(2)
c.circle(W - 60, H - 40, 222, stroke=1, fill=0)
c.setFillColor(TEAL); c.rect(0, 0, W, 10, stroke=0, fill=1)
c.setFillColor(ACCENT); c.rect(0, 0, 300, 10, stroke=0, fill=1)

x = chip(64, H - 64, "期末專案簡報", fill=TEAL, color=colors.white)
chip(x, H - 64, "Planning Agent × Gradio", fill=NAVY2, color=colors.HexColor("#BFE3E2"))
text(64, H - 108, "AI 智慧讀書規劃與", BOLD, 44, colors.white)
text(64, H - 164, "學習進度追蹤系統", BOLD, 44, colors.white)
c.setStrokeColor(ACCENT); c.setLineWidth(4); c.line(66, H - 228, 150, H - 228)
text(64, H - 252, "輸入考試資訊，自動拆解任務、排定每日計畫；\n進度落後時，依剩餘時間動態重新分配——而不是把任務往後延。",
     REG, 16, colors.HexColor("#C7D8E8"), leading=26)

# link cards (assignment requirement: on page 1)
def link_card(y, label, url):
    rrect(64, y - 62, 560, 62, 12, fill=colors.HexColor("#102F52"),
          stroke=colors.HexColor("#2A5A86"), sw=1.2)
    c.setFillColor(ACCENT); c.circle(92, y - 31, 7, stroke=0, fill=1)
    text(112, y - 12, label, BOLD, 13, colors.HexColor("#9FD8D7"))
    text(112, y - 36, url, REG, 14.5, colors.white, max_w=495)

link_card(H - 330, "▶  YouTube Demo 影片連結（3 分鐘內）", links["youtube"])
link_card(H - 406, "→  可執行 Demo 連結", links["demo"])
text(W - 56, 40, f"1 / {TOTAL}", REG, 10.5, colors.HexColor("#7E97B0"), align="right")
c.showPage()

# ================= 2 · Model & tech =================
header(2, "一、使用的模型與技術", "LLM 拆任務，演算法保排程")
cards = [
    ("大型語言模型", "透過 AISuite 統一介面呼叫 Groq API（預設 llama-3.3-70b-versatile，可由環境變數更換），負責 Planning Agent 第一階段的任務拆解。"),
    ("兩階段 Planning", "第一階段由 LLM（或規則式規劃器）把科目拆成小任務；第二階段用確定性排程演算法依剩餘天數與每日時數產生時間表，保證不超載。"),
    ("介面與資料", "Gradio 網頁介面；SQLite 儲存計畫與完成紀錄（可匯出 JSON）；Pandas 統計、Matplotlib 圖表。"),
    ("備援設計", "未設定 GROQ_API_KEY 時自動切換規則式規劃，系統仍可完整運作與展示，介面清楚標示目前模式。"),
]
pos = [(56, 408), (492, 408), (56, 238), (492, 238)]
for (t, body), (cx, cy) in zip(cards, pos):
    rrect(cx, cy - 150, 412, 150, 14)
    c.setFillColor(TEAL); c.roundRect(cx, cy - 150, 7, 150, 3, stroke=0, fill=1)
    text(cx + 28, cy - 18, t, BOLD, 18, NAVY)
    text(cx + 28, cy - 52, body, REG, 14.5, INK, leading=23, max_w=360)
c.showPage()

# ================= 3 · Goal =================
header(3, "二、專案目的", "計畫跟不上進度，才是真正的問題")
problems = [("時間不會分配", "科目多、時間有限，不知道每天該讀什麼、讀多久。"),
            ("進度看不見", "讀到哪裡、哪一科落後，只能憑感覺。"),
            ("落後就放棄", "原訂計畫沒完成後不知如何調整，計畫直接失效。")]
for i, (t, body) in enumerate(problems):
    cx = 56 + i * 296
    rrect(cx, 300, 272, 118, 14)
    text(cx + 24, 396, f"0{i+1}", BOLD, 22, ACCENT)
    text(cx + 24, 362, t, BOLD, 18, NAVY)
    text(cx + 24, 330, body, REG, 14, MUTED, leading=21, max_w=224)
rrect(56, 96, 848, 168, 14, fill=NAVY, stroke=None)
text(88, 240, "本專案的解法", BOLD, 19, colors.white)
text(88, 206, "使用者輸入考試科目、考試日期、每日可讀書時間與較不熟悉的單元，系統自動產生讀書計畫、追蹤完成進度，"
              "並在未完成時依剩餘時間重新分配任務。目標使用者：同時準備多科考試、需要把有限時間優先分配到弱項上的學生。",
     REG, 15.5, colors.HexColor("#D6E4F0"), leading=26, max_w=784)
c.showPage()

# ================= 4 · Architecture / flow =================
header(4, "系統運作方式", "兩階段 Planning + 回饋迴圈")
steps = [("輸入需求", "科目與單元\n考試日期 · 每日時數\n弱項單元", NAVY2),
         ("第一階段：拆解", "LLM / 規則式規劃\n拆成小任務\n弱項自動加練", TEAL_D),
         ("使用者調整", "直接編輯任務文字\n刪減 · 改時數\n保留人的判斷", TEAL_D),
         ("第二階段：排程", "確定性演算法\n科目交錯 · 不超載\n溢出明確警告", NAVY2),
         ("追蹤與重排", "勾選完成 → SQLite\n未完成動態重排\n完成率統計", TEAL_D)]
bw, gap, y0 = 152, 22, 300
for i, (t, body, col) in enumerate(steps):
    cx = 56 + i * (bw + gap)
    rrect(cx, y0, bw, 128, 14, fill=col, stroke=None)
    text(cx + bw / 2, y0 + 104, t, BOLD, 15.5, colors.white, align="center")
    text(cx + bw / 2, y0 + 72, body, REG, 12.5, colors.HexColor("#D9EAF2"),
         leading=20, align="center")
    if i < len(steps) - 1:
        arrow(cx + bw + 3, y0 + 64, cx + bw + gap - 3)
# feedback loop
c.setStrokeColor(ACCENT); c.setLineWidth(2.4)
fx1, fx2, fy = 56 + 4 * (bw + gap) + bw / 2, 56 + 1.5 * (bw + gap), y0 - 46
c.line(fx1, y0 - 6, fx1, fy); c.line(fx1, fy, fx2, fy)
p = c.beginPath(); p.moveTo(fx2, y0 - 8); p.lineTo(fx2 - 6, y0 - 20); p.lineTo(fx2 + 6, y0 - 20)
p.close(); c.setFillColor(ACCENT); c.drawPath(p, stroke=0, fill=1)
c.line(fx2, fy, fx2, y0 - 18)
text((fx1 + fx2) / 2, fy - 8, "完成回饋 → 重新規劃（回饋迴圈）", BOLD, 13.5,
     colors.HexColor("#B45309"), align="center")
bullets(56, 196, [
    "為什麼拆兩階段：LLM 擅長理解科目內容、拆任務；但時數加總與日期安排交給確定性演算法，才保證每日不超載、結果可驗證。",
    "資料以 SQLite 為唯一來源：進度、重排、統計都由同一份資料計算，避免不一致。",
], max_w=848, size=15)
c.showPage()

# ================= 5-9 · Highlights =================
def highlight(num, kicker, title, items, img_name, caption, note=None):
    header(num, kicker, title)
    bullets(56, 400, items, max_w=330, size=15)
    if note:
        rrect(56, 84, 330, 92, 12, fill=LIGHT_TEAL, stroke=None)
        text(76, 156, note, REG, 13.5, TEAL_D, leading=21, max_w=292)
    shot(img_name, 412, 424, 492, 344, caption)
    c.showPage()

highlight(5, "三、專案重點（1）", "輸入與兩階段規劃", [
    "範例輸入：3 科（微積分、英文、資料結構）、考試在 14 天後、每日 3 小時、弱項為積分與文法。",
    "按下「產生讀書計畫」：右側出現第一階段任務拆解與第二階段每日時間表。",
    "弱項自動加練：積分、文法各多出加強任務，時間優先分配到不熟悉的單元。",
], "02_generated_plan.png", "圖 1：輸入考試資訊後產生的規劃與時間表（實際執行畫面）",
    note="範例結果：共 33 項任務、42.0 小時，排入 14 天 × 每日 3 小時。")

highlight(6, "三、專案重點（2）", "引導與調整過程", [
    "不是黑箱：第一階段規劃可直接編輯（科目 | 任務 | 時數），刪減不適合的任務、調整時數。",
    "按「依修改內容重新產生時間表」即重新排程，保留使用者的判斷。",
    "排程交錯安排不同科目避免單科疲勞；任務超過當日容量自動拆分。",
    "總時數超過可用時間時明確警告排不進去的項數，提示增加時數或刪減內容。",
], "03_timetable.png", "圖 2：每日讀書時間表（科目交錯、每日不超過 3 小時）")

highlight(7, "三、專案重點（3）", "學習進度追蹤", [
    "勾選已完成的任務並儲存，紀錄寫入 SQLite，下次開啟仍保留。",
    "可一鍵匯出 JSON 備份計畫與進度。",
    "範例中完成 8 / 33 項（24%），進度一目了然。",
], "04_progress_tracking.png", "圖 3：勾選完成任務並儲存進度",
    note="進度是後續「動態重新排程」與「完成率統計」的資料來源。")

highlight(8, "三、專案重點（4）", "動態重新排程", [
    "任務未完成時按「動態重新排程」：已完成保留，未完成依剩餘天數與每日時數重新分配。",
    "扣除今天已完成的時數，重新平衡後續每天的負荷。",
    "與單純延後不同：不是把任務整包往後推，而是重新計算每天該讀什麼。",
    "顯示排程前後對照表，調整結果透明可檢查。",
], "05_reschedule.png", "圖 4：重新排程前後對照（左：原計畫；右：重新分配後）")

highlight(9, "三、專案重點（5）", "學習狀況分析", [
    "以 Pandas 統計各科目總任務、已完成與完成率。",
    "長條圖呈現各科進度，一眼看出哪一科落後、需要加強。",
    "統計一律由 SQLite 內容計算，與實際勾選進度一致。",
], "06_stats.png", "圖 5：各科目完成率統計表與圖表",
    note="範例：微積分 21%、英文 21%、資料結構 20%，三科進度接近。")

# ================= 10 · Final results =================
header(10, "四、專案最終成果", "四項核心功能，完整可執行")
metrics = [("4", "核心功能完成\n規劃 · 追蹤 · 重排 · 統計"),
           ("2", "種規劃模式\nLLM / 規則式備援"),
           ("7", "項自動化測試\n全數通過"),
           ("33", "項範例任務\n42 小時排入 14 天")]
for i, (big, label) in enumerate(metrics):
    cx = 56 + i * 218
    rrect(cx, 316, 194, 112, 14)
    text(cx + 97, 404, big, BOLD, 40, TEAL_D, align="center")
    text(cx + 97, 356, label, REG, 13, MUTED, leading=19, align="center")
bullets(56, 272, [
    "完整可執行的 Gradio 網頁系統：自動規劃、進度追蹤、動態重新排程、完成率統計皆完成並可正常運作。",
    "兩種模式：設定 GROQ_API_KEY 時以 LLM 拆解任務；無金鑰時規則式規劃完整備援，Demo 不受網路與金鑰影響。",
    "資料持久化：SQLite 儲存 + JSON 匯出；正確性以自動化測試驗證（排程容量、溢出警告、重排、持久化、統計）。",
    "執行方式：本機 python app.py；SHARE=1 產生 Gradio 分享連結；亦可部署至 Hugging Face Spaces（附說明）。",
], max_w=848, size=15)
c.showPage()

# ================= 11 · Reflection =================
header(11, "五、專案反思", "動機、問題與取捨")
cols = [
    ("設計動機", "讀書計畫最常失敗的原因不是沒計畫，而是計畫跟不上實際進度。因此把「未完成後如何重新分配」做成核心功能，而不只是產生一張時間表。"),
    ("遇到的問題與解法", "LLM 任務時數可能超過可用時間 → 第二階段用確定性排程保證不超載、溢出警告。\n\n沒有 API 金鑰無法展示 → 規則式規劃器備援，介面標示模式。\n\n跨日拆分與統計一致性 → SQLite 為唯一資料來源，自動化測試驗證。"),
    ("取捨、限制與未來", "取捨：貪婪排程換取速度與可解釋性；規則式拆解較制式，LLM 模式較貼近科目內容。\n\n限制：單一使用者、無帳號；未考慮固定行程；完成率以任務數計。\n\n未來：行事曆整合與提醒、依歷史速度個人化估時、時數加權完成率、多使用者同步。"),
]
for i, (t, body) in enumerate(cols):
    cx = 56 + i * 296
    rrect(cx, 84, 272, 340, 14)
    c.setFillColor(TEAL if i != 1 else ACCENT)
    c.roundRect(cx, 410, 272, 14, 6, stroke=0, fill=1)
    text(cx + 24, 396, t, BOLD, 17, NAVY)
    text(cx + 24, 362, body, REG, 13.5, INK, leading=21.5, max_w=224)
c.showPage()

# ================= 12 · AI disclosure + closing =================
header(12, "六、生成式 AI 使用說明", "AI 協助，作者檢視理解")
bullets(56, 400, [
    "本專案使用生成式 AI 協助程式開發與文件整理，作者已檢視、測試並理解其內容，能說明系統的設計與運作方式。",
    "右圖為使用範例：Prompt 與生成結果摘要。",
], max_w=330, size=15)
rrect(56, 120, 330, 128, 14, fill=NAVY, stroke=None)
text(80, 224, "謝謝觀看", BOLD, 24, colors.white)
text(80, 190, "歡迎提問與指教。", REG, 15, colors.HexColor("#C7D8E8"))
shot("07_ai_disclosure.png", 412, 424, 492, 344,
     "圖 6：生成式 AI 協助範例（Prompt 與結果摘要）")
c.showPage()

c.save()
print("built", ROOT / "AI智慧讀書規劃系統_期末專案簡報.pdf")
