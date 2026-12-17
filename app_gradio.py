"""AI 智慧讀書規劃與學習進度追蹤系統 — Gradio app.

Run:  python app.py            (local)
      SHARE=1 python app.py    (Gradio share link, 72h)
Set GROQ_API_KEY to enable LLM stage-1 planning via AISuite + Groq;
without it the deterministic rule-based planner is used (fully functional).
"""
import os
from datetime import date, timedelta

# Some environments set NO_PROXY with IPv6 literals that httpx (used by
# Gradio) cannot parse; normalize before importing gradio.
for _k in ("NO_PROXY", "no_proxy"):
    if "[" in os.environ.get(_k, ""):
        os.environ[_k] = "localhost,127.0.0.1"

import gradio as gr
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

import planner
from planner import Task

# CJK font for charts if available
for fam in ["Noto Sans CJK TC", "Noto Sans TC", "Microsoft JhengHei", "DejaVu Sans"]:
    try:
        matplotlib.font_manager.findfont(fam, fallback_to_default=False)
        plt.rcParams["font.family"] = fam
        break
    except Exception:
        continue
plt.rcParams["axes.unicode_minus"] = False

SAMPLE_SUBJECTS = "微積分: 微分, 積分\n英文: 閱讀, 文法\n資料結構: 樹, 圖"
SAMPLE_WEAK = "積分, 文法"


def _parse_date(s):
    return date.fromisoformat(str(s)[:10])


def timetable_df(tasks):
    rows = [{"日期": t.scheduled_date, "科目": t.subject, "任務": t.title,
             "時數": t.hours, "完成": "✅" if t.done else "⬜"}
            for t in sorted(tasks, key=lambda x: (x.scheduled_date, x.subject))]
    return pd.DataFrame(rows, columns=["日期", "科目", "任務", "時數", "完成"])


def stats_fig(tasks):
    df = planner.completion_stats(tasks)
    fig, ax = plt.subplots(figsize=(7, 3.6))
    if len(df):
        bars = ax.bar(df["科目"], df["完成率%"], color="#4C78A8")
        ax.set_ylim(0, 100)
        for b, v in zip(bars, df["完成率%"]):
            ax.text(b.get_x() + b.get_width() / 2, v + 2, f"{v:.0f}%",
                    ha="center", fontsize=11)
    ax.set_ylabel("完成率 %")
    ax.set_title("各科目完成率")
    fig.tight_layout()
    return fig


def generate(subjects, exam_date, daily_hours, weak):
    exam = _parse_date(exam_date)
    tasks, mode = planner.stage1_breakdown(subjects, weak, exam.isoformat(),
                                           float(daily_hours))
    scheduled, overflow = planner.schedule_tasks(tasks, date.today(), exam,
                                                 float(daily_hours))
    planner.save_tasks(scheduled)
    total_h = sum(t.hours for t in scheduled)
    days = max((exam - date.today()).days, 0)
    msg = (f"模式：{'LLM（Groq）' if mode == 'llm' else '規則式'}｜"
           f"距離考試 {days} 天｜共 {len(scheduled)} 項任務、{total_h:.1f} 小時")
    if overflow:
        msg += (f"\n⚠️ 時間不足：有 {len(overflow)} 項任務（約 "
                f"{sum(t.hours for t in overflow):.1f} 小時）排不進去，"
                "請增加每日時數或刪減任務。")
    return (planner.tasks_to_text(tasks), timetable_df(scheduled), msg,
            gr.update(choices=[f"{t.id}: [{t.scheduled_date}] {t.subject} - {t.title}"
                               for t in scheduled], value=[]),
            planner.completion_stats(scheduled), stats_fig(scheduled))


def regenerate_from_edited(edited_text, exam_date, daily_hours):
    exam = _parse_date(exam_date)
    tasks = planner.tasks_from_text(edited_text)
    if not tasks:
        return (pd.DataFrame(), "⚠️ 第一階段規劃文字格式不正確（每行：科目 | 任務 | 時數）",
                gr.update(choices=[], value=[]), pd.DataFrame(), stats_fig([]))
    scheduled, overflow = planner.schedule_tasks(tasks, date.today(), exam,
                                                 float(daily_hours))
    planner.save_tasks(scheduled)
    msg = f"已依修改後的第一階段規劃重新產生時間表：{len(scheduled)} 項任務"
    if overflow:
        msg += f"，⚠️ {len(overflow)} 項排不進去"
    return (timetable_df(scheduled), msg,
            gr.update(choices=[f"{t.id}: [{t.scheduled_date}] {t.subject} - {t.title}"
                               for t in scheduled], value=[]),
            planner.completion_stats(scheduled), stats_fig(scheduled))


def update_progress(done_choices):
    done_ids = {int(c.split(":")[0]) for c in (done_choices or [])}
    tasks = planner.load_tasks()
    for t in tasks:
        planner.set_done(t.id, t.id in done_ids)
    tasks = planner.load_tasks()
    done_n = sum(t.done for t in tasks)
    msg = f"進度已儲存：完成 {done_n}/{len(tasks)} 項（{done_n/max(len(tasks),1)*100:.0f}%）"
    return timetable_df(tasks), msg, planner.completion_stats(tasks), stats_fig(tasks)


def do_reschedule(exam_date, daily_hours):
    exam = _parse_date(exam_date)
    before = planner.load_tasks()
    after, overflow = planner.reschedule(before, date.today(), exam,
                                         float(daily_hours))
    planner.save_tasks(after)
    pending = [t for t in after if not t.done]
    msg = (f"重新排程完成：未完成 {len(pending)} 項任務已依剩餘天數與每日 "
           f"{daily_hours} 小時重新分配（不是單純延後）。")
    if overflow:
        msg += f" ⚠️ 仍有 {len(overflow)} 項排不進去，請增加時數或刪減內容。"
    return (timetable_df(before), timetable_df(after), msg,
            gr.update(choices=[f"{t.id}: [{t.scheduled_date}] {t.subject} - {t.title}"
                               for t in after],
                      value=[f"{t.id}: [{t.scheduled_date}] {t.subject} - {t.title}"
                             for t in after if t.done]),
            planner.completion_stats(after), stats_fig(after))


def export_json_file():
    path = os.path.join(os.path.dirname(__file__), "progress_export.json")
    with open(path, "w", encoding="utf-8") as f:
        f.write(planner.export_json())
    return path


with gr.Blocks(title="AI 智慧讀書規劃與學習進度追蹤系統") as demo:
    gr.Markdown("# 📚 AI 智慧讀書規劃與學習進度追蹤系統")
    gr.Markdown(f"**目前模式：{planner.mode_label()}**")
    gr.Markdown("輸入考試資訊 → Planning Agent 兩階段規劃（拆解任務 → 每日時間表）"
                "→ 標記完成進度 → 未完成時動態重新排程 → 查看完成率統計。")

    with gr.Row():
        with gr.Column(scale=1):
            subjects = gr.Textbox(label="考試科目與單元（每行一科，格式：科目: 單元1, 單元2）",
                                  value=SAMPLE_SUBJECTS, lines=4)
            exam_date = gr.Textbox(label="考試日期（YYYY-MM-DD）",
                                   value=(date.today() + timedelta(days=14)).isoformat())
            daily_hours = gr.Slider(0.5, 12, value=3, step=0.5,
                                    label="每日可讀書時間（小時）")
            weak = gr.Textbox(label="較不熟悉的單元（逗號分隔）", value=SAMPLE_WEAK)
            gen_btn = gr.Button("🚀 產生讀書計畫", variant="primary")
            status = gr.Textbox(label="狀態", interactive=False)
        with gr.Column(scale=2):
            stage1 = gr.Textbox(
                label="第一階段規劃（任務拆解，可直接修改後重新產生時間表；每行：科目 | 任務 | 時數）",
                lines=10)
            regen_btn = gr.Button("✏️ 依修改內容重新產生時間表")
            timetable = gr.Dataframe(label="第二階段：每日讀書時間表", interactive=False)

    gr.Markdown("## ✅ 學習進度追蹤")
    done_box = gr.CheckboxGroup(label="勾選已完成的任務", choices=[])
    with gr.Row():
        save_btn = gr.Button("💾 儲存進度", variant="primary")
        resched_btn = gr.Button("🔄 動態重新排程（未完成任務重新分配）")
        export_btn = gr.Button("⬇️ 匯出 JSON")
    progress_msg = gr.Textbox(label="進度狀態", interactive=False)
    export_file = gr.File(label="JSON 匯出檔")

    gr.Markdown("## 🔀 重新排程前後對照")
    with gr.Row():
        before_df = gr.Dataframe(label="重新排程前", interactive=False)
        after_df = gr.Dataframe(label="重新排程後", interactive=False)

    gr.Markdown("## 📊 學習狀況分析")
    with gr.Row():
        stats_df = gr.Dataframe(label="各科目完成率", interactive=False)
        stats_plot = gr.Plot(label="完成率圖表")

    gen_btn.click(generate, [subjects, exam_date, daily_hours, weak],
                  [stage1, timetable, status, done_box, stats_df, stats_plot])
    regen_btn.click(regenerate_from_edited, [stage1, exam_date, daily_hours],
                    [timetable, status, done_box, stats_df, stats_plot])
    save_btn.click(update_progress, [done_box],
                   [timetable, progress_msg, stats_df, stats_plot])
    resched_btn.click(do_reschedule, [exam_date, daily_hours],
                      [before_df, after_df, progress_msg, done_box, stats_df, stats_plot])
    export_btn.click(export_json_file, [], [export_file])

if __name__ == "__main__":
    demo.launch(share=os.environ.get("SHARE") == "1",
                server_name="0.0.0.0",
                server_port=int(os.environ.get("PORT", "7860")))
