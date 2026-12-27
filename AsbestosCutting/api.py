
from flask import Flask, jsonify
import sqlite3
import os
from dotenv import load_dotenv

app = Flask(__name__)

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(PROJECT_ROOT, ".env"))
DB_PATH = os.path.join(APP_DIR, "data", "asbestos_cutting.db")


# HOME PAGEha 
@app.route('/')
def home():
    return "ASBESTOS CUTTING API IS RUNNING!"


# GET ALL CUTTING RECORDS
@app.route('/api/cuts', methods=['GET'])
def get_cuts():

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    cursor = conn.cursor()

    cursor.execute("""
        SELECT *
        FROM cutting_records
        ORDER BY sheet_number
    """)

    rows = cursor.fetchall()

    records = [dict(row) for row in rows]

    conn.close()

    return jsonify({
        "status": "success",
        "total_sheets_cut": len(records),
        "cuts": records
    })


if __name__ == '__main__':

    app.run(
        host='127.0.0.1',
        port=int(os.environ.get("ASBESTOS_API_PORT", "5001")),
        debug=False
    )
