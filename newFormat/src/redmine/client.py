import logging
import httpx
from typing import List
from tenacity import AsyncRetrying, stop_after_attempt, wait_exponential, retry_if_exception_type

from src.config.settings import settings
from .models import RedmineProject, RedmineIssue

logger = logging.getLogger("redmine.client")

class RedmineAPIError(Exception):
    pass

class RedmineClient:
    def __init__(self, instance: str, timeout: float = 15.0):
        if instance not in settings.REDMINE:
            raise ValueError(f"Unknown Redmine instance: {instance}")
        cfg = settings.REDMINE[instance]
        self.base_url = cfg["url"].rstrip("/")
        self.api_key = cfg["api_key"]
        self.headers = {
            "X-Redmine-API-Key": self.api_key,
            "Content-Type": "application/json"
        }
        self._client = httpx.AsyncClient(timeout=timeout)

    async def _request_with_retry(self, method: str, url: str, **kwargs) -> httpx.Response:
        async for attempt in AsyncRetrying(
            stop=stop_after_attempt(3),
            wait=wait_exponential(multiplier=1, min=1, max=4),
            retry=retry_if_exception_type(httpx.RequestError),
            reraise=True,
        ):
            with attempt:
                resp = await self._client.request(method, url, headers=self.headers, **kwargs)
                if resp.status_code >= 500:
                    raise httpx.RequestError(f"Server error {resp.status_code}")
                return resp

    async def fetch_projects(self) -> List[RedmineProject]:
        limit = 100
        offset = 0
        projects = []
        while True:
            url = f"{self.base_url}/projects.json?limit={limit}&offset={offset}"
            try:
                response = await self._request_with_retry("GET", url)
                response.raise_for_status()
                data = response.json()
                batch = data.get("projects", [])
                total = data.get("total_count", len(batch))
                for p in batch:
                    projects.append(RedmineProject(id=p["id"], name=p["name"]))
                if offset + limit >= total:
                    break
                offset += limit
            except Exception as e:
                logger.error("fetch_projects error: %s", e, exc_info=True)
                raise RedmineAPIError(e) from e
        return projects

    async def fetch_issues(self, project_id: int) -> List[RedmineIssue]:
        limit = 100
        offset = 0
        issues = []
        while True:
            url = f"{self.base_url}/issues.json?project_id={project_id}&limit={limit}&offset={offset}"
            try:
                response = await self._request_with_retry("GET", url)
                response.raise_for_status()
                data = response.json()
                batch = data.get("issues", [])
                total = data.get("total_count", len(batch))
                for issue in batch:
                    issues.append(RedmineIssue(raw=issue))
                if offset + limit >= total:
                    break
                offset += limit
            except Exception as e:
                logger.error("fetch_issues error: %s", e, exc_info=True)
                raise RedmineAPIError(e) from e
        return issues

    async def fetch_issue_journals(self, issue_id: int) -> List[dict]:
        url = f"{self.base_url}/issues/{issue_id}.json?include=journals"
        try:
            response = await self._request_with_retry("GET", url)
            response.raise_for_status()
            data = response.json()
            return data.get("issue", {}).get("journals", [])
        except Exception as e:
            logger.warning("fetch_issue_journals failed for %s: %s", issue_id, e)
            return []

    async def log_time(self, project_id: int, hours: float, comments: str, spent_on: str, activity_id: int) -> bool:
        url = f"{self.base_url}/time_entries.json"
        payload = {
            "time_entry": {
                "project_id": project_id,
                "hours": hours,
                "comments": comments,
                "spent_on": spent_on,
                "activity_id": activity_id,
            }
        }
        try:
            response = await self._request_with_retry("POST", url, json=payload)
            if response.status_code in (200, 201):
                return True
            logger.error("log_time failed: %s %s", response.status_code, response.text)
            return False
        except Exception as e:
            logger.error("log_time exception: %s", e, exc_info=True)
            return False

    async def close(self):
        await self._client.aclose()
