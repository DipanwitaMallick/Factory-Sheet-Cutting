
# from flask import Flask, jsonify, render_template
# import sqlite3
# import os
# import json

# app = Flask(__name__)

# # ========================================
# # PROJECT PATH
# # ========================================

# BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# DB_PATH = os.path.join(BASE_DIR, "factory_monitoring.db")
# JSON_PATH = os.path.join(BASE_DIR, "cut_log.json")

# TOTAL_PHYSICAL_MACHINES = 1


# # ========================================
# # DATABASE CONNECTION
# # ========================================

# def get_connection():

#     conn = sqlite3.connect(DB_PATH, timeout=30)
#     conn.row_factory = sqlite3.Row

#     return conn


# # ========================================
# # CREATE DATABASE TABLE
# # ========================================

# def create_table():

#     conn = get_connection()
#     cursor = conn.cursor()

#     cursor.execute("""
#         CREATE TABLE IF NOT EXISTS cutting_events (

#             id INTEGER PRIMARY KEY AUTOINCREMENT,

#             cutting_number INTEGER,

#             machine_id INTEGER,

#             frame_number INTEGER,

#             video_time_seconds REAL,

#             video_time TEXT,

#             detected_at TEXT

#         )
#     """)

#     conn.commit()
#     conn.close()


# # ========================================
# # AUTOMATIC JSON TO SQLITE SYNC
# # ========================================

# def sync_json_to_db():

#     if not os.path.exists(JSON_PATH):

#         print("JSON FILE NOT FOUND:", JSON_PATH)

#         return 0

#     try:

#         with open(JSON_PATH, "r", encoding="utf-8") as file:

#             data = json.load(file)

#     except (json.JSONDecodeError, OSError) as error:

#         print("JSON READ ERROR:", error)

#         return 0

#     events = data.get("cutting_events", [])

#     if not isinstance(events, list):

#         print("INVALID JSON STRUCTURE")

#         return 0

#     conn = get_connection()
#     cursor = conn.cursor()

#     inserted_count = 0

#     try:

#         for event in events:

#             try:

#                 values = (

#                     int(event["cutting_number"]),

#                     int(event["machine_id"]),

#                     int(event["frame_number"]),

#                     float(event["video_time_seconds"]),

#                     str(event["video_time"]),

#                     str(event["detected_at"])

#                 )

#             except (KeyError, TypeError, ValueError):

#                 print("INVALID EVENT:", event)

#                 continue

#             # CHECK DUPLICATE RECORD

#             cursor.execute("""

#                 SELECT id

#                 FROM cutting_events

#                 WHERE cutting_number = ?

#                 AND machine_id = ?

#                 AND frame_number = ?

#                 AND video_time_seconds = ?

#                 AND video_time = ?

#                 AND detected_at = ?

#                 LIMIT 1

#             """, values)

#             existing = cursor.fetchone()

#             # INSERT ONLY NEW RECORD

#             if existing is None:

#                 cursor.execute("""

#                     INSERT INTO cutting_events (

#                         cutting_number,

#                         machine_id,

#                         frame_number,

#                         video_time_seconds,

#                         video_time,

#                         detected_at

#                     )

#                     VALUES (?, ?, ?, ?, ?, ?)

#                 """, values)

#                 inserted_count += 1

#         conn.commit()

#     except sqlite3.Error as error:

#         conn.rollback()

#         print("DATABASE ERROR:", error)

#         inserted_count = 0

#     finally:

#         conn.close()

#     if inserted_count > 0:

#         print("NEW CUTTING RECORDS INSERTED:", inserted_count)

#     return inserted_count


# # ========================================
# # HOME PAGE
# # ========================================

# @app.route("/")
# def home():

#     return render_template("index.html")


# # ========================================
# # BACKEND HEALTH CHECK
# # ========================================

# @app.route("/api/health")
# def health():

#     sync_json_to_db()

#     return jsonify({

#         "status": "online",

#         "database": os.path.exists(DB_PATH),

#         "project": "Factory Machine Monitoring"

#     })


# # ========================================
# # DASHBOARD SUMMARY
# # ========================================

# @app.route("/api/summary")
# def summary():

#     sync_json_to_db()

#     conn = get_connection()
#     cursor = conn.cursor()

#     cursor.execute("""

#         SELECT COUNT(*) AS total_cutting

#         FROM cutting_events

#     """)

#     total = cursor.fetchone()["total_cutting"]

#     conn.close()

#     return jsonify({

#         "total_cutting": total,

#         "total_machines": TOTAL_PHYSICAL_MACHINES

#     })


# # ========================================
# # CUTTING HISTORY
# # ========================================

# @app.route("/api/cutting-events")
# def cutting_events():

#     sync_json_to_db()

#     conn = get_connection()
#     cursor = conn.cursor()

#     cursor.execute("""

#         SELECT

#             id,

#             cutting_number,

#             machine_id,

#             frame_number,

#             video_time_seconds,

#             video_time,

#             detected_at

#         FROM cutting_events

#         ORDER BY id

#     """)

#     rows = cursor.fetchall()

#     conn.close()

#     return jsonify([dict(row) for row in rows])


# # ========================================
# # MACHINE TRACKING REPORT
# # ========================================

# @app.route("/api/machine-summary")
# def machine_summary():

#     sync_json_to_db()

#     conn = get_connection()
#     cursor = conn.cursor()

#     cursor.execute("""

#         SELECT

#             machine_id AS track_id,

#             COUNT(*) AS total_cutting

#         FROM cutting_events

#         GROUP BY machine_id

#         ORDER BY machine_id

#     """)

#     rows = cursor.fetchall()

#     conn.close()

#     return jsonify({

#         "physical_machine_count": TOTAL_PHYSICAL_MACHINES,

#         "tracking_ids": [

#             dict(row) for row in rows

#         ]

#     })


# # ========================================
# # START FLASK SERVER
# # ========================================

# if __name__ == "__main__":

#     create_table()

#     print("======================================")
#     print("FACTORY MACHINE MONITORING BACKEND")
#     print("======================================")

#     print("DATABASE:", DB_PATH)

#     print("JSON FILE:", JSON_PATH)

#     print("PHYSICAL MACHINES:", TOTAL_PHYSICAL_MACHINES)

#     # SYNC EXISTING JSON DATA

#     inserted = sync_json_to_db()

#     print("STARTUP NEW RECORDS INSERTED:", inserted)

#     print("SERVER: http://127.0.0.1:5000")

#     app.run(

#         host="127.0.0.1",

#         port=5000,

#         debug=False

#     )





from flask import Flask, jsonify, render_template, request, Response
import sqlite3
import os
import time
import sys
import subprocess
import threading
from werkzeug.utils import secure_filename
from dotenv import load_dotenv

app = Flask(__name__)

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(PROJECT_ROOT, ".env"))
DB_PATH = os.path.join(APP_DIR, "data", "factory_monitoring.db")

TOTAL_PHYSICAL_MACHINES = 1
MACHINE_STATUS_STALE_AFTER_SECONDS = 35
machine_status_data = {
    "status": "offline",
    "count": 0,
    "timestamp": None
}
machine_status_last_seen = 0.0
processor_process = None
processor_source = ""
processor_lock = threading.Lock()
UPLOAD_DIR = os.path.join(APP_DIR, "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)
FRAME_PATH = os.path.join(APP_DIR, "data", "factory_preview.jpg")


def get_connection():

    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row

    return conn


def get_latest_run(cursor):

    cursor.execute("""
        SELECT recording_id
        FROM recording_runs
        ORDER BY started_at DESC, rowid DESC
        LIMIT 1
    """)

    row = cursor.fetchone()

    return row["recording_id"] if row else None


@app.route("/")
def home():

    return render_template("index.html")


@app.route("/api/health")
def health():

    return jsonify({
        "status": "online",
        "database": os.path.exists(DB_PATH),
        "project": "Factory Machine Monitoring"
    })


@app.route("/api/machine-status", methods=["GET", "POST"])
def machine_status():
    global machine_status_last_seen

    if request.method == "POST":
        payload = request.get_json(silent=True)

        if not isinstance(payload, dict):
            return jsonify({"error": "Expected a JSON object"}), 400

        status = payload.get("status")
        count = payload.get("count")
        timestamp = payload.get("timestamp")

        if status not in ("running", "offline"):
            return jsonify({"error": "status must be running or offline"}), 400

        if isinstance(count, bool) or not isinstance(count, int) or count < 0:
            return jsonify({"error": "count must be a non-negative integer"}), 400

        if not isinstance(timestamp, str) or not timestamp:
            return jsonify({"error": "timestamp must be a non-empty string"}), 400

        machine_status_data.update({
            "status": status,
            "count": count,
            "timestamp": timestamp
        })
        machine_status_last_seen = time.monotonic()

    response_data = dict(machine_status_data)
    if time.monotonic() - machine_status_last_seen > MACHINE_STATUS_STALE_AFTER_SECONDS:
        response_data["status"] = "offline"

    return jsonify(response_data)


@app.route("/api/summary")
def summary():

    conn = get_connection()
    cursor = conn.cursor()

    run_id = get_latest_run(cursor)

    total = 0

    if run_id:

        cursor.execute("""
            SELECT COUNT(*) AS total_cutting
            FROM cutting_events
            WHERE recording_id = ?
        """, (run_id,))

        total = cursor.fetchone()["total_cutting"]

    conn.close()

    return jsonify({
        "recording_id": run_id,
        "total_cutting": total,
        "total_machines": TOTAL_PHYSICAL_MACHINES
    })


@app.route("/api/cutting-events")
def cutting_events():

    conn = get_connection()
    cursor = conn.cursor()

    run_id = get_latest_run(cursor)

    rows = []

    if run_id:

        cursor.execute("""
            SELECT
                id,
                cutting_number,
                machine_id,
                frame_number,
                video_time_seconds,
                video_time,
                detected_at,
                recording_id
            FROM cutting_events
            WHERE recording_id = ?
            ORDER BY id DESC
        """, (run_id,))

        rows = cursor.fetchall()

    conn.close()

    return jsonify([
        dict(row) for row in rows
    ])


@app.route("/api/machine-summary")
def machine_summary():

    conn = get_connection()
    cursor = conn.cursor()

    run_id = get_latest_run(cursor)

    rows = []

    if run_id:

        cursor.execute("""
            SELECT
                machine_id AS track_id,
                COUNT(*) AS total_cutting
            FROM cutting_events
            WHERE recording_id = ?
            GROUP BY machine_id
            ORDER BY machine_id
        """, (run_id,))

        rows = cursor.fetchall()

    conn.close()

    return jsonify({
        "recording_id": run_id,
        "physical_machine_count": TOTAL_PHYSICAL_MACHINES,
        "tracking_ids": [
            dict(row) for row in rows
        ]
    })


@app.route("/api/source/status")
def source_status():
    global processor_process
    with processor_lock:
        running = processor_process is not None and processor_process.poll() is None
        source = processor_source
        exit_code = None if processor_process is None else processor_process.poll()
    return jsonify({
        "running": running,
        "source": source,
        "exit_code": exit_code,
    })


@app.route("/api/source/start", methods=["POST"])
def start_source():
    global processor_process, processor_source

    source = ""
    if request.content_type and request.content_type.startswith("multipart/form-data"):
        video = request.files.get("video")
        if video is None or not video.filename:
            return jsonify({"error": "Choose a video file"}), 400
        allowed_extensions = {".mp4", ".avi", ".mov", ".mkv", ".webm"}
        filename = secure_filename(video.filename)
        extension = os.path.splitext(filename)[1].lower()
        if extension not in allowed_extensions:
            return jsonify({"error": "Supported video formats: MP4, AVI, MOV, MKV, WEBM"}), 400
        source = os.path.join(UPLOAD_DIR, filename)
        video.save(source)
    else:
        payload = request.get_json(silent=True) or {}
        source = str(payload.get("url", "")).strip()
        if not source:
            return jsonify({"error": "Enter an RTSP or HTTP camera URL"}), 400
        if not source.lower().startswith(("rtsp://", "rtsps://", "http://", "https://")):
            return jsonify({"error": "Source must start with rtsp://, rtsps://, http:// or https://"}), 400

    with processor_lock:
        if processor_process is not None and processor_process.poll() is None:
            return jsonify({"error": "Stop the current video source before starting another"}), 409

        env = os.environ.copy()
        env["FACTORY_API_URL"] = "http://127.0.0.1:5002/api/machine-status"
        processor = subprocess.Popen(
            [
                sys.executable,
                os.path.join(APP_DIR, "human.py"),
                "--source",
                source,
                "--api-url",
                env["FACTORY_API_URL"],
                "--frame-output",
                FRAME_PATH,
            ],
            cwd=APP_DIR,
            env=env,
        )
        processor_process = processor
        processor_source = source

    return jsonify({"success": True, "source": source, "pid": processor.pid})


@app.route("/api/source/start-configured", methods=["POST"])
def start_configured_source():
    global processor_process, processor_source
    source = os.environ.get("FACTORY_RTSP_URL", "").strip()
    if not source:
        return jsonify({"error": "No saved FACTORY_RTSP_URL is configured"}), 400

    with processor_lock:
        if processor_process is not None and processor_process.poll() is None:
            return jsonify({"error": "Stop the current video source before starting another"}), 409

        env = os.environ.copy()
        env["FACTORY_API_URL"] = "http://127.0.0.1:5002/api/machine-status"
        processor = subprocess.Popen(
            [
                sys.executable,
                os.path.join(APP_DIR, "human.py"),
                "--source",
                source,
                "--api-url",
                env["FACTORY_API_URL"],
                "--frame-output",
                FRAME_PATH,
            ],
            cwd=APP_DIR,
            env=env,
        )
        processor_process = processor
        processor_source = "Saved RTSP camera"

    return jsonify({"success": True, "source": "Saved RTSP camera", "pid": processor.pid})


@app.route("/api/source/feed")
def source_feed():
    def generate():
        while True:
            if os.path.exists(FRAME_PATH):
                try:
                    with open(FRAME_PATH, "rb") as frame_file:
                        frame = frame_file.read()
                    yield (
                        b"--frame\r\n"
                        b"Content-Type: image/jpeg\r\n\r\n"
                        + frame
                        + b"\r\n"
                    )
                except OSError:
                    pass
            time.sleep(0.1)

    return Response(
        generate(),
        mimetype="multipart/x-mixed-replace; boundary=frame",
    )


@app.route("/api/source/stop", methods=["POST"])
def stop_source():
    global processor_process, processor_source
    with processor_lock:
        if processor_process is None or processor_process.poll() is not None:
            processor_process = None
            processor_source = ""
            return jsonify({"success": True, "message": "No source is running"})
        processor_process.terminate()
        processor_process.wait(timeout=5)
        processor_process = None
        processor_source = ""
    return jsonify({"success": True, "message": "Video source stopped"})


if __name__ == "__main__":

    print("======================================")
    print("FACTORY MACHINE MONITORING BACKEND")
    print("======================================")
    print("DATABASE:", DB_PATH)
    print("SERVER: http://127.0.0.1:5000")

    app.run(
        host="127.0.0.1",
        port=int(os.environ.get("FACTORY_API_PORT", "5000")),
        debug=False
    )
