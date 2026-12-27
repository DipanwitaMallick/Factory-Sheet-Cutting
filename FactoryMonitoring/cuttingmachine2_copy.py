import json
import os
import sqlite3
import time
import requests
from datetime import datetime
from collections import deque
import cv2
import numpy as np
import supervision as sv
from ultralytics import YOLO
from dotenv import load_dotenv


# =========================================
# 1. CONFIGURATION
# =========================================

APP_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(APP_DIR)
load_dotenv(os.path.join(PROJECT_ROOT, ".env"))
DATA_DIR = os.path.join(APP_DIR, "data")
MODEL_PATH = os.path.join(PROJECT_ROOT, "models", "segmentation.pt")

JSON_PATH = os.path.join(DATA_DIR, "cut_log.json")
DB_PATH = os.path.join(DATA_DIR, "factory_monitoring.db")

RUN_ID = datetime.now().astimezone().strftime("%Y%m%d_%H%M%S")

model = YOLO(MODEL_PATH)

cap = cv2.VideoCapture(VIDEO_PATH)

MODEL_PATH = os.path.join(BASE_DIR, "segmentation.pt")

# LIVE RTSP CAMERA
RTSP_URL = os.environ.get("FACTORY_RTSP_URL", "").strip()
if not RTSP_URL:
    raise RuntimeError("Set FACTORY_RTSP_URL in the project .env file.")
VIDEO_PATH = RTSP_URL

RUN_ID = datetime.now().astimezone().strftime("%Y%m%d_%H%M%S")

model = YOLO(MODEL_PATH)

def open_rtsp_capture():
    capture = cv2.VideoCapture(RTSP_URL, cv2.CAP_FFMPEG)
    capture.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    return capture


cap = open_rtsp_capture()

if not cap.isOpened():
    print("WARNING: RTSP stream is not open yet; will keep retrying.")


frame_number = 0

fps = cap.get(cv2.CAP_PROP_FPS)

if not fps or fps <= 0:
    fps = 25.0


# =========================================
# 2. DATABASE
# =========================================

def get_connection():
    return sqlite3.connect(DB_PATH, timeout=30)


def create_database():

    conn = get_connection()
    cursor = conn.cursor()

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

    cursor.execute("PRAGMA table_info(cutting_events)")
    columns = [row[1] for row in cursor.fetchall()]

    if "recording_id" not in columns:
        cursor.execute("""
            ALTER TABLE cutting_events
            ADD COLUMN recording_id TEXT
        """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS recording_runs (
            recording_id TEXT PRIMARY KEY,
            started_at TEXT,
            video_path TEXT
        )
    """)

    cursor.execute("""
        INSERT INTO recording_runs (
            recording_id,
            started_at,
            video_path
        )
        VALUES (?, ?, ?)
    """, (
        RUN_ID,
        datetime.now().astimezone().isoformat(timespec="seconds"),
        VIDEO_PATH
    ))

    conn.commit()
    conn.close()


def save_to_database(event):

    conn = get_connection()

    try:

        cursor = conn.cursor()

        cursor.execute("""
            INSERT INTO cutting_events (
                cutting_number,
                machine_id,
                frame_number,
                video_time_seconds,
                video_time,
                detected_at,
                recording_id
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            event["cutting_number"],
            event["machine_id"],
            event["frame_number"],
            event["video_time_seconds"],
            event["video_time"],
            event["detected_at"],
            event["recording_id"]
        ))

        conn.commit()

        # print("NEW SQLITE RECORD INSERTED:", event)

        return True

    except sqlite3.Error as error:

        conn.rollback()
        print("SQLITE ERROR:", error)

        return False

    finally:
        conn.close()


# =========================================
# 3. CREATE NEW RECORDING
# =========================================

create_database()

# Every new run starts its own count from zero.
total_count = 0
API_URL = os.environ.get("FACTORY_API_URL", "").strip() or (
    "http://127.0.0.1:5000/api/machine-status"
)

last_api_send = time.monotonic()
previous_api_count = None
unchanged_count_checks = 0

cutting_events = []

print("======================================")
print("NEW RECORDING STARTED")
print("RECORDING ID:", RUN_ID)
print("STARTING COUNT:", total_count)
print("======================================")

if not API_URL:
    print("API disabled: set the FACTORY_API_URL environment variable.")

def create_status_payload(current_count, previous_count, unchanged_checks):

    # Count consecutive 5-second checks where no new cutting was detected.
    if previous_count is not None and current_count == previous_count:
        unchanged_checks += 1
    else:
        unchanged_checks = 0

    # Two consecutive unchanged checks => offline (no cutting detected).
    machine_status = "offline" if unchanged_checks >= 2 else "running"

    payload = {
        "status": machine_status,
        "count": current_count,
        "timestamp": datetime.now().astimezone().isoformat(
            timespec="seconds"
        )
    }

    return payload, unchanged_checks


# =========================================
# 4. JSON SAVE
# =========================================

def save_json_live():

    final_data = {
        "project": "Factory Machine Monitoring System",
        "model": "segmentation.pt",
        "video": VIDEO_PATH,
        "recording_id": RUN_ID,
        "processing_date": datetime.now().astimezone().isoformat(
            timespec="seconds"
        ),
        "total_cutting_count": total_count,
        "total_cutting_events": len(cutting_events),
        "cutting_events": cutting_events
    }

    temp_path = JSON_PATH + ".tmp"

    with open(temp_path, "w", encoding="utf-8") as file:
        json.dump(
            final_data,
            file,
            indent=4,
            ensure_ascii=False
        )

    os.replace(temp_path, JSON_PATH)


save_json_live()


# =========================================
# 5. ANNOTATORS
# =========================================

mask_annotator = sv.MaskAnnotator()
polygon_annotator = sv.PolygonAnnotator()


# =========================================
# 6. MOVEMENT SETTINGS
# =========================================

MOVE_DISTANCE = 5
STOP_RANGE = 2.5
STOP_FRAMES = 12
SMOOTH_ALPHA = 0.65
RESET_DISTANCE = 8

machine_data = {}


# =========================================
# 7. MAIN VIDEO LOOP
# =========================================

while True:

    now = time.monotonic()
    if now - last_api_send >= 20:
        payload, unchanged_count_checks = create_status_payload(
            total_count,
            previous_api_count,
            unchanged_count_checks
        )

        if API_URL:
            try:
                response = requests.post(API_URL, json=payload, timeout=10)
                response.raise_for_status()
                print("API payload sent:", payload)
            except requests.RequestException as error:
                print("API request failed:", error)

        # Save the count after checking the current count.
        previous_api_count = total_count
        last_api_send = now

    ret, frame = cap.read()

    if not ret:
        print("No frame received from RTSP stream; reconnecting in 2 seconds.")
        cap.release()
        time.sleep(2)
        cap = open_rtsp_capture()
        continue

    frame_number += 1

    results = model.track(
        frame,
        persist=True,
        tracker="bytetrack.yaml",
        conf=0.83,
        imgsz=640,
        verbose=False
    )[0]

    detections = sv.Detections.from_ultralytics(results)

    output = mask_annotator.annotate(
        scene=frame.copy(),
        detections=detections
    )

    output = polygon_annotator.annotate(
        scene=output,
        detections=detections
    )

    if (
        results.masks is not None
        and detections.tracker_id is not None
    ):

        for polygon, track_id in zip(
            results.masks.xy,
            detections.tracker_id
        ):

            if track_id is None or len(polygon) == 0:
                continue

            track_id = int(track_id)

            # Find bottom polygon point
            min_y = polygon[:, 1].min()
            max_y = polygon[:, 1].max()

            bottom_band = max(
                5,
                (max_y - min_y) * 0.03
            )

            bottom_points = polygon[
                polygon[:, 1] >= max_y - bottom_band
            ]

            if len(bottom_points) == 0:
                continue

            middle_x = np.median(bottom_points[:, 0])

            selected_index = np.argmin(
                np.abs(bottom_points[:, 0] - middle_x)
            )

            point_x = int(bottom_points[selected_index, 0])
            raw_y = float(bottom_points[selected_index, 1])

            # Initialize machine
            if track_id not in machine_data:

                machine_data[track_id] = {
                    "smooth_y": raw_y,
                    "start_y": raw_y,
                    "max_y": raw_y,
                    "phase": "READY",
                    "history": deque(maxlen=STOP_FRAMES)
                }

            data = machine_data[track_id]

            # Smooth point position
            old_y = data["smooth_y"]

            smooth_y = (
                SMOOTH_ALPHA * raw_y
                + (1 - SMOOTH_ALPHA) * old_y
            )

            data["smooth_y"] = smooth_y
            data["history"].append(smooth_y)

            # Downward movement detection
            if data["phase"] == "READY":

                downward_distance = (
                    smooth_y - data["start_y"]
                )

                if downward_distance >= MOVE_DISTANCE:

                    data["phase"] = "MOVING DOWN"
                    data["max_y"] = smooth_y

                    data["history"].clear()
                    data["history"].append(smooth_y)

                    print(
                        f"Machine {track_id}: MOVING DOWN"
                    )

            # Stop detection
            elif data["phase"] == "MOVING DOWN":

                data["max_y"] = max(
                    data["max_y"],
                    smooth_y
                )

                if len(data["history"]) == STOP_FRAMES:

                    point_range = (
                        max(data["history"])
                        - min(data["history"])
                    )

                    if point_range <= STOP_RANGE:

                        video_time_seconds = frame_number / fps

                        event = {
                            "cutting_number": total_count + 1,
                            "machine_id": track_id,
                            "frame_number": frame_number,
                            "video_time_seconds": round(
                                video_time_seconds, 2
                            ),
                            "video_time": datetime.utcfromtimestamp(
                                video_time_seconds
                            ).strftime("%H:%M:%S"),
                            "detected_at": datetime.now().astimezone().isoformat(
                                timespec="microseconds"
                            ),
                            "recording_id": RUN_ID
                        }

                        # Save to SQLite first
                        saved = save_to_database(event)

                        if saved:

                            total_count += 1
                            cutting_events.append(event)

                            data["phase"] = "READY FOR NEXT CUT"

                            try:
                                save_json_live()
                                print("JSON UPDATED SUCCESSFULLY")

                            except OSError as error:
                                print("JSON SAVE ERROR:", error)

                            # print("CUTTING DETECTED:", event)
                            # print("TOTAL NEW RECORDING CUTTING:", total_count)

                        else:

                            print(
                                "CUTTING NOT SAVED. WILL RETRY."
                            )

            # Reset for next cutting cycle
            elif data["phase"] == "READY FOR NEXT CUT":

                upward_distance = (
                    data["max_y"] - smooth_y
                )

                if upward_distance >= RESET_DISTANCE:

                    data["phase"] = "READY"
                    data["start_y"] = smooth_y
                    data["max_y"] = smooth_y
                    data["history"].clear()

                    print(
                        f"Machine {track_id}: READY FOR NEXT CUT"
                    )

            # Draw red point
            cv2.circle(
                output,
                (point_x, int(smooth_y)),
                8,
                (0, 0, 255),
                -1
            )

            cv2.putText(
                output,
                f"ID: {track_id} {data['phase']}",
                (point_x + 15, int(smooth_y)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                (0, 255, 255),
                2
            )

            downward_distance = (
                smooth_y - data["start_y"]
            )

            cv2.putText(
                output,
                f"Y: {smooth_y:.1f} DY: {downward_distance:.1f}",
                (30, 130 + track_id * 25),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.5,
                (255, 255, 255),
                1
            )

    cv2.putText(
        output,
        f"TOTAL CUTTING: {total_count}",
        (30, 50),
        cv2.FONT_HERSHEY_SIMPLEX,
        1,
        (0, 255, 0),
        2
    )

    cv2.imshow(
        "Factory Machine Cutting Detection",
        output
    )

    if cv2.waitKey(1) & 0xFF == ord("q"):
        break


# =========================================
# 8. RELEASE AND FINAL SAVE
# =========================================

cap.release()
cv2.destroyAllWindows()

save_json_live()

print("======================================")
print("VIDEO PROCESSING COMPLETED")
print("RECORDING ID:", RUN_ID)
print("FINAL NEW RECORDING COUNT:", total_count)
print("TOTAL NEW EVENTS:", len(cutting_events))
print("JSON:", JSON_PATH)
print("DATABASE:", DB_PATH)
print("======================================")


