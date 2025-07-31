from dataclasses import dataclass, field
from typing import List

@dataclass
class RedmineProject:
    id: int
    name: str

@dataclass
class RedmineIssue:
    raw: dict
    journals: List[dict] = field(default_factory=list)

    @property
    def id(self):
        return self.raw.get("id")

    @property
    def subject(self):
        return self.raw.get("subject", "")

    @property
    def status(self):
        return self.raw.get("status", {}).get("name", "")

    @property
    def assigned_to(self):
        return self.raw.get("assigned_to", {}).get("name", "Unassigned")
