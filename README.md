# AutoRedmine: AI-Powered Redmine Assistant
AutoRedmine is a web application built with NiceGUI that integrates with Redmine to provide AI-powered summaries and insights into your project issues. It allows you to select a Redmine instance and project, fetch all associated issues and their journals, and then use Deepseek AI to analyze the data and provide concise updates and answer follow-up questions.

## Features
- Connects to Multiple Redmine Instances: Configurable for different Redmine environments (e.g., 'X', 'BC').
- Project and Issue Fetching: Retrieves all projects and their corresponding issues, including journal entries (comments and updates).
- Deepseek AI Integration: Leverages the Deepseek API to generate summaries of issues and recent changes.
- Interactive Q&A: Ask follow-up questions to the AI about the analyzed project data.
- User-Friendly Interface: Built with NiceGUI for an intuitive web-based experience.

## Getting Started
Follow these steps to set up and run AutoRedmine locally:

Prerequisites
Python 3.8+

pip (Python package installer)

### Installation
1. Clone the repository:
`git clone https://github.com/your-username/AutoRedmine.git`
2. Install requirements: 
pip install -r requirements.txt

### Configuration
Create a .env file:
In the root directory of your project, create a file named .env. This file will store your API keys and Redmine URLs securely.
Populate the .env file with your Redmine API keys and URLs, and your Deepseek API key:

- `REDMINE_BC_API_KEY=your_redmine_bc_api_key_here`
- `REDMINE_BC_URL=https://your-redmine-bc-url.com`
- `REDMINE_X_API_KEY=your_redmine_x_api_key_here`
- `REDMINE_X_URL=https://your-redmine-x-url.com`
- `DEEPSEEK_API_KEY=your_deepseek_api_key_here`


## Run the App:
python main.py

Open in your browser:
Once the application starts, it will typically open in your default web browser at http://localhost:8080 (or another port if configured).

## Key Technologies
- NiceGUI: Python framework for building web UIs.
- Requests: HTTP library for making API calls to Redmine.
- python-dotenv: For loading environment variables from a .env file.
- OpenAI Python Client: Used to interact with the Deepseek AI API (as Deepseek often uses an OpenAI-compatible API).
- asyncio: For handling asynchronous operations, especially during API calls and AI processing to keep the UI responsive.

## Contributing
Contributions are welcome! Please feel free to open issues or submit pull requests.
