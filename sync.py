import os
import json
import sqlite3
import subprocess
from datetime import datetime
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from task_list_id import TASK_LIST_ID

# --- CONFIGURATION ---
SCOPES = ['https://www.googleapis.com/auth/tasks']
DB_FILE = 'sync_state.db'
REMINDERS_LIST = 'Reminders'

def get_google_tasks_service():
    """Handles Google OAuth2 authentication."""
    creds = None
    if os.path.exists('token.json'):
        creds = Credentials.from_authorized_user_file('token.json', SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file('credentials.json', SCOPES)
            creds = flow.run_local_server(port=0)
        with open('token.json', 'w') as token:
            token.write(creds.to_json())
    return build('tasks', 'v1', credentials=creds)

def init_db():
    """Initializes the database with our new ID-based tracking."""
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS task_mapping
                 (google_id TEXT PRIMARY KEY, apple_id TEXT, title TEXT, notes TEXT, is_completed INTEGER)''')
    conn.commit()
    return conn

def run_applescript(script):
    """Executes an AppleScript command and returns the output."""
    result = subprocess.run(['osascript', '-e', script], capture_output=True, text=True)
    return result.stdout.strip()

def create_apple_reminder(task_data):
    """Creates a reminder and returns its unique Apple ID."""
    title = task_data.get('title', 'Untitled Task')
    notes = task_data.get('notes', '')
    due_str = task_data.get('due')

    safe_title = title.replace('"', '\\"').replace('\n', ' ')
    safe_notes = notes.replace('"', '\\"').replace('\n', '\\n')

    date_script = ""
    properties_str = f'name:"{safe_title}", body:"{safe_notes}"'

    if due_str:
        try:
            parsed_date = datetime.strptime(due_str[:10], '%Y-%m-%d')
            date_script = f'''
            set dueDate to current date
            set year of dueDate to {parsed_date.year}
            set month of dueDate to {parsed_date.month}
            set day of dueDate to {parsed_date.day}
            set time of dueDate to 0
            '''
            properties_str += ', due date:dueDate'
        except Exception:
            pass

    script = f'''
    tell application "Reminders"
        {date_script}
        tell list "{REMINDERS_LIST}"
            set newRem to make new reminder with properties {{{properties_str}}}
            return id of newRem
        end tell
    end tell
    '''
    return run_applescript(script)

def update_apple_reminder(apple_id, title, notes):
    """Updates the text of an existing Apple Reminder using its ID."""
    safe_title = title.replace('"', '\\"').replace('\n', ' ')
    safe_notes = notes.replace('"', '\\"').replace('\n', '\\n')
    script = f'''
    tell application "Reminders"
        try
            set theRem to reminder id "{apple_id}"
            set name of theRem to "{safe_title}"
            set body of theRem to "{safe_notes}"
        end try
    end tell
    '''
    run_applescript(script)

def complete_apple_reminder(apple_id):
    """Checks the box on an Apple Reminder."""
    script = f'''
    tell application "Reminders"
        try
            set completed of reminder id "{apple_id}" to true
        end try
    end tell
    '''
    run_applescript(script)

def check_apple_reminder_status(apple_id):
    """Checks if an Apple Reminder is completed or deleted."""
    script = f'''
    tell application "Reminders"
        try
            return completed of reminder id "{apple_id}"
        on error
            return "deleted"
        end try
    end tell
    '''
    result = run_applescript(script)
    if result == "true": return "completed"
    elif result == "false": return "active"
    else: return "deleted"

def get_active_apple_reminders():
    """Gets all active Apple Reminders and their IDs."""
    script = f'''
    set output to ""
    tell application "Reminders"
        tell list "{REMINDERS_LIST}"
            set rems to reminders whose completed is false
            repeat with r in rems
                set rId to id of r
                set rName to name of r
                set rBody to body of r
                if rBody is missing value then set rBody to ""
                set output to output & rId & "|||" & rName & "|||" & rBody & "~~~"
            end repeat
        end tell
    end tell
    return output
    '''
    result = run_applescript(script)
    tasks = {}
    if result:
        for item in result.split('~~~'):
            if item.strip():
                parts = item.split('|||')
                if len(parts) >= 3:
                    tasks[parts[0]] = {'title': parts[1], 'notes': parts[2]}
    return tasks

def create_google_task(service, title, notes):
    """Creates a Google Task and returns its ID."""
    task_body = {'title': title, 'notes': notes}
    result = service.tasks().insert(tasklist=TASK_LIST_ID, body=task_body).execute()
    return result['id']

def main():
    print("Starting Advanced Two-Way Sync...")
    service = get_google_tasks_service()
    conn = init_db()
    c = conn.cursor()

        # 1. Fetch current states
    g_tasks = []
    page_token = None
    
    # Loop through all pages to bypass Google's pagination limits
    while True:
        g_results = service.tasks().list(
            tasklist=TASK_LIST_ID, 
            showHidden=True, 
            maxResults=100, 
            pageToken=page_token
        ).execute()
        
        g_tasks.extend(g_results.get('items', []))
        page_token = g_results.get('nextPageToken')
        
        if not page_token:
            break
            
    a_tasks = get_active_apple_reminders()

    # 2. Process Google Tasks (Check for new ones, completions, or edits)
    for g_task in g_tasks:
        g_id = g_task['id']
        g_title = g_task['title']
        g_notes = g_task.get('notes', '')
        g_status = g_task.get('status')

        c.execute("SELECT apple_id, title, notes, is_completed FROM task_mapping WHERE google_id=?", (g_id,))
        row = c.fetchone()

        if row is None:
            # NEW GOOGLE TASK
            if g_status != 'completed':
                print(f"Adding to Apple: {g_title}")
                a_id = create_apple_reminder(g_task)
                c.execute("INSERT INTO task_mapping (google_id, apple_id, title, notes, is_completed) VALUES (?, ?, ?, ?, 0)", 
                          (g_id, a_id, g_title, g_notes))
                conn.commit()
        else:
            # EXISTING TASK
            a_id, db_title, db_notes, db_completed = row

            if db_completed == 0:
                # Did you complete it on Google?
                if g_status == 'completed':
                    print(f"Marking complete in Apple: {g_title}")
                    complete_apple_reminder(a_id)
                    c.execute("UPDATE task_mapping SET is_completed=1 WHERE google_id=?", (g_id,))
                    conn.commit()
                else:
                    # Did you complete it on Apple?
                    a_status = check_apple_reminder_status(a_id)
                    if a_status == 'completed':
                        print(f"Marking complete in Google: {g_title}")
                        g_task['status'] = 'completed'
                        service.tasks().update(tasklist=TASK_LIST_ID, task=g_id, body=g_task).execute()
                        c.execute("UPDATE task_mapping SET is_completed=1 WHERE google_id=?", (g_id,))
                        conn.commit()
                    elif a_status == 'active':
                        # Check for EDITS!
                        # If Google changed, push to Apple
                        if g_title != db_title or g_notes != db_notes:
                            print(f"Syncing edit from Google -> Apple: {g_title}")
                            update_apple_reminder(a_id, g_title, g_notes)
                            c.execute("UPDATE task_mapping SET title=?, notes=? WHERE google_id=?", (g_title, g_notes, g_id))
                            conn.commit()
                        # If Apple changed, push to Google
                        elif a_id in a_tasks:
                            a_current = a_tasks[a_id]
                            if a_current['title'] != db_title or a_current['notes'] != db_notes:
                                print(f"Syncing edit from Apple -> Google: {a_current['title']}")
                                g_task['title'] = a_current['title']
                                g_task['notes'] = a_current['notes']
                                service.tasks().update(tasklist=TASK_LIST_ID, task=g_id, body=g_task).execute()
                                c.execute("UPDATE task_mapping SET title=?, notes=? WHERE google_id=?", (a_current['title'], a_current['notes'], g_id))
                                conn.commit()

    # 3. Process Apple Reminders (Check for brand new ones created on Mac/iPhone)
    for a_id, a_data in a_tasks.items():
        c.execute("SELECT google_id FROM task_mapping WHERE apple_id=?", (a_id,))
        row = c.fetchone()
        if row is None:
            print(f"Adding to Google: {a_data['title']}")
            new_g_id = create_google_task(service, a_data['title'], a_data['notes'])
            c.execute("INSERT INTO task_mapping (google_id, apple_id, title, notes, is_completed) VALUES (?, ?, ?, ?, 0)", 
                      (new_g_id, a_id, a_data['title'], a_data['notes']))
            conn.commit()

    conn.close()
    print("Sync complete.")

if __name__ == '__main__':
    main()