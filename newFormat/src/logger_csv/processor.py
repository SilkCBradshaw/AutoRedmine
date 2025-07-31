import pandas as pd
import logging
from typing import Dict, Any
from src.redmine.client import RedmineClient

logger = logging.getLogger("logger_csv.processor")

DEFAULT_PROJECT_MAP = {
    "Implementation": {"project_id": 16},
    "Westone - MSA": {"project_id": 1766},
    "Westone": {"project_id": 1766},
    "MISC": {"project_id": 1218},
    "Internal": {"project_id": 1218},
}

def categorize_description(description: str) -> str:
    keywords = {
        "Ticket": "Ticket",
        "Management": "Management",
        "Meeting": "Meeting",
    }
    for keyword, category in keywords.items():
        if keyword.lower() in description.lower():
            return category
    return "Other"

def adjust_category(category: str) -> str:
    if category in ["Management", "Ticket"]:
        return "Management"
    return category

def round_up_15min(duration: pd.Timedelta) -> float:
    rounded = (duration + pd.Timedelta(minutes=14, seconds=59)).floor("15T")
    total_seconds = rounded.total_seconds()
    decimal_hours = total_seconds / 3600
    return round(decimal_hours, 2)

async def process_csv_and_log(
    csv_path: str,
    redmine_client: RedmineClient,
    project_map: Dict[str, Dict[str, Any]] = DEFAULT_PROJECT_MAP,
):
    df = pd.read_csv(csv_path, parse_dates=False)
    if "Duration" not in df.columns:
        raise ValueError("CSV missing 'Duration' column.")
    if "Description" in df.columns:
        df["Category"] = df["Description"].apply(categorize_description)
    else:
        df["Category"] = "Other"
    df["Adjusted Category"] = df["Category"].apply(adjust_category)
    drop_candidates = ["Client", "Task", "Billable", "Start Time", "End Time", "Tags"]
    df.drop(columns=[c for c in drop_candidates if c in df.columns], inplace=True, errors="ignore")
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

    results = []
    for _, row in grouped_df.iterrows():
        project_name = row["Project"]
        hours = row["Converted Time"]
        description = row.get("Description", "")
        date = row["Start date"]
        category = row["Adjusted Category"]

        project_info = project_map.get(project_name)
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
        results.append(
            {
                "project": project_name,
                "hours": hours,
                "date": date,
                "category": category,
                "success": success,
            }
        )
    return results
