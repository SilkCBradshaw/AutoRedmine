# AutoRedmine

AI-powered Redmine assistant with time logging support and Deepseek/OpenAI integration.

## Features
- Fetch projects/issues/journals from multiple Redmine instances
- Summarize activity using Deepseek/OpenAI-style chat model
- Follow-up natural language Q&A with context
- CSV-based time logging into Redmine with category adjustment and rounding
- NiceGUI frontend

## Setup
1. Copy `.env.example` to `.env` and fill required values.
2. Install dependencies: `pip install -r requirements.txt`
3. Run: `python -m src.ui.app`

## Testing
```bash
pytest
