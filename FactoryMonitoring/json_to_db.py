import json
import sqlite3
import os
from dotenv import load_dotenv

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(PROJECT_ROOT, ".env"))

JSON_PATH = os.path.join(APP_DIR, "data", "cut_log.json")
DB_PATH = os.path.join(APP_DIR, "data", "factory_monitoring.db")

# Read JSON file
with open(JSON_PATH, "r", encoding="utf-8") as file:
    data = json.load(file)

# Connect to SQLite database
conn = sqlite3.connect(DB_PATH)
cursor = conn.cursor()

# Create cutting events table
cursor.execute("""
CREATE TABLE IF NOT EXISTS cutting_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    cutting_number INTEGER,
    machine_id INTEGER,
    frame_number INTEGER,
    video_time_seconds REAL,
    video_time TEXT,
    detected_at TEXT
)
""")

# Create summary table
cursor.execute("""
CREATE TABLE IF NOT EXISTS monitoring_summary (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project TEXT,
    model TEXT,
    video TEXT,
    processing_date TEXT,
    total_cutting_count INTEGER,
    total_cutting_events INTEGER
)
""")

# Replace previous imported data
cursor.execute("DELETE FROM cutting_events")
cursor.execute("DELETE FROM monitoring_summary")

# Insert summary
cursor.execute("""
INSERT INTO monitoring_summary
(project, model, video, processing_date,
 total_cutting_count, total_cutting_events)
VALUES (?, ?, ?, ?, ?, ?)
""", (
    data.get("project"),
    data.get("model"),
    data.get("video"),
    data.get("processing_date"),
    data.get("total_cutting_count"),
    data.get("total_cutting_events")
))

# Insert cutting events
for event in data.get("cutting_events", []):
    cursor.execute("""
    INSERT INTO cutting_events
    (cutting_number, machine_id, frame_number,
     video_time_seconds, video_time, detected_at)
    VALUES (?, ?, ?, ?, ?, ?)
    """, (
        event.get("cutting_number"),
        event.get("machine_id"),
        event.get("frame_number"),
        event.get("video_time_seconds"),
        event.get("video_time"),
        event.get("detected_at")
    ))

conn.commit()
conn.close()

print("JSON DATA IMPORTED SUCCESSFULLY!")
print("DATABASE:", DB_PATH)
print("TOTAL CUTTING:", data.get("total_cutting_count"))
