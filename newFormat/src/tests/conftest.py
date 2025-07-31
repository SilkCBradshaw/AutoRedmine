import pytest
from src.config.settings import settings

@pytest.fixture(autouse=True, scope="session")
def validate_settings():
    settings.validate()
