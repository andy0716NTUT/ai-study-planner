"""AI 智慧讀書規劃與學習進度追蹤系統 — 本機客製介面版。

Run:  python app.py            → http://127.0.0.1:7860
      PORT=8000 python app.py  → 自訂埠號

零額外依賴：只用 Python 標準函式庫（http.server）+ planner.py。
設定 GROQ_API_KEY（或 Groq）啟用 LLM 第一階段規劃（需 aisuite）；
未設定時自動使用規則式規劃，功能完整。
"""
import json
import os
from dataclasses import asdict
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import planner

ROOT = Path(__file__).parent
INDEX = ROOT / "static" / "index.html"


def tasks_payload(tasks):
    return [asdict(t) for t in tasks]


def stats_payload(tasks):
    by = {}
    for t in tasks:
        s = by.setdefault(t.subject, {"subject": t.subject, "total": 0, "done": 0})
        s["total"] += 1
        s["done"] += int(t.done)
    for s in by.values():
        s["rate"] = round(s["done"] / s["total"] * 100, 1) if s["total"] else 0
    return list(by.values())


def state_payload(extra=None):
    tasks = planner.load_tasks()
    payload = {
        "mode": planner.mode_label(),
        "llm": planner.llm_available(),
        "tasks": tasks_payload(tasks),
        "stats": stats_payload(tasks),
        "stage1_text": planner.tasks_to_text(
            [planner.Task(t.subject, t.title, t.hours) for t in tasks]),
    }
    if extra:
        payload.update(extra)
    return payload


def parse_exam(body):
    return date.fromisoformat(str(body["exam_date"])[:10])


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        data = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _json(self, payload, code=200):
        self._send(code, json.dumps(payload, ensure_ascii=False))

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            self._send(200, INDEX.read_bytes(), "text/html; charset=utf-8")
        elif self.path == "/api/state":
            self._json(state_payload())
        elif self.path == "/api/export":
            data = planner.export_json().encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Disposition",
                             'attachment; filename="progress_export.json"')
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        else:
            self._send(404, "not found", "text/plain; charset=utf-8")

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(length) or b"{}")
            if self.path == "/api/generate":
                exam = parse_exam(body)
                hours = float(body["daily_hours"])
                tasks, mode = planner.stage1_breakdown(
                    body["subjects"], body.get("weak", ""),
                    exam.isoformat(), hours)
                scheduled, overflow = planner.schedule_tasks(
                    tasks, date.today(), exam, hours)
                planner.save_tasks(scheduled)
                self._json(state_payload({
                    "stage1_text": planner.tasks_to_text(tasks),
                    "used_mode": mode,
                    "overflow": len(overflow),
                    "overflow_hours": round(sum(t.hours for t in overflow), 1),
                    "days_left": max((exam - date.today()).days, 0),
                }))
            elif self.path == "/api/regenerate":
                exam = parse_exam(body)
                hours = float(body["daily_hours"])
                tasks = planner.tasks_from_text(body.get("stage1_text", ""))
                if not tasks:
                    self._json({"error": "第一階段規劃格式不正確（每行：科目 | 任務 | 時數）"}, 400)
                    return
                scheduled, overflow = planner.schedule_tasks(
                    tasks, date.today(), exam, hours)
                planner.save_tasks(scheduled)
                self._json(state_payload({
                    "stage1_text": planner.tasks_to_text(tasks),
                    "overflow": len(overflow),
                    "overflow_hours": round(sum(t.hours for t in overflow), 1),
                    "days_left": max((exam - date.today()).days, 0),
                }))
            elif self.path == "/api/learning":
                subject = str(body.get("subject", "")).strip()
                title = str(body.get("title", "")).strip()
                if not subject or not title:
                    self._json({"error": "缺少科目或任務名稱"}, 400)
                    return
                self._json(planner.get_learning(
                    subject, title, force=bool(body.get("force"))))
            elif self.path == "/api/progress":
                done_ids = {int(i) for i in body.get("done_ids", [])}
                for t in planner.load_tasks():
                    planner.set_done(t.id, t.id in done_ids)
                self._json(state_payload())
            elif self.path == "/api/reschedule":
                exam = parse_exam(body)
                hours = float(body["daily_hours"])
                before = planner.load_tasks()
                after, overflow = planner.reschedule(
                    before, date.today(), exam, hours)
                planner.save_tasks(after)
                self._json(state_payload({
                    "before": tasks_payload(before),
                    "overflow": len(overflow),
                    "overflow_hours": round(sum(t.hours for t in overflow), 1),
                    "days_left": max((exam - date.today()).days, 0),
                }))
            else:
                self._send(404, "not found", "text/plain; charset=utf-8")
        except Exception as e:  # 回報錯誤給前端顯示，不讓伺服器掛掉
            self._json({"error": str(e)}, 500)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "7860"))
    host = os.environ.get("HOST", "127.0.0.1")  # 手機同 Wi-Fi 連入：HOST=0.0.0.0
    print(f"AI 智慧讀書規劃系統啟動：http://{host}:{port}")
    print(planner.mode_label())
    ThreadingHTTPServer((host, port), Handler).serve_forever()
