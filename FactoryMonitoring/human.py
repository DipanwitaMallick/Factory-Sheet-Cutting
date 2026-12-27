import json   #Python-এ import json ব্যবহার করা হয় JSON (JavaScript Object Notation) format-এর data read, write এবং manage করার জন্য।
import os   #.env file খুঁজে বের করা এবং RTSP URL পড়ার জন্য। 1. To read the RTSP URL from environment variables.
#2. To check whether a file or folder exists.
#3. To create or manage directories.
#4. To work with file paths.
import sqlite3 #To create database tables,create sql database
import time  #to manage time-related operations.
import argparse
import requests  #HTTP request পাঠানো এবং API-এর মাধ্যমে এক server থেকে অন্য server-এ data আদান-প্রদান করার জন্য ব্যবহার করা হয়।
from datetime import datetime  #from datetime import datetime Python-এ বর্তমান date এবং time (তারিখ ও সময়) পাওয়ার জন্য ব্যবহার করা হয়।
from collections import deque  #একটি list-এর মতো data structure তৈরি করার জন্য ব্যবহার করা হয়, যেখানে সহজে data add এবং remove করা যায়।
import cv2   #Python-এ OpenCV library ব্যবহার করার জন্য লেখা হয়।
import numpy as np #গাণিতিক হিসাব (Mathematical Operations) এবং Array ও Matrix নিয়ে কাজ করার জন্য।2. ছবির Pixel Value নিয়ে কাজ করতে।
#3. Array তৈরি এবং পরিবর্তন করতে
import supervision as sv #supervision লাইব্রেরি ব্যবহার করি YOLO-এর Detection Result-কে সহজে Visualize, Annotate এবং Track করার জন্য 1. Bounding Box: Detected Person-এর চারপাশে Box তৈরি করতে।
#2. Label: Person-এর নাম বা Class Label দেখাতে
from ultralytics import YOLO #YOLO (You Only Look Once) Model Load করা, Train করা এবং Object Detection করার জন্য।
from dotenv import load_dotenv #.env ফাইল থেকে Environment Variables Load করার জন্য।


# =========================================
# 1. qIGURATION
# =========================================

APP_DIR = os.path.dirname(os.path.abspath(__file__)) #বর্তমান Python ফাইলটি কোন Folder-এ আছে, তার Path বের করে
PROJECT_ROOT = os.path.dirname(APP_DIR) #Gets the main project folder path.
load_dotenv(os.path.join(PROJECT_ROOT, ".env"))#.env ফাইল থেকে Environment Variables Load করে।
DATA_DIR = os.path.join(APP_DIR, "data")#Project-এর Data রাখার জন্য Folder-এর Path তৈরি করে

parser = argparse.ArgumentParser()
parser.add_argument("--source", default="")
parser.add_argument("--api-url", default="")
parser.add_argument("--frame-output", default="")
args = parser.parse_args()

JSON_PATH = os.path.join(DATA_DIR, "cut_log.json")#Defines the path of the JSON file that stores cutting records.
DB_PATH = os.path.join(DATA_DIR, "factory_monitoring.db")#Defines the SQLite database file path.
MODEL_PATH = os.path.join(PROJECT_ROOT, "models", "segmentation.pt")
RTSP_URL = args.source.strip() or os.environ.get("FACTORY_RTSP_URL", "").strip()

if not RTSP_URL:
    raise RuntimeError(
        "Provide a video file or RTSP/HTTP URL as the processing source."
    )

RUN_ID = datetime.now().astimezone().strftime("%Y%m%d_%H%M%S")
VIDEO_PATH = RTSP_URL
model = YOLO(MODEL_PATH)
HUMAN_MODEL_PATH = os.path.join(PROJECT_ROOT, "yolo11n.pt")
human_model = YOLO(HUMAN_MODEL_PATH)
HUMAN_CONF = 0.25
HUMAN_IOU = 0.45
HUMAN_IMGSZ = 1280
MACHINE_PERSON_OVERLAP = 0.95


def calculate_iou(box_a, box_b):#দুটি Bounding Box-এর মধ্যে কতটা Overlap হয়েছে তা হিসাব করার Function।
    ax1, ay1, ax2, ay2 = box_a
    bx1, by1, bx2, by2 = box_b #Gets the coordinates of two bounding boxes

    intersection_x1 = max(ax1, bx1)
    intersection_y1 = max(ay1, by1)
    intersection_x2 = min(ax2, bx2)
    intersection_y2 = min(ay2, by2) #Finds the overlapping region between two boxes.

    intersection_width = max(0, intersection_x2 - intersection_x1)
    intersection_height = max(0, intersection_y2 - intersection_y1)
    intersection_area = intersection_width * intersection_height

    box_a_area = max(1, (ax2 - ax1) * (ay2 - ay1))
    box_b_area = max(1, (bx2 - bx1) * (by2 - by1)) #Calculates the width and height of the overlapping area.
    union_area = box_a_area + box_b_area - intersection_area 

    return intersection_area / union_area if union_area else 0.0 #দুটি Box-এর Overlap-এর অনুপাত Return করে


def open_rtsp_capture():
    if RTSP_URL.lower().startswith(("rtsp://", "rtsps://", "http://", "https://")):
        capture = cv2.VideoCapture(RTSP_URL, cv2.CAP_FFMPEG)
        capture.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    else:
        capture = cv2.VideoCapture(RTSP_URL)
    return capture #OpenCV ও FFmpeg ব্যবহার করে Live RTSP Camera-এর সঙ্গে Connect করার Function।


cap = open_rtsp_capture() #RTSP Camera Stream Open করে।
cv2.namedWindow(
    "Factory Machine Cutting Detection",
    cv2.WINDOW_NORMAL
)  #Video দেখানোর জন্য একটি Window তৈরি করে, যেটির Size পরিবর্তন করা যায়।

if not cap.isOpened():
    print("WARNING: RTSP stream is not open yet; will keep retrying.")


frame_number = 0

fps = cap.get(cv2.CAP_PROP_FPS)

if not fps or fps <= 0:
    fps = 25.0


# =========================================
# 2. DATABASE
# =========================================

def get_connection(): #Connects to the database.
    return sqlite3.connect(DB_PATH, timeout=30) #Python-কে SQLite Database-এর সঙ্গে Connect করে


def create_database():

    conn = get_connection() #Creates a database table to store human detection records.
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
    """)  #Creates a database table to store detection records.

    cursor.execute("PRAGMA table_info(cutting_events)")
    columns = [row[1] for row in cursor.fetchall()] #Checks all existing columns in the database table.

    if "recording_id" not in columns:
        cursor.execute("""
            ALTER TABLE cutting_events
            ADD COLUMN recording_id TEXT
        """)  #Recording ID Column না থাকলে নতুন Column যোগ করে।

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS recording_runs (
            recording_id TEXT PRIMARY KEY,
            started_at TEXT,
            video_path TEXT
        )
    """) #প্রতিটি Recording Session-এর তথ্য সংরক্ষণ করে।

    cursor.execute("""
        INSERT INTO recording_runs (
            recording_id,
            started_at,
            video_path
        )
        VALUES (?, ?, ?)  
    """, (                    #Recording ID, শুরু হওয়ার সময় এবং Video Path Save করে
        RUN_ID,
        datetime.now().astimezone().isoformat(timespec="seconds"),
        VIDEO_PATH
    ))

    conn.commit()
    conn.close()  #Saves changes and closes the database connection.


def save_to_database(event):  #নতুন Detection Event Database-এ Save করে।

    conn = get_connection()

    try:

        cursor = conn.cursor()     #Database-এর সঙ্গে Connect করে এবং Query চালানোর জন্য Cursor তৈরি করে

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

        return True  #ecord Save করে এবং সফল হলে True Return করে।

    except sqlite3.Error as error:

        conn.rollback()
        print("SQLITE ERROR:", error)

        return False  #Handles database errors and cancels unsuccessful changes

    finally:
        conn.close()  #Always closes the database connection.


# =========================================
# 3. CREATE NEW RECORDING
# =========================================

create_database()  #Creates the database and required tables.

# Every new run starts its own count from zero.
total_count = 0
API_URL = args.api_url.strip() or os.environ.get("FACTORY_API_URL", "").strip() or (
    "http://127.0.0.1:5002/api/machine-status"
)

last_api_send = time.monotonic() #API পাঠানোর সময়ের হিসাব রাখার জন্য Starting Time সংরক্ষণ করে।
previous_api_count = None  #Stores the previous API count.
unchanged_count_checks = 0  #Counts how many consecutive checks have the same count.

cutting_events = []  #Creates an empty list to store cutting events.

print("======================================")
print("NEW RECORDING STARTED")
print("RECORDING ID:", RUN_ID)
print("STARTING COUNT:", total_count)
print("======================================")

if not API_URL:
    print("API disabled: set the FACTORY_API_URL environment variable.")
    #API URL না থাকলে একটি Message দেখায়।

def create_status_payload(current_count, previous_count, unchanged_checks):
    #Machine Status, Count এবং Timestamp দিয়ে API Payload তৈরি করে

    # Count consecutive API polls where no new cutting was detected.
    if previous_count is not None and current_count == previous_count:
        unchanged_checks += 1
    else:
        unchanged_checks = 0
    #বর্তমান Count এবং আগের Count একই হলে Counter বাড়ায়, আলাদা হলে আবার শূন্য করে।
    # The machine remains online while frames are being processed.
    # Cutting activity is represented by the count, not by machine availability.
    machine_status = "running"
   #Count একই থাকলে Offline এবং Count পরিবর্তন হলে Running দেখায়
    payload = {
        "status": machine_status,
        "count": current_count,
        "timestamp": datetime.now().astimezone().isoformat(
            timespec="seconds"
        )
    }
  #Status, Count এবং বর্তমান Date ও Time দিয়ে একটি Dictionary তৈরি করে।
    return payload, unchanged_checks
  #PI Payload এবং Unchanged Counter Return করে।

# =========================================
# 4. JSON SAVE  #এই Code-এর কাজ হলো Machine Detection-এর সমস্ত Data JSON File-এ Save করা এবং Live Update করা।
# =========================================

def save_json_live():  #Live Detection-এর Data JSON File-এ Save করার জন্য Function তৈরি করে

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
   #Project-এর তথ্য এবং Detection Record একসঙ্গে Dictionary-তে রাখে
    temp_path = JSON_PATH + ".tmp"

    with open(temp_path, "w", encoding="utf-8") as file: #Temporary File-টি Write Mode-এ Open করে।
        json.dump(
            final_data,
            file,
            indent=4,
            ensure_ascii=False
        ) #Dictionary-কে JSON Format-এ Convert করে File-এ Save করে

    os.replace(temp_path, JSON_PATH) #পুরোনো JSON File-কে নতুন Updated File দিয়ে Replace করে


save_json_live() #Calls the function to save the JSON data.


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
        if not RTSP_URL.lower().startswith(("rtsp://", "rtsps://", "http://", "https://")):
            print("Video processing completed.")
            break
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
        conf=0.35,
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
    # =====================================
    # HUMAN DETECTION
    # =====================================

    human_results = human_model.predict(
        source=frame,
        classes=[0],
        conf=HUMAN_CONF,
        iou=HUMAN_IOU,
        imgsz=HUMAN_IMGSZ,
        augment=False,
        max_det=300,
        verbose=False
    )[0]

    human_count = 0
    machine_boxes = detections.xyxy if detections is not None else np.empty((0, 4))

    if human_results.boxes is not None:
        for box in human_results.boxes:

            x1, y1, x2, y2 = map(
                int, box.xyxy[0].tolist()
            )

            human_box = (x1, y1, x2, y2)
            overlaps_machine = any(
                calculate_iou(human_box, tuple(map(int, machine_box))) >= MACHINE_PERSON_OVERLAP
                for machine_box in machine_boxes
            )
            if overlaps_machine:
                continue

            human_count += 1

            # Green bounding box
            cv2.rectangle(
                output,
                (x1, y1),
                (x2, y2),
                (0, 255, 0),
                2
            )

            # Human label
            cv2.putText(
                output,
                "PERSON",
                (x1, max(25, y1 - 10)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                (0, 255, 0),
                2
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
    cv2.putText(
        output,
        f"HUMAN COUNT: {human_count}",
        (30, 90),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.8,
        (0, 255, 0),
        2
    )

    if args.frame_output:
        os.makedirs(os.path.dirname(args.frame_output), exist_ok=True)
        temp_frame = os.path.join(
            os.path.dirname(args.frame_output),
            "factory_preview_writing.jpg",
        )
        if cv2.imwrite(temp_frame, output):
            os.replace(temp_frame, args.frame_output)
    else:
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



