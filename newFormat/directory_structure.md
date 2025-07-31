auto_redmine/
├── README.md
├── .env.local
├── requirements.txt
├── pyproject.toml              # optional (for poetry or build metadata)
├── src/
│   ├── config/
│   │   └── __init__.py
│   │   └── settings.py
│   ├── redmine/
│   │   ├── __init__.py
│   │   ├── client.py
│   │   └── models.py
│   ├── ai/
│   │   ├── __init__.py
│   │   └── client.py
│   ├── logger_csv/
│   │   ├── __init__.py
│   │   └── processor.py
│   ├── ui/
│   │   ├── __init__.py
│   │   └── app.py
│   ├── utils/
│   │   ├── __init__.py
│   │   └── guards.py
│   └── tests/
│       ├── conftest.py
│       ├── test_redmine_client.py
│       ├── test_ai_client.py
│       └── test_csv_processor.py
└── scripts/
    └── run_dev.sh
