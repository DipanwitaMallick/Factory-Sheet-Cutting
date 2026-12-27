
import os
import cv2
import numpy as np
import time
from ultralytics import YOLO
from datetime import datetime
from dotenv import load_dotenv

# =====================================
# 1. LOAD TRAINED MODEL
# =====================================

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(PROJECT_ROOT, ".env"))
rtsp_url = os.environ.get("ASBESTOS_RTSP_URL", "").strip()
if not rtsp_url:
    raise RuntimeError(
        "Set ASBESTOS_RTSP_URL in the project .env file before starting."
    )

MODEL_PATH = os.path.join(PROJECT_ROOT, "models", "segmentation.pt")
HUMAN_MODEL_PATH = os.path.join(PROJECT_ROOT, "yolo11n.pt")
model = YOLO(MODEL_PATH)
human_model = YOLO(HUMAN_MODEL_PATH)
HUMAN_CONF = 0.25
HUMAN_IOU = 0.45
HUMAN_IMGSZ = 1280
MACHINE_PERSON_OVERLAP = 0.95


def calculate_iou(box_a, box_b):
    ax1, ay1, ax2, ay2 = box_a
    bx1, by1, bx2, by2 = box_b

    intersection_x1 = max(ax1, bx1)
    intersection_y1 = max(ay1, by1)
    intersection_x2 = min(ax2, bx2)
    intersection_y2 = min(ay2, by2)

    intersection_width = max(0, intersection_x2 - intersection_x1)
    intersection_height = max(0, intersection_y2 - intersection_y1)
    intersection_area = intersection_width * intersection_height

    box_a_area = max(1, (ax2 - ax1) * (ay2 - ay1))
    box_b_area = max(1, (bx2 - bx1) * (by2 - by1))
    union_area = box_a_area + box_b_area - intersection_area

    return intersection_area / union_area if union_area else 0.0

# =====================================
# 2. RTSP CAMERA
# =====================================

cap = cv2.VideoCapture(rtsp_url, cv2.CAP_FFMPEG)
cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
cv2.namedWindow(
    "MACHINE ASBESTOS CUTTING MONITOR",
    cv2.WINDOW_NORMAL
)

if not cap.isOpened():
    print("ERROR: Cannot connect to camera")
    exit()

print("Camera Connected Successfully!")

# =====================================
# 3. SETTINGS
# =====================================

CONFIDENCE = 0.50
IOU = 0.45

# Minimum vertical movement in pixels
MOVEMENT_THRESHOLD = 20

# =====================================
# 4. COUNTING VARIABLES
# =====================================

total_count = 0

machine_states = {}

# =====================================
# 5. MAIN LOOP
# =====================================

while True:

    ret, frame = cap.read()

    if not ret:
        print("Frame not received from RTSP stream; reconnecting.")
        cap.release()
        time.sleep(2)
        cap = cv2.VideoCapture(rtsp_url, cv2.CAP_FFMPEG)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        continue

    height, width = frame.shape[:2]

    # =================================
    # 6. YOLO MACHINE TRACKING
    # =================================

    results = model.track(
        source=frame,
        conf=CONFIDENCE,
        iou=IOU,
        imgsz=960,
        persist=True,
        tracker="bytetrack.yaml",
        verbose=False
    )

    result = results[0]

    boxes = result.boxes

    # =================================
    # 7. DETECT ONLY MACHINE
    # =================================

    if boxes is not None and len(boxes) > 0:

        coordinates = boxes.xyxy.cpu().numpy()
        confidences = boxes.conf.cpu().numpy()

        if boxes.id is not None:

            track_ids = boxes.id.int().cpu().tolist()

            for box, track_id, confidence in zip(
                coordinates, track_ids, confidences
            ):

                x1, y1, x2, y2 = map(int, box)

                # Machine bounding box centre
                center_x = (x1 + x2) // 2
                center_y = (y1 + y2) // 2

                # =================================
                # 8. BLUE MACHINE BOUNDING BOX
                # =================================

                cv2.rectangle(
                    frame,
                    (x1, y1),
                    (x2, y2),
                    (255, 0, 0),
                    3
                )

                cv2.putText(
                    frame,
                    "MACHINE",
                    (x1, max(25, y1 - 10)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.8,
                    (255, 0, 0),
                    2
                )

                # =================================
                # 9. YELLOW LINE BELOW MACHINE
                # =================================

                line_y = min(y2 + 20, height - 1)

                cv2.line(
                    frame,
                    (x1, line_y),
                    (x2, line_y),
                    (0, 255, 255),
                    3
                )

                # =================================
                # 10. MACHINE UP-DOWN MOVEMENT
                # =================================

                if track_id not in machine_states:

                    machine_states[track_id] = {
                        "reference_y": center_y,
                        "counted": False
                    }

                state = machine_states[track_id]

                reference_y = state["reference_y"]

                # Downward movement
                if (
                    center_y >= reference_y + MOVEMENT_THRESHOLD
                    and not state["counted"]
                ):

                    total_count += 1

                    state["counted"] = True

                    print(
                        "ASBESTOS CUT DETECTED!",
                        "Total Count:",
                        total_count
                    )

                # Upward movement: reset for next cycle
                elif (
                    center_y <= reference_y - MOVEMENT_THRESHOLD
                    and state["counted"]
                ):

                    state["counted"] = False

                    # Update reference after returning upward
                    state["reference_y"] = center_y

                # =================================
                # 11. SHOW TRACKING INFORMATION
                # =================================

                cv2.circle(
                    frame,
                    (center_x, center_y),
                    5,
                    (0, 0, 255),
                    -1
                )

                cv2.putText(
                    frame,
                    f"ID: {track_id}",
                    (x1, y2 + 45),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.6,
                    (255, 255, 255),
                    2
                )

    # =================================
    # 12. HUMAN DETECTION
    # =================================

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
    machine_boxes = boxes.cpu().numpy() if boxes is not None and len(boxes) > 0 else np.empty((0, 4))

    if human_results.boxes is not None:

        for box in human_results.boxes:

            x1, y1, x2, y2 = map(
                int,
                box.xyxy[0].cpu().numpy()
            )

            human_box = (x1, y1, x2, y2)
            overlaps_machine = any(
                calculate_iou(human_box, tuple(map(int, machine_box))) >= MACHINE_PERSON_OVERLAP
                for machine_box in machine_boxes
            )
            if overlaps_machine:
                continue

            human_count += 1

            cv2.rectangle(
                frame,
                (x1, y1),
                (x2, y2),
                (0, 255, 0),
                2
            )

            cv2.putText(
                frame,
                "PERSON",
                (x1, max(25, y1 - 10)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                (0, 255, 0),
                2
            )

    # =================================
    # 13. TOTAL CUTTING COUNT
    # =================================

    cv2.rectangle(
        frame,
        (10, 10),
        (480, 75),
        (0, 0, 0),
        -1
    )

    cv2.putText(
        frame,
        f"TOTAL ASBESTOS CUT: {total_count}",
        (20, 52),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.85,
        (0, 255, 0),
        2
    )
    cv2.putText(
        frame,
        f"HUMAN COUNT: {human_count}",
        (20, 95),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.75,
        (0, 255, 0),
        2
    )

    # =================================
    # 13. DATE AND TIME
    # =================================

    cv2.putText(
        frame,
        datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        (20, height - 20),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.6,
        (255, 255, 255),
        2
    )

    # =================================
    # 14. DISPLAY LIVE CAMERA
    # =================================

    cv2.imshow(
        "MACHINE ASBESTOS CUTTING MONITOR",
        frame
    )

    if cv2.waitKey(1) & 0xFF == ord("q"):
        break

# =====================================
# 15. RELEASE CAMERA
# =====================================

cap.release()
cv2.destroyAllWindows()

print("--------------------------------")
print("CAMERA STOPPED")
print("FINAL ASBESTOS CUT COUNT:", total_count)
print("--------------------------------")
