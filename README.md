# Google Tasks to Apple Reminders Sync (macOS)

A lightweight, subscription-free, bidirectional sync engine between Google Tasks and Apple Reminders on macOS. 

Because it relies on native AppleScript (`osascript`) to communicate with the local Apple Reminders database, it bypasses the need for complex iOS Developer APIs and runs entirely in the background using `launchd` with near-zero CPU/battery impact.

## Features
* **Two-Way Sync:** Edits, completions, and creations sync in both directions.
* **Robust ID Tracking:** Tracks items by their unique hidden IDs, meaning renaming a task won't break the sync or duplicate items.
* **Details Sync:** Pulls in Google Task descriptions/notes and maps them to Apple Reminders body text. Due dates are synced (Note: Google Tasks API strips exact timestamps, so dates are synced at midnight).
* **Local State Management:** Uses a lightweight SQLite database to prevent redundant API calls.

## Prerequisites
* Python 3.9+ installed.

## Step 1: Google Cloud Setup (Free)
1. Go to the [Google Cloud Console](https://console.cloud.google.com/).
2. Create a new project.
3. Navigate to **APIs & Services > Library** and enable the **Google Tasks API**.
4. Go to **APIs & Services > OAuth consent screen** (or **Google Auth Platform > Audience**). Select "External".
5. **Important:** Add your personal Google email address under "Test users".
6. Go to **APIs & Services > Credentials**. Click **Create Credentials > OAuth client ID**.
7. Choose **Desktop app** as the application type.
8. Download the JSON credential file, rename it to `credentials.json`, and place it in this project's root directory.

## Step 2: Local Setup
Clone this repository and set up a virtual environment:

```bash
git clone https://github.com/MEnisSen/Sync-GoogleTasks-AppleReminders.git
```

```bash
cd Sync-GoogleTasks-AppleReminders
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## Step 3: Configuration
1. **Find your Google Tasks List ID:** Run the helper script to view all your task lists and their unique IDs.

```bash
python3 find_lists.py
```

Copy the ID of the list you want to sync.

2. **Update `task_list_id.py` and `sync.py`:** Open `task_list_id.py` and paste your copied ID into the `TASK_LIST_ID` variable. Make sure `REMINDERS_LIST` in `sync.py` matches the exact name of your list in Apple Reminders (e.g., 'Reminders', 'Tasks', or your localized language equivalent).

3. **First Run & Authentication:** Run the script manually the first time:

```bash
python3 sync.py
```

A browser will open asking you to authenticate with Google. This will generate a `token.json` file for future headless runs.

## Step 4: Background Automation
To keep the sync running quietly in the background without needing to open the terminal:
1. Open the included `com.user.googletaskssync.plist` file.
2. Replace `/PATH/TO/YOUR/FOLDER` with the absolute path to where you cloned this repository.
3. Set your preferred synchronization frequency in the 15th line (`<integer>900</integer> <key>RunAtLoad</key>`: 900 seconds).
4. Move the file to your user's LaunchAgents folder:

```bash
cp com.user.googletaskssync.plist ~/Library/LaunchAgents/
```
    
5. Load the daemon into macOS:

```bash
launchctl load ~/Library/LaunchAgents/com.user.googletaskssync.plist
```

The script will now silently sync your tasks every 15 minutes!