import asyncio
import contextlib
import logging
import pathlib

import pandas as pd
from nicegui import ui

from src.config.settings import settings
from src.redmine.client import RedmineClient
from src.redmine.models import RedmineIssue  # used for type clarity
from src.ai.client import AIClient

logger = logging.getLogger("ui.app")
logging.basicConfig(level=logging.INFO)

# Validate configuration early
settings.validate()

# Shared state
ai_client = AIClient()
current_issues = []
selected_project_name = None
project_ids = {}
selected_instance = None
uploaded_csv: dict = {"path": None}

# Project map for CSV logging (mirrors previous DEFAULT_PROJECT_MAP)
PROJECT_MAP = {
    "Implementation": {"project_id": 16},
    "Westone - MSA": {"project_id": 1766},
    "Westone": {"project_id": 1766},
    "MISC": {"project_id": 1218},
    "Internal": {"project_id": 1218},
}

# Utility functions (from existing logic)
def round_up_15min(duration):
    duration = pd.to_timedelta(duration)
    rounded_duration = (duration + pd.Timedelta(minutes=14, seconds=59)).floor("15T")
    total_seconds = rounded_duration.total_seconds()
    decimal_hours = total_seconds / 3600
    return round(decimal_hours, 2)


def categorize_description(description):
    keywords = {
        "Ticket": "Ticket",
        "Management": "Management",
        "Meeting": "Meeting",
    }
    for keyword, category in keywords.items():
        if keyword.lower() in description.lower():
            return category
    return "Other"


def adjust_category(category):
    if category in ["Management", "Ticket"]:
        return "Management"
    return category


# UI layout
with ui.row().classes("w-full h-screen"):
    # Sidebar
    with ui.column().classes("w-64 h-screen bg-gray-100 p-6 border-r border-gray-200"):
        ui.label("AutoRedmine").classes("text-xl font-bold mb-4")
        ui.label("AI-powered Redmine Assistant").classes("text-sm text-gray-600 mb-6")

        ui.label("Select Redmine Instance").classes("text-sm font-semibold mb-2")
        selected_redmine = ui.radio(["X", "BC"], value="X").props("inline").classes("mb-4")

        project_container = ui.column().classes("w-full")
        ui.button(
            "Get Updates",
            on_click=lambda: asyncio.create_task(analyze_issues_with_ai()),
        ).classes("w-full mt-4 mb-2 bg-blue-600 hover:bg-blue-700 text-white")

        ui.separator()

        ui.label("CSV Time Logger").classes("mt-6 font-semibold")
        upload_status = ui.markdown("No CSV uploaded.").classes("text-sm mb-2")
        csv_tree = ui.frame().classes("w-full")  # placeholder if you want to embed a tree visualization

        def on_file_upload(e):
            if hasattr(e, "files"):
                file_candidates = e.files
            elif hasattr(e, "value"):
                file_candidates = e.value
            elif hasattr(e, "file"):
                file_candidates = [e.file]
            else:
                upload_status.content = "❌ Unexpected upload payload."
                return

            if not file_candidates:
                upload_status.content = "❌ No file received."
                return

            file_info = file_candidates[0]
            name = getattr(file_info, "name", None) or getattr(file_info, "filename", None)
            if not name:
                upload_status.content = "❌ Uploaded file missing name."
                return
            if not name.lower().endswith(".csv"):
                upload_status.content = "❌ Only .csv files are allowed."
                return

            # extract content
            content = None
            for attr in ("content", "data", "raw"):
                if hasattr(file_info, attr):
                    content = getattr(file_info, attr)
                    break
            if content is None:
                upload_status.content = "❌ Can't find file bytes on upload object."
                return
            if isinstance(content, str):
                content = content.encode("utf-8")

            uploads_dir = pathlib.Path("uploads")
            uploads_dir.mkdir(exist_ok=True)
            dest = uploads_dir / name
            try:
                with open(dest, "wb") as f:
                    f.write(content)
                uploaded_csv["path"] = str(dest)
                upload_status.content = f"✅ Uploaded CSV: {name}"
            except Exception as ex:
                upload_status.content = f"❌ Failed saving upload: {ex}"

        ui.upload(on_upload=on_file_upload, label="Select CSV", max_files=1).classes("w-full")
        ui.button(
            "Process Uploaded CSV",
            on_click=lambda: asyncio.create_task(handle_csv_logging(uploaded_csv.get("path"))),
        ).classes("w-full mt-2 bg-green-600 hover:bg-green-700 text-white")

    # Main content
    with ui.column().classes("flex-1 h-screen bg-white p-8"):
        output = ui.markdown("").classes(
            "w-full flex-1 min-h-[300px] p-6 border border-gray-200 rounded-lg bg-white overflow-y-auto shadow-sm"
        )

        with ui.row().classes("w-full mt-6 items-center gap-3"):
            follow_up_input = ui.input(
                placeholder="Ask a follow-up question about the project..."
            ).classes("flex-1 h-12 px-4 border border-gray-300 rounded-lg")
            ui.button("Ask", on_click=lambda: asyncio.create_task(handle_follow_up())).classes(
                "h-12 px-6 bg-blue-600 hover:bg-blue-700 text-white rounded-lg"
            )

# Bind instance selection
selected_redmine.on("update:model-value", lambda e: asyncio.create_task(on_redmine_instance_change(e)))


# Handlers
async def on_redmine_instance_change(e):
    global selected_instance, project_ids, selected_project_name
    selected_instance = selected_redmine.value
    project_container.clear()
    with project_container:
        ui.label("Loading projects...")
    if not selected_instance:
        output.content = "❌ No instance selected."
        return
    try:
        redmine = RedmineClient(selected_instance)
        projects = await redmine.fetch_projects()
        project_names = [p.name for p in projects]
        project_ids = {p.name: p.id for p in projects}
        project_container.clear()
        with project_container:
            sel = ui.select(options=project_names, label="Project").classes("w-full")
            sel.on("change", on_project_change)
        output.content = f"Selected Redmine instance: {selected_instance}\nFound {len(project_names)} projects."
        await redmine.close()
    except Exception as e:
        logger.error("on_redmine_instance_change error: %s", e, exc_info=True)
        output.content = f"❌ Error loading projects: {e}"


def on_project_change(e):
    global selected_project_name
    selected_project_name = e.value
    output.content = f"Selected project: {selected_project_name}"


async def analyze_issues_with_ai():
    global current_issues
    if not selected_instance or not selected_project_name:
        output.content = "❌ Instance and project must be selected."
        return

    output.content = "🔄 Starting AI analysis..."
    redmine = RedmineClient(selected_instance)
    try:
        project_id = project_ids.get(selected_project_name)
        if not project_id:
            output.content = "❌ Project ID missing."
            return

        output.content = f"🔄 Fetching issues for project {selected_project_name}..."
        issues = await redmine.fetch_issues(project_id)
        if not issues:
            output.content = f"❌ No issues for {selected_project_name}"
            return

        sem = asyncio.Semaphore(10)

        async def fetch_j(issue: RedmineIssue):
            async with sem:
                issue.journals = await redmine.fetch_issue_journals(issue.id)

        await asyncio.gather(*(fetch_j(i) for i in issues))
        current_issues = issues

        formatted = "\n".join([f"#{i.id} [{i.status}] {i.subject} (Assignee: {i.assigned_to})" for i in issues])
        prompt = (
            "Here are the current issues for the selected Redmine project, including user comments. "
            "Please provide a summary, focus on recent changes to issues and note what day and by who the changes were made.\n\n"
            + formatted
        )
        await ai_client.reset_for_new_project(prompt)

        stop_flag = False

        async def animate():
            dots = ["", ".", "..", "..."]
            idx = 0
            while not stop_flag:
                output.content = f"🤖 **AI Analysis in Progress{dots[idx]}**\n\nAnalyzing issues and generating summary..."
                await asyncio.sleep(0.3)
                idx = (idx + 1) % len(dots)

        animation_task = asyncio.create_task(animate())
        try:
            ai_content = await ai_client.ask()
        finally:
            stop_flag = True
            animation_task.cancel()
            with contextlib.suppress(Exception):
                await animation_task

        output.content = f"✅ **AI Analysis Complete!**\n\n{ai_content}"
    except Exception as e:
        logger.error("analyze_issues_with_ai error: %s", e, exc_info=True)
        output.content = f"❌ Analysis failed: {e}"
    finally:
        await redmine.close()


async def handle_follow_up():
    if not current_issues:
        output.content = "❌ **No data available.** Please run an initial analysis first."
        return
    question = follow_up_input.value.strip()
    if not question:
        output.content += "\n\n❌ Enter a question."
        return
    previous = output.content
    output.content = previous + f"\n\n**You:** {question}\n\n🔄 **AI is thinking...**"
    try:
        ai_response = await ai_client.follow_up(question)
        output.content = previous + f"\n\n**You:** {question}\n**AI:** {ai_response}"
        follow_up_input.value = ""
    except Exception as e:
        output.content = previous + f"\n\n❌ Follow-up failed: {e}"


async def handle_csv_logging(csv_path: str):
    if not csv_path:
        output.content = "❌ No CSV uploaded. Please upload a CSV file first."
        return

    csv_file = pathlib.Path(csv_path)
    if not csv_file.is_file():
        output.content = f"❌ Uploaded file not found: {csv_path}"
        return

    # Process CSV with original logic
    try:
        df = pd.read_csv(csv_file)

        if "Duration" not in df.columns:
            output.content = "Error: 'Duration' column not found in CSV"
            return

        if "Description" in df.columns:
            df["Category"] = df["Description"].apply(categorize_description)
        else:
            df["Category"] = "Other"

        df["Adjusted Category"] = df["Category"].apply(adjust_category)

        columns_to_drop = ["Client", "Task", "Billable", "Start Time", "End Time", "Tags"]
        df.drop(columns=[col for col in columns_to_drop if col in df.columns], inplace=True, errors="ignore")

        df["Duration"] = pd.to_timedelta(df["Duration"])

        grouped_df = (
            df.groupby(["Start date", "Project", "Adjusted Category"])
            .agg(
                {
                    "Duration": "sum",
                    "Description": lambda x: "; ".join(sorted(set(x))) if "Description" in df.columns else "",
                }
            )
            .reset_index()
        )

        grouped_df["Converted Time"] = grouped_df["Duration"].apply(round_up_15min)
        grouped_df.drop(columns=["Duration"], inplace=True)

        # Use RedmineClient directly for logging
        redmine_instance = "X"  # or choose based on UI selection if desired
        redmine_client = RedmineClient(redmine_instance)
        success_count = 0
        total = 0
        for _, row in grouped_df.iterrows():
            project_name = row["Project"]
            hours = row["Converted Time"]
            description = row.get("Description", "")
            date = row["Start date"]
            category = row["Adjusted Category"]

            project_info = PROJECT_MAP.get(project_name)
            if not project_info:
                logger.warning("Project %s not found in map; skipping", project_name)
                continue
            project_id = project_info["project_id"]

            if category in ["Management", "Other"]:
                activity_id = 13
            elif category == "Meeting":
                activity_id = 15
            else:
                activity_id = project_info.get("activity_id", 13)

            success = await redmine_client.log_time(
                project_id=project_id,
                hours=hours,
                comments=description,
                spent_on=date,
                activity_id=activity_id,
            )
            total += 1
            if success:
                success_count += 1

        await redmine_client.close()
        output.content = f"✅ Logged {success_count}/{total} entries from CSV."
    except Exception as e:
        logger.error("handle_csv_logging error: %s", e, exc_info=True)
        output.content = f"❌ CSV logging failed: {e}"


# Initialize default instance/project
ui.timer(0.1, lambda: asyncio.create_task(on_redmine_instance_change(None)), once=True)

# Entry point respecting multiprocessing
if __name__ in {"__main__", "__mp_main__"}:
    ui.run(title="AutoRedmine")
