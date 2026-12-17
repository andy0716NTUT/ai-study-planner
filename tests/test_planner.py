import sys
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
import planner
from planner import Task

SUBJECTS = "微積分: 極限, 微分, 積分\n英文: 閱讀, 文法, 單字\n資料結構: 陣列, 樹, 圖"


def test_rule_breakdown_weak_units_get_extra():
    tasks = planner.rule_based_breakdown(SUBJECTS, "積分, 文法")
    weak_tasks = [t for t in tasks if "弱項" in t.title]
    assert len(weak_tasks) == 4  # 2 weak units x 2 extra tasks
    assert {t.subject for t in tasks} == {"微積分", "英文", "資料結構"}


def test_schedule_respects_daily_capacity_and_exam_date():
    tasks = planner.rule_based_breakdown(SUBJECTS, "積分")
    start, exam = date(2027, 1, 1), date(2027, 1, 15)
    scheduled, overflow = planner.schedule_tasks(tasks, start, exam, 3.0)
    per_day = defaultdict(float)
    for t in scheduled:
        per_day[t.scheduled_date] += t.hours
        assert start.isoformat() <= t.scheduled_date < exam.isoformat()
    assert all(v <= 3.0 + 1e-9 for v in per_day.values())
    # total scheduled hours + overflow hours == original total
    assert abs(sum(t.hours for t in scheduled) + sum(t.hours for t in overflow)
               - sum(t.hours for t in tasks)) < 0.05


def test_schedule_overflow_reported_when_time_insufficient():
    tasks = [Task("A", f"task{i}", 2.0) for i in range(10)]  # 20h
    scheduled, overflow = planner.schedule_tasks(
        tasks, date(2027, 1, 1), date(2027, 1, 3), 3.0)  # capacity 6h
    assert overflow
    assert sum(t.hours for t in scheduled) <= 6.0 + 1e-9


def test_edited_stage1_text_roundtrip():
    tasks = planner.rule_based_breakdown("英文: 文法", "")
    parsed = planner.tasks_from_text(planner.tasks_to_text(tasks))
    assert [(t.subject, t.title, t.hours) for t in parsed] == \
           [(t.subject, t.title, t.hours) for t in tasks]


def test_reschedule_redistributes_not_just_pushes():
    start, exam = date(2027, 1, 1), date(2027, 1, 11)
    tasks = planner.rule_based_breakdown(SUBJECTS, "")
    scheduled, _ = planner.schedule_tasks(tasks, start, exam, 4.0)
    # simulate: first 3 days passed, only 2 tasks done
    for i, t in enumerate(scheduled):
        t.done = i < 2
    today = start + timedelta(days=3)
    after, overflow = planner.reschedule(scheduled, today, exam, 4.0)
    pending = [t for t in after if not t.done]
    assert all(t.scheduled_date >= today.isoformat() for t in pending)
    assert sum(t.done for t in after) == 2  # done tasks preserved
    per_day = defaultdict(float)
    for t in pending:
        per_day[t.scheduled_date] += t.hours
    assert all(v <= 4.0 + 1e-9 for v in per_day.values())


def test_db_persistence_and_json_export(tmp_path):
    db = tmp_path / "test.db"
    tasks = [Task("英文", "文法練習", 1.5, "2027-01-02", False),
             Task("微積分", "積分練習", 2.0, "2027-01-02", True)]
    planner.save_tasks(tasks, db)
    loaded = planner.load_tasks(db)
    assert len(loaded) == 2 and loaded[1].done is True
    planner.set_done(loaded[0].id, True, db)
    assert all(t.done for t in planner.load_tasks(db))
    import json
    data = json.loads(planner.export_json(db))
    assert len(data) == 2 and data[0]["subject"] == "英文"


def test_completion_stats():
    tasks = [Task("英文", "a", 1, done=True), Task("英文", "b", 1),
             Task("微積分", "c", 1, done=True)]
    df = planner.completion_stats(tasks)
    eng = df[df["科目"] == "英文"].iloc[0]
    assert eng["總任務"] == 2 and eng["已完成"] == 1 and eng["完成率%"] == 50.0


def test_learning_resources_rule_mode_and_cache(tmp_path, monkeypatch):
    # Keep the rule-mode test offline even when the local .env contains a key.
    monkeypatch.setattr(planner, "dotenv_values", None)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("Groq", raising=False)
    db = tmp_path / "learn.db"
    r = planner.get_learning("微積分", "整理積分重點筆記", db_path=db)
    assert r["mode"] == "rule" and r["cached"] is False and r["unit"] == "積分"
    c = r["content"]
    assert c["summary"] and c["example"]["question"] and c["example"]["solution"]
    assert len(c["exercises"]) == 3
    assert all(e["question"] and e["answer"] for e in c["exercises"])
    assert c["keywords"]
    r2 = planner.get_learning("微積分", "整理積分重點筆記", db_path=db)
    assert r2["cached"] is True and r2["content"] == c
    assert planner.extract_unit("資料結構", "加強樹觀念釐清（弱項）") == "樹"
