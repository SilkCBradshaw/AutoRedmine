import os
from dotenv import load_dotenv

load_dotenv()

class Settings:
    REDMINE = {
        "BC": {
            "url": os.getenv("REDMINE_BC_URL"),
            "api_key": os.getenv("REDMINE_BC_API_KEY"),
        },
        "X": {
            "url": os.getenv("REDMINE_X_URL"),
            "api_key": os.getenv("REDMINE_X_API_KEY"),
        },
    }
    DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY")
    DEEPSEEK_API_URL = os.getenv("DEEPSEEK_API_URL")

    @classmethod
    def validate(cls):
        missing = []
        if not cls.DEEPSEEK_API_KEY or not cls.DEEPSEEK_API_URL:
            missing.append("Deepseek API config")
        for inst, cfg in cls.REDMINE.items():
            if not cfg.get("url") or not cfg.get("api_key"):
                missing.append(f"Redmine {inst} config")
        if missing:
            raise RuntimeError(f"Missing configuration: {', '.join(missing)}")

settings = Settings()
