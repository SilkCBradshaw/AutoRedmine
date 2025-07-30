from nicegui import ui
from dotenv import load_dotenv
import os
import requests
from openai import OpenAI
import asyncio

# Load environment variables from .env file
load_dotenv()

# Redmine BC configuration
REDMINE_BC_API_KEY = os.getenv('REDMINE_BC_API_KEY', 'not_set')
REDMINE_BC_URL = os.getenv('REDMINE_BC_URL', 'https://your-redmine-bc-url.com')

# Redmine X configuration
REDMINE_X_API_KEY = os.getenv('REDMINE_X_API_KEY', 'not_set')
REDMINE_X_URL = os.getenv('REDMINE_X_URL', 'https://your-redmine-x-url.com')

DEEPSEEK_API_KEY = os.getenv('DEEPSEEK_API_KEY', 'not_set')
DEEPSEEK_API_URL = os.getenv('DEEPSEEK_API_URL', 'https://api.deepseek.com')

client = OpenAI(api_key=DEEPSEEK_API_KEY, base_url=DEEPSEEK_API_URL)

default_issues = []

# Helper to get Redmine configuration based on instance
def get_redmine_config(instance):
    if instance == 'BC':
        return REDMINE_BC_URL, REDMINE_BC_API_KEY
    elif instance == 'X':
        return REDMINE_X_URL, REDMINE_X_API_KEY
    else:
        raise ValueError(f"Unknown Redmine instance: {instance}")

# Helper to fetch all projects from Redmine with pagination
def fetch_projects(instance):
    print(f"DEBUG: fetch_projects called with instance: {instance}")
    redmine_url, api_key = get_redmine_config(instance)
    print(f"DEBUG: Using URL: {redmine_url}")
    print(f"DEBUG: API key (first 10 chars): {api_key[:10] if api_key != 'not_set' else 'not_set'}")
    
    headers = {'X-Redmine-API-Key': api_key}
    projects = []
    limit = 100  # Redmine's default max per page
    offset = 0
    
    while True:
        url = f'{redmine_url}/projects.json?limit={limit}&offset={offset}'
        print(f"DEBUG: Making request to: {url}")
        try:
            resp = requests.get(url, headers=headers)
            print(f"DEBUG: Response status: {resp.status_code}")
            resp.raise_for_status()
            data = resp.json()
            batch = data.get('projects', [])
            print(f"DEBUG: Got {len(batch)} projects in this batch")
            projects.extend([(p['id'], p['name']) for p in batch])
            total_count = data.get('total_count', len(batch))
            print(f"DEBUG: Total count: {total_count}, Current offset: {offset}")
            if offset + limit >= total_count:
                break
            offset += limit
        except Exception as e:
            print(f'DEBUG: Error fetching projects from {instance}: {e}')
            print(f'DEBUG: Full error details: {type(e).__name__}: {str(e)}')
            break
    
    print(f"DEBUG: fetch_projects returning {len(projects)} total projects")
    return projects

# Helper to fetch issues for a project with pagination
def fetch_issues(project_id, instance):
    redmine_url, api_key = get_redmine_config(instance)
    headers = {'X-Redmine-API-Key': api_key}
    issues = []
    limit = 100  # Redmine's default max per page
    offset = 0
    
    while True:
        url = f'{redmine_url}/issues.json?project_id={project_id}&limit={limit}&offset={offset}'
        print(f"DEBUG: Fetching issues from {instance} - URL: {url}")
        try:
            resp = requests.get(url, headers=headers)
            resp.raise_for_status()
            data = resp.json()
            batch = data.get('issues', [])
            print(f"DEBUG: Got {len(batch)} issues in this batch from {instance}")
            issues.extend(batch)
            total_count = data.get('total_count', len(batch))
            print(f"DEBUG: Total issues: {total_count}, Current offset: {offset}, Total fetched: {len(issues)}")
            if offset + limit >= total_count:
                break
            offset += limit
        except Exception as e:
            print(f'Error fetching issues from {instance}: {e}')
            break
    
    print(f"DEBUG: fetch_issues returning {len(issues)} total issues from {instance}")
    return issues

# Helper to fetch journals for a given issue ID
def fetch_issue_journals(issue_id, instance):
    redmine_url, api_key = get_redmine_config(instance)
    headers = {'X-Redmine-API-Key': api_key}
    url = f'{redmine_url}/issues/{issue_id}.json?include=journals'
    try:
        resp = requests.get(url, headers=headers)
        resp.raise_for_status()
        data = resp.json()
        return data.get('issue', {}).get('journals', [])
    except Exception as e:
        print(f'Error fetching journals for issue {issue_id} from {instance}: {e}')
        return []

# Function to format issues and their journals for AI prompt
def format_issues_for_prompt(issues_with_journals):
    if not issues_with_journals:
        return 'No issues found.'
    lines = []
    for issue in issues_with_journals:
        issue_line = f"#{issue['id']} [{issue['status']['name']}] {issue['subject']} (Assignee: {issue.get('assigned_to', {}).get('name', 'Unassigned')})"
        lines.append(issue_line)
        journals = issue.get('journals', [])
        if journals:
            for journal in journals:
                user = journal.get('user', {}).get('name', 'Unknown')
                notes = journal.get('notes') or ''
                notes = notes.strip()
                created = journal.get('created_on', '')
                if notes:
                    lines.append(f"    - Comment by {user} on {created}: {notes}")
    return '\n'.join(lines)

# Global variables to store conversation context
current_issues_data = None
conversation_history = []

# Function to call Deepseek AI
async def analyze_issues_with_ai():
    global current_issues_data, conversation_history
    import time
    start_time = time.time()
    
    # Show initial loading message
    output.content = '🔄 **Starting AI analysis...**\n\nPlease wait while I fetch and analyze your project data.'
    await asyncio.sleep(0.1)  # Let UI update
    print("Starting AI analysis...")
    
    # Get selected Redmine instance and project
    selected_instance = selected_redmine.value
    project_name = selected_project.value
    project_id = project_ids.get(project_name)
    
    if not selected_instance:
        output.content = '❌ **Error:** No Redmine instance selected.'
        return
    
    if not project_id:
        output.content = '❌ **Error:** No project selected.'
        return
    
    # Update loading message for fetching issues
    output.content = f'🔄 **Fetching project issues from {selected_instance}...**\n\nRetrieving all issues from Redmine...'
    await asyncio.sleep(0.1)
    
    issues = await asyncio.to_thread(fetch_issues, project_id, selected_instance)
    if not issues:
        output.content = f'❌ **No issues found** for project: {project_name} in {selected_instance}'
        return
    
    # Update loading message for fetching journals
    output.content = f'🔄 **Fetching issue details from {selected_instance}...**\n\nFound {len(issues)} issues. Now retrieving comments and updates...'
    await asyncio.sleep(0.1)
    
    # Fetch journals for each issue
    issues_with_journals = []
    for i, issue in enumerate(issues):
        journals = await asyncio.to_thread(fetch_issue_journals, issue['id'], selected_instance)
        issue_with_journals = dict(issue)
        issue_with_journals['journals'] = journals
        issues_with_journals.append(issue_with_journals)
        
        # Update progress every few issues
        if (i + 1) % 5 == 0 or i == len(issues) - 1:
            output.content = f'🔄 **Processing issues from {selected_instance}...**\n\nProcessed {i + 1}/{len(issues)} issues...'
            await asyncio.sleep(0.1)
    
    # Store the issues data for follow-up questions
    current_issues_data = issues_with_journals
    
    # Start animated ellipsis for AI analysis
    async def animate_ellipsis():
        i = 0
        while True:  # Loop continuously
            dots = '.' * (i + 1)
            output.content = f'🤖 **AI Analysis in Progress{dots}**\n\nAnalyzing issues and generating summary. This will take a few moments'
            await asyncio.sleep(0.2)  # Show each state for 0.5 seconds
            i = (i + 1) % 3  # Cycle through 0, 1, 2 (for 1, 2, 3 dots)
    
    # Start the animation task
    animation_task = asyncio.create_task(animate_ellipsis())
    
    prompt = f"Here are the current issues for the selected Redmine project, including user comments. Please provide a summary, focus on recent changes to issues and note what day and by who the changes were made.\n\n{format_issues_for_prompt(issues_with_journals)}"
    
    # Reset conversation history for new project
    conversation_history = [
        {"role": "system", "content": "You are a helpful assistant for project managers using Redmine."},
        {"role": "user", "content": prompt}
    ]
    
    try:
        response = await asyncio.to_thread(
            client.chat.completions.create,
            model="deepseek-chat",
            messages=conversation_history,
            stream=False
        )
        ai_content = response.choices[0].message.content
        
        # Add AI response to conversation history
        conversation_history.append({"role": "assistant", "content": ai_content})
        
        # Cancel the animation task
        animation_task.cancel()
        
        # Calculate elapsed time
        elapsed_time = time.time() - start_time
        
        # Display timing information
        timing_info = f"✅ **AI Analysis Complete!**\n\n**Response Time: {elapsed_time:.2f} seconds**\n\n---\n\n"
        output.content = timing_info + ai_content
        
        print(f"AI analysis completed in {elapsed_time:.2f} seconds")
        print(f"AI analysis content: {ai_content}")
    except Exception as e:
        # Cancel the animation task on error too
        animation_task.cancel()
        
        elapsed_time = time.time() - start_time
        output.content = f"❌ **AI Analysis Failed**\n\n**Time elapsed: {elapsed_time:.2f} seconds**\n\n**Error:** {e}"
        print(f"AI analysis failed after {elapsed_time:.2f} seconds: {e}")

# Function to handle follow-up questions
async def ask_follow_up_question():
    global current_issues_data, conversation_history
    import time
    
    if not current_issues_data:
        output.content = "❌ **No data available.** Please run an initial analysis first."
        return
    
    if not follow_up_input.value.strip():
        output.content += "\n\n❌ **Please enter a question.**"
        return
    
    start_time = time.time()
    
    # Add user question to conversation history
    user_question = follow_up_input.value.strip()
    conversation_history.append({"role": "user", "content": user_question})
    
    # Update output to show the question (right-aligned)
    current_content = output.content
    output.content = current_content + f"\n\n<div style='text-align: right; margin: 10px 0;'><strong>🤔 You:</strong> {user_question}</div>\n\n🔄 **AI is thinking...**"
    await asyncio.sleep(0.1)
    
    try:
        response = await asyncio.to_thread(
            client.chat.completions.create,
            model="deepseek-chat",
            messages=conversation_history,
            stream=False
        )
        ai_content = response.choices[0].message.content
        
        # Add AI response to conversation history
        conversation_history.append({"role": "assistant", "content": ai_content})
        
        # Calculate elapsed time
        elapsed_time = time.time() - start_time
        
        # Update output with the response (AI response left-aligned, user question right-aligned)
        # Use markdown formatting for the AI response to preserve formatting
        output.content = current_content + f"\n\n<div style='text-align: right; margin: 10px 0;'><strong>🤔 You:</strong> {user_question}</div>\n\n<div style='text-align: left; margin: 10px 0;'><strong>🤖 AI:</strong></div>\n\n{ai_content}\n\n<div style='text-align: center; font-size: 0.8em; color: #666; margin: 5px 0;'>Response time: {elapsed_time:.2f} seconds</div>"
        
        # Clear the input field
        follow_up_input.value = ""
        
        print(f"Follow-up question answered in {elapsed_time:.2f} seconds")
    except Exception as e:
        elapsed_time = time.time() - start_time
        output.content = current_content + f"\n\n<div style='text-align: right; margin: 10px 0;'><strong>🤔 You:</strong> {user_question}</div>\n\n<div style='text-align: left; margin: 10px 0;'><strong>❌ Error:</strong> {e}</div>\n\n<div style='text-align: center; font-size: 0.8em; color: #666; margin: 5px 0;'>Time elapsed: {elapsed_time:.2f} seconds</div>"
        print(f"Follow-up question failed after {elapsed_time:.2f} seconds: {e}")

# Function to update projects when Redmine instance changes
async def on_redmine_instance_change(e):
    global project_ids, selected_project
    selected_instance = selected_redmine.value
    print(f"DEBUG: on_redmine_instance_change called with instance: {selected_instance}")
    
    if selected_instance:
        print(f"DEBUG: Fetching projects for instance: {selected_instance}")
        # Show loading state by creating a temporary dropdown
        project_container.clear()
        with project_container:
            selected_project = ui.select(options=['Loading projects...'], label='Project').classes('w-full')
        project_ids = {}
        
        try:
            # Fetch projects for the selected instance
            print(f"DEBUG: Calling fetch_projects for {selected_instance}")
            project_options = await asyncio.to_thread(fetch_projects, selected_instance)
            print(f"DEBUG: fetch_projects returned {len(project_options)} projects")
            print(f"DEBUG: First few projects: {project_options[:3] if project_options else 'None'}")
            
            project_names = [name for _, name in project_options]
            project_ids = {name: pid for pid, name in project_options}
            
            print(f"DEBUG: Project names: {project_names[:3] if project_names else 'None'}")
            print(f"DEBUG: Project IDs dict: {dict(list(project_ids.items())[:3]) if project_ids else 'None'}")
            
            # Update project dropdown by recreating it
            print(f"DEBUG: Recreating project dropdown with {len(project_names)} items")
            
                    # Clear the container and create new dropdown with proper context
            project_container.clear()
            with project_container:
                selected_project = ui.select(options=project_names, label='Project').classes('w-full')
                selected_project.on('change', on_project_change)
            
            print(f"DEBUG: Recreated dropdown")
            
            # Clear output
            output.content = f'Selected Redmine instance: {selected_instance}\n\nFound {len(project_names)} projects.'
            print(f"DEBUG: Updated output content")
        except Exception as e:
            print(f"DEBUG: Exception occurred: {e}")
            print(f"DEBUG: Exception type: {type(e)}")
            import traceback
            traceback.print_exc()
            selected_project.options = []
            output.content = f'❌ **Error loading projects from {selected_instance}:** {e}'
    else:
        print(f"DEBUG: No instance selected")

# Function to handle project selection
def on_project_change(e):
    if selected_project is not None:
        project_name = e.value
        if project_name:
            output.content = f'Selected project: {project_name}'
        else:
            output.content = ''

# Main container with two-column layout
with ui.row().classes('w-full h-screen'):
    # Left sidebar - fixed width
    with ui.column().classes('w-64 h-screen bg-gray-100 p-6 border-r border-gray-200'):
        # Title in sidebar
        ui.label('AutoRedmine').classes('text-xl font-bold mb-6 text-gray-800')
        ui.label('AI-powered Redmine Assistant').classes('text-sm text-gray-600 mb-8')
        
        # Redmine instance selection
        ui.label('Select Redmine Instance').classes('text-sm font-semibold mb-3 text-gray-700')
        selected_redmine = ui.radio(['X', 'BC'], value='X').props('inline').classes('mb-6')
        
        # Project selection container
        project_container = ui.column().classes('w-full')
        
        # Global variables for project data
        project_ids = {}
        
        # Initialize selected_project as None - will be created when instance is selected
        selected_project = None
        
        # Button
        ui.button('Get Updates', on_click=lambda: asyncio.create_task(analyze_issues_with_ai())).classes('w-full mt-6 mb-4 bg-blue-600 hover:bg-blue-700 text-white')
    
    # Right main content area
    with ui.column().classes('flex-1 h-screen bg-white p-8'):
        # Output area - takes most of the space
        output = ui.markdown('').classes('w-full flex-1 min-h-[300px] p-6 border border-gray-200 rounded-lg bg-white overflow-y-auto shadow-sm')
        
        # Follow-up question section at bottom
        with ui.row().classes('w-full mt-6 items-center gap-3'):
            follow_up_input = ui.input(placeholder='Ask a follow-up question about the project...').classes('flex-1 h-12 px-4 border border-gray-300 rounded-lg focus:border-blue-500 focus:ring-1 focus:ring-blue-500')
            ui.button('Ask', on_click=lambda: asyncio.create_task(ask_follow_up_question())).classes('h-12 px-6 bg-blue-600 hover:bg-blue-700 text-white rounded-lg')

# Set up event handlers
selected_redmine.on('update:model-value', lambda e: asyncio.create_task(on_redmine_instance_change(e)))

# Initialize with Redmine X selected by default after UI is ready
ui.timer(0.1, lambda: asyncio.create_task(on_redmine_instance_change(None)), once=True)

ui.run(title='AutoRedmine') 