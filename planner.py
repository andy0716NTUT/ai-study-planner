"""Core logic: two-stage planning, scheduling, rescheduling, SQLite persistence.

Stage 1 (task breakdown) can use an LLM via AISuite + Groq when
GROQ_API_KEY is set; otherwise a deterministic rule-based planner is used.
Stage 2 (daily timetable) is always deterministic so capacity constraints
(daily hours, remaining days) are guaranteed.
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
from dataclasses import dataclass, asdict
from datetime import date, timedelta
from pathlib import Path

try:
    from dotenv import dotenv_values
except ImportError:  # The rule-based web app also runs without dependencies.
    dotenv_values = None


def _groq_setting(name: str) -> str | None:
    if name in os.environ:
        return os.environ[name]
    if dotenv_values is not None:
        return dotenv_values(Path(__file__).with_name(".env"), encoding="utf-8-sig").get(name)
    return None


DB_PATH = Path(os.environ.get("STUDY_PLANNER_DB", Path(__file__).parent / "study_planner.db"))
GROQ_MODEL = _groq_setting("GROQ_MODEL") or "groq:llama-3.3-70b-versatile"


def _resolve_groq_key() -> None:
    """Accept the key under GROQ_API_KEY or the Colab Secret name 'Groq'."""
    if os.environ.get("GROQ_API_KEY"):
        return
    key = os.environ.get("Groq") or _groq_setting("GROQ_API_KEY")
    if not key:
        try:
            from google.colab import userdata  # only available in Colab
            key = userdata.get("Groq") or userdata.get("GROQ_API_KEY")
        except Exception:
            key = None
    if key:
        os.environ["GROQ_API_KEY"] = key


_resolve_groq_key()

# Generic study-task templates per subject (rule-based stage 1).
TASK_TEMPLATES = [
    ("整理{unit}重點筆記", 1.0),
    ("研讀{unit}教材與範例", 1.5),
    ("練習{unit}習題", 1.5),
    ("訂正{unit}錯題並複習", 1.0),
]
WEAK_EXTRA = [("加強{unit}觀念釐清（弱項）", 1.5), ("{unit}弱項專項練習（弱項）", 1.5)]


@dataclass
class Task:
    subject: str
    title: str
    hours: float
    scheduled_date: str = ""   # ISO date
    done: bool = False
    id: int | None = None


def llm_available() -> bool:
    _resolve_groq_key()
    return bool(os.environ.get("GROQ_API_KEY"))


def mode_label() -> str:
    if llm_available():
        return f"🤖 LLM 模式（AISuite + Groq：{GROQ_MODEL}）"
    return "📐 規則式模式（未設定 GROQ_API_KEY，使用內建規則規劃；功能完整可用）"


# ---------------------------------------------------------------- stage 1
def parse_subjects(text: str) -> list[tuple[str, list[str]]]:
    """Parse lines like '微積分: 極限, 微分, 積分' or just '英文'."""
    out = []
    for line in text.strip().splitlines():
        line = line.strip()
        if not line:
            continue
        m = re.split(r"[:：]", line, maxsplit=1)
        subject = m[0].strip()
        units = []
        if len(m) == 2:
            units = [u.strip() for u in re.split(r"[,，、;；]", m[1]) if u.strip()]
        out.append((subject, units or ["第1單元", "第2單元", "第3單元"]))
    return out


def rule_based_breakdown(subjects_text: str, weak_text: str) -> list[Task]:
    weak = {w.strip() for w in re.split(r"[,，、;；\n]", weak_text or "") if w.strip()}
    tasks: list[Task] = []
    for subject, units in parse_subjects(subjects_text):
        for unit in units:
            for tmpl, hrs in TASK_TEMPLATES:
                tasks.append(Task(subject, tmpl.format(unit=unit), hrs))
            if unit in weak or subject in weak:
                for tmpl, hrs in WEAK_EXTRA:
                    tasks.append(Task(subject, tmpl.format(unit=unit), hrs))
        tasks.append(Task(subject, f"{subject}模擬測驗與總複習", 2.0))
    return tasks


def llm_breakdown(subjects_text: str, weak_text: str, exam_date: str,
                  daily_hours: float) -> list[Task]:
    """Stage 1 via AISuite -> Groq. Raises on any failure (caller falls back)."""
    import aisuite as ai  # installed dependency

    client = ai.Client()
    prompt = (
        "你是讀書規劃 Agent。請把下列考試科目拆解成小的學習任務。\n"
        f"科目與單元：\n{subjects_text}\n較不熟悉的單元：{weak_text or '無'}\n"
        f"考試日期：{exam_date}，每日可讀書 {daily_hours} 小時。\n"
        "弱項單元請多安排任務。每個任務 0.5–2 小時。\n"
        "只輸出 JSON 陣列，不要其他文字，格式："
        '[{"subject":"科目","title":"任務名稱","hours":1.5}]'
    )
    resp = client.chat.completions.create(
        model=GROQ_MODEL,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.3,
    )
    content = resp.choices[0].message.content
    match = re.search(r"\[.*\]", content, re.S)
    data = json.loads(match.group(0))
    return [Task(str(d["subject"]), str(d["title"]), float(d["hours"])) for d in data]


def stage1_breakdown(subjects_text, weak_text, exam_date, daily_hours):
    """Returns (tasks, mode_used). Falls back to rule-based on LLM failure."""
    if llm_available():
        try:
            tasks = llm_breakdown(subjects_text, weak_text, exam_date, daily_hours)
            if tasks:
                return tasks, "llm"
        except Exception:
            pass
    return rule_based_breakdown(subjects_text, weak_text), "rule"


def tasks_to_text(tasks: list[Task]) -> str:
    return "\n".join(f"{t.subject} | {t.title} | {t.hours}" for t in tasks)


def tasks_from_text(text: str) -> list[Task]:
    tasks = []
    for line in (text or "").strip().splitlines():
        parts = [p.strip() for p in line.split("|")]
        if len(parts) == 3 and parts[0] and parts[1]:
            try:
                tasks.append(Task(parts[0], parts[1], float(parts[2])))
            except ValueError:
                continue
    return tasks


# ---------------------------------------------------------------- stage 2
def schedule_tasks(tasks: list[Task], start: date, exam: date,
                   daily_hours: float, first_day_capacity: float | None = None) -> tuple[list[Task], list[Task]]:
    """Greedy capacity-aware scheduling, interleaving subjects round-robin.

    Returns (scheduled, overflow). Tasks are split across days when a single
    task exceeds the day's remaining capacity, so daily hours are never
    exceeded. The day before the exam is reserved for light review if
    capacity allows (tasks simply fill earlier days first).
    """
    days = []
    d = start
    while d < exam:
        days.append(d)
        d += timedelta(days=1)
    if not days:
        days = [start]
    # Round-robin interleave by subject to avoid same-subject marathons.
    by_subject: dict[str, list[Task]] = {}
    for t in tasks:
        by_subject.setdefault(t.subject, []).append(t)
    queue: list[Task] = []
    while any(by_subject.values()):
        for s in list(by_subject):
            if by_subject[s]:
                queue.append(by_subject[s].pop(0))

    scheduled: list[Task] = []
    day_idx = 0
    remaining_today = daily_hours if first_day_capacity is None else first_day_capacity
    if remaining_today <= 1e-9:
        day_idx += 1
        remaining_today = daily_hours
    for qi, t in enumerate(queue):
        hours_left = t.hours
        part = 1
        while hours_left > 1e-9:
            if day_idx >= len(days):
                scheduled_overflow = Task(t.subject, t.title, round(hours_left, 2))
                return scheduled, [scheduled_overflow] + [
                    Task(q.subject, q.title, q.hours) for q in queue[qi + 1:]]
            take = min(hours_left, remaining_today)
            title = t.title if hours_left == t.hours and take == t.hours else \
                f"{t.title}（第{part}部分）"
            scheduled.append(Task(t.subject, title, round(take, 2),
                                  days[day_idx].isoformat()))
            hours_left = round(hours_left - take, 2)
            remaining_today = round(remaining_today - take, 2)
            part += 1
            if remaining_today <= 1e-9:
                day_idx += 1
                remaining_today = daily_hours
    return scheduled, []


def reschedule(tasks: list[Task], today: date, exam: date,
               daily_hours: float) -> tuple[list[Task], list[Task]]:
    """Redistribute all unfinished tasks over remaining days by capacity.

    Done tasks keep their dates; unfinished tasks (including overdue ones)
    are re-planned from today. This is a redistribution, not a blanket push.
    """
    done = [t for t in tasks if t.done]
    pending = [Task(t.subject, t.title, t.hours) for t in tasks if not t.done]
    done_today = sum(t.hours for t in done if t.scheduled_date == today.isoformat())
    scheduled, overflow = schedule_tasks(
        pending, today, exam, daily_hours,
        first_day_capacity=max(daily_hours - done_today, 0.0))
    return done + scheduled, overflow


# ---------------------------------------------------------------- storage
def _conn(db_path=DB_PATH):
    conn = sqlite3.connect(str(db_path))
    conn.execute(
        "CREATE TABLE IF NOT EXISTS tasks ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, subject TEXT, title TEXT,"
        " hours REAL, scheduled_date TEXT, done INTEGER)")
    return conn


def save_tasks(tasks: list[Task], db_path=DB_PATH) -> list[Task]:
    with _conn(db_path) as conn:
        conn.execute("DELETE FROM tasks")
        for t in tasks:
            cur = conn.execute(
                "INSERT INTO tasks(subject,title,hours,scheduled_date,done)"
                " VALUES(?,?,?,?,?)",
                (t.subject, t.title, t.hours, t.scheduled_date, int(t.done)))
            t.id = cur.lastrowid
    return tasks


def load_tasks(db_path=DB_PATH) -> list[Task]:
    with _conn(db_path) as conn:
        rows = conn.execute(
            "SELECT id,subject,title,hours,scheduled_date,done FROM tasks"
            " ORDER BY scheduled_date,id").fetchall()
    return [Task(r[1], r[2], r[3], r[4], bool(r[5]), r[0]) for r in rows]


def set_done(task_id: int, done: bool, db_path=DB_PATH) -> None:
    with _conn(db_path) as conn:
        conn.execute("UPDATE tasks SET done=? WHERE id=?", (int(done), task_id))


def export_json(db_path=DB_PATH) -> str:
    return json.dumps([asdict(t) for t in load_tasks(db_path)],
                      ensure_ascii=False, indent=2)


def completion_stats(tasks: list[Task]):
    """Per-subject completion using pandas. Returns DataFrame."""
    import pandas as pd
    if not tasks:
        return pd.DataFrame(columns=["科目", "總任務", "已完成", "完成率%"])
    df = pd.DataFrame([asdict(t) for t in tasks])
    g = df.groupby("subject").agg(總任務=("done", "size"),
                                   已完成=("done", "sum")).reset_index()
    g["完成率%"] = (g["已完成"] / g["總任務"] * 100).round(1)
    return g.rename(columns={"subject": "科目"})


# ---------------------------------------------------------------- learning resources
import hashlib
from datetime import datetime, timezone

# 從任務標題反推單元名稱（規則式任務模板 / 弱項模板）
_UNIT_PATTERNS = [
    r"^整理(.+?)重點筆記", r"^研讀(.+?)教材與範例", r"^練習(.+?)習題",
    r"^訂正(.+?)錯題並複習", r"^加強(.+?)觀念釐清", r"^(.+?)弱項專項練習",
    r"^(.+?)模擬測驗與總複習",
]


def extract_unit(subject: str, title: str) -> str:
    t = re.sub(r"（第\d+部分）$", "", title or "").strip()
    for pat in _UNIT_PATTERNS:
        m = re.match(pat, t)
        if m:
            unit = m.group(1).strip()
            return subject if unit == subject else unit
    return t or subject


def rule_based_learning(subject: str, title: str) -> dict:
    """範本式學習指引（無 LLM 時使用）：依單元產生學習流程、自我檢核與練習方向。"""
    unit = extract_unit(subject, title)
    topic = f"{subject}「{unit}」" if unit != subject else subject
    return {
        "unit": unit,
        "summary": [
            f"先用 10 分鐘瀏覽教材中{topic}的章節標題與圖表，寫下你預測的 3 個核心概念。",
            f"逐段研讀定義與定理：每個新名詞用自己的話寫一句解釋，並各舉一個例子。",
            f"整理公式／規則清單，標註每個公式的適用條件與常見誤用情境。",
            f"對照課本範例遮住解答重做一次，卡住的步驟就是你的弱點，記錄下來。",
            f"最後用 5 分鐘口頭講解{topic}給假想同學聽，講不順的地方回頭補強。",
        ],
        "example": {
            "question": f"範例講解流程：挑教材中{topic}的第一道範例題，先只看題目自己列出已知條件與目標。",
            "solution": "步驟一：辨認題型與對應觀念；步驟二：寫出要用的定義／公式與適用條件；"
                        "步驟三：逐步代入計算或推理，每一步寫明理由；步驟四：檢查答案合理性"
                        "（單位、範圍、特殊情況）；步驟五：把這題的關鍵想法濃縮成一句話筆記。",
        },
        "exercises": [
            {"question": f"自我檢核 1：不用看書，寫出{topic}最重要的 3 個定義或規則，並各舉一例。",
             "hint": "想不起來就回教材找關鍵字，再用自己的話改寫。",
             "answer": "參考方向：能正確寫出定義、適用條件與一個具體例子，即表示觀念建立完成；"
                       "若只能背誦原文，代表還沒理解，請再做一次範例遮答重做。"},
            {"question": f"自我檢核 2：從習題中挑 3 題{topic}不同題型的題目限時作答，記錄每題卡住的位置。",
             "hint": "先判斷題型再動筆；卡超過 3 分鐘就先看提示或範例的對應步驟。",
             "answer": "參考方向：對照課本／解答訂正，把錯誤分類為觀念不清、計算失誤、條件看錯三類，"
                       "觀念不清的題目隔天再重做一次。"},
            {"question": f"自我檢核 3：設計一個{topic}的「陷阱題」——表面像某題型、實際條件不同，並寫出破解關鍵。",
             "hint": "從公式的適用條件下手，改變一個前提條件看看結論如何改變。",
             "answer": "參考方向：能指出條件改變後哪個步驟失效、應改用什麼方法，就代表你掌握了這個單元的邊界。"},
        ],
        "keywords": [subject, unit, f"{unit} 定義", f"{unit} 範例", f"{unit} 常見錯誤", f"{unit} 練習題"],
    }


def llm_learning(subject: str, title: str) -> dict:
    """用 Groq（AISuite）生成完整學習資源。失敗時拋例外，由 caller fallback。"""
    import aisuite as ai

    unit = extract_unit(subject, title)
    client = ai.Client()
    prompt = (
        "你是專業家教。請為下列學習任務製作完整學習資源，內容要具體、可直接學習，不要空泛口號。\n"
        f"科目：{subject}\n單元：{unit}\n任務：{title}\n"
        "請用繁體中文，只輸出 JSON 物件，不要其他文字，格式：\n"
        '{"summary":["重點整理條列，5-8 點，含關鍵定義/公式/觀念"],'
        '"example":{"question":"一道代表性例題","solution":"逐步講解，寫明每步理由"},'
        '"exercises":[{"question":"練習題","hint":"提示","answer":"完整解答與解析"}],'
        '"keywords":["延伸學習關鍵字 5-8 個"]}\n'
        "exercises 請給 3 題，難度由易到難。"
    )
    resp = client.chat.completions.create(
        model=GROQ_MODEL,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.4,
    )
    content = resp.choices[0].message.content
    match = re.search(r"\{.*\}", content, re.S)
    data = json.loads(match.group(0))
    # 基本驗證與正規化
    summary = [str(s) for s in data.get("summary", []) if str(s).strip()]
    example = data.get("example") or {}
    exercises = []
    for e in data.get("exercises", []):
        if isinstance(e, dict) and e.get("question"):
            exercises.append({"question": str(e["question"]),
                              "hint": str(e.get("hint", "")),
                              "answer": str(e.get("answer", ""))})
    keywords = [str(k) for k in data.get("keywords", []) if str(k).strip()]
    if not summary or not example.get("question") or not exercises:
        raise ValueError("LLM 學習資源格式不完整")
    return {"unit": unit, "summary": summary,
            "example": {"question": str(example["question"]),
                        "solution": str(example.get("solution", ""))},
            "exercises": exercises, "keywords": keywords}


def _learning_conn(db_path=DB_PATH):
    conn = _conn(db_path)
    conn.execute(
        "CREATE TABLE IF NOT EXISTS learning_cache ("
        "cache_key TEXT PRIMARY KEY, subject TEXT, unit TEXT, title TEXT,"
        " mode TEXT, content_json TEXT, created_at TEXT)")
    return conn


def get_learning(subject: str, title: str, force: bool = False,
                 db_path=DB_PATH) -> dict:
    """取得任務學習資源：先查 SQLite 快取，沒有才生成（LLM 優先，失敗 fallback 規則式）。

    回傳 {subject, title, unit, mode: llm|rule, cached: bool, content: {...}}
    若快取是規則式、現在有 LLM 可用，會自動升級重新生成。
    """
    key = hashlib.sha256(f"{subject}|{title}".encode("utf-8")).hexdigest()
    if not force:
        with _learning_conn(db_path) as conn:
            row = conn.execute(
                "SELECT mode, content_json FROM learning_cache WHERE cache_key=?",
                (key,)).fetchone()
        if row and (row[0] == "llm" or not llm_available()):
            content = json.loads(row[1])
            return {"subject": subject, "title": title,
                    "unit": content.get("unit", extract_unit(subject, title)),
                    "mode": row[0], "cached": True, "content": content}
    mode, content = "rule", None
    if llm_available():
        try:
            content = llm_learning(subject, title)
            mode = "llm"
        except Exception:
            content = None
    if content is None:
        content = rule_based_learning(subject, title)
        mode = "rule"
    with _learning_conn(db_path) as conn:
        conn.execute(
            "INSERT OR REPLACE INTO learning_cache"
            "(cache_key,subject,unit,title,mode,content_json,created_at)"
            " VALUES(?,?,?,?,?,?,?)",
            (key, subject, content["unit"], title, mode,
             json.dumps(content, ensure_ascii=False),
             datetime.now(timezone.utc).isoformat()))
    return {"subject": subject, "title": title, "unit": content["unit"],
            "mode": mode, "cached": False, "content": content}
