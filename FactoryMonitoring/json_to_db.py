import json
import sqlite3
import os
import argparse
from dotenv import load_dotenv

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(PROJECT_ROOT, ".env"))

JSON_PATH = os.path.join(APP_DIR, "data", "cut_log.json")
DB_PATH = os.path.join(APP_DIR, "data", "factory_monitoring.db")

def create_tables(cursor):
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS cutting_events (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        cutting_number INTEGER,
        machine_id INTEGER,
        frame_number INTEGER,
        video_time_seconds REAL,
        video_time TEXT,
        detected_at TEXT,
        recording_id TEXT
    )
    """)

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

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS recording_runs (
        recording_id TEXT PRIMARY KEY,
        started_at TEXT,
        video_path TEXT
    )
    """)


def export_database_to_json():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    create_tables(cursor)

    cursor.execute("""
        SELECT *
        FROM cutting_events
        ORDER BY id
    """)
    events = [dict(row) for row in cursor.fetchall()]
    for event in events:
        event.pop("id", None)

    cursor.execute("""
        SELECT recording_id, started_at
        FROM recording_runs
        ORDER BY rowid DESC
        LIMIT 1
    """)
    latest_run = cursor.fetchone()

    conn.close()

    data = {
        "project": "Factory Machine Monitoring System",
        "model": "segmentation.pt",
        "video": "configured-in-.env",
        "recording_id": latest_run["recording_id"] if latest_run else "",
        "processing_date": latest_run["started_at"] if latest_run else "",
        "total_cutting_count": len(events),
        "total_cutting_events": len(events),
        "cutting_events": events
    }

    os.makedirs(os.path.dirname(JSON_PATH), exist_ok=True)
    temp_path = JSON_PATH + ".tmp"
    with open(temp_path, "w", encoding="utf-8") as file:
        json.dump(data, file, indent=4, ensure_ascii=False)
    os.replace(temp_path, JSON_PATH)
    print("JSON DATA EXPORTED SUCCESSFULLY!")
    print("JSON:", JSON_PATH)
    print("TOTAL CUTTING:", len(events))


def import_database_from_json():
    with open(JSON_PATH, "r", encoding="utf-8") as file:
        data = json.load(file)

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    create_tables(cursor)

    cursor.execute("""
        SELECT COUNT(*)
        FROM pragma_table_info('cutting_events')
        WHERE name = 'recording_id'
    """)
    if cursor.fetchone()[0] == 0:
        cursor.execute("ALTER TABLE cutting_events ADD COLUMN recording_id TEXT")

    cursor.execute("DELETE FROM cutting_events")
    cursor.execute("DELETE FROM monitoring_summary")

    recording_id = data.get("recording_id", "")
    if recording_id:
        cursor.execute("""
        INSERT OR REPLACE INTO recording_runs
        (recording_id, started_at, video_path)
        VALUES (?, ?, ?)
        """, (
            recording_id,
            data.get("processing_date"),
            "configured-in-.env"
        ))

    cursor.execute("""
    INSERT INTO monitoring_summary
    (project, model, video, processing_date,
     total_cutting_count, total_cutting_events)
    VALUES (?, ?, ?, ?, ?, ?)
    """, (
        data.get("project"),
        data.get("model"),
        "configured-in-.env",
        data.get("processing_date"),
        data.get("total_cutting_count", 0),
        data.get("total_cutting_events", 0)
    ))

    events = data.get("cutting_events", [])
    if not isinstance(events, list):
        raise ValueError("cutting_events must be a JSON list")

    for event in events:
        cursor.execute("""
        INSERT INTO cutting_events
        (cutting_number, machine_id, frame_number,
         video_time_seconds, video_time, detected_at, recording_id)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            event.get("cutting_number"),
            event.get("machine_id"),
            event.get("frame_number"),
            event.get("video_time_seconds"),
            event.get("video_time"),
            event.get("detected_at"),
            event.get("recording_id") or recording_id
        ))

    conn.commit()
    conn.close()

    print("JSON DATA IMPORTED SUCCESSFULLY!")
    print("DATABASE:", DB_PATH)
    print("TOTAL CUTTING:", len(events))


parser = argparse.ArgumentParser()
parser.add_argument("--export", action="store_true",
                    help="Export SQLite records to cut_log.json")
args = parser.parse_args()

if args.export:
    export_database_to_json()
else:
    import_database_from_json()
