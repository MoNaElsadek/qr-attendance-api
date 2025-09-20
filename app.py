from flask import Flask, request, jsonify
import gspread
from oauth2client.service_account import ServiceAccountCredentials
import traceback
import time
import threading

app = Flask(__name__)

# ---------- ربط Google Sheets ----------
scope = [
    "https://spreadsheets.google.com/feeds",
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive.file",
    "https://www.googleapis.com/auth/drive"
]
creds = ServiceAccountCredentials.from_json_keyfile_name("creds.json", scope)

client = gspread.authorize(creds)

# ---------- المجموعات ----------
groups = {
    "أولى - الاحد 3": "1p6s7nL8USRZpsVyUfqAQoTS_UBIqQff4fckZwHzUk1A",
}

group_mapping = {
    "أولى - الاحد 3": "أولى - الاحد 3",
}

# ---------- Cache ----------
cache_data = {}
cache_time = {}
CACHE_DURATION = 60 * 3  # 3 دقائق

# ---------- Pending Updates ----------
pending_updates = {group: [] for group in groups}


def get_sheet_data(group_key):
    now = time.time()
    if (
        group_key not in cache_data
        or (now - cache_time.get(group_key, 0)) > CACHE_DURATION
    ):
        sheet = client.open_by_key(groups[group_key]).sheet1
        cache_data[group_key] = sheet.get_all_values()
        cache_time[group_key] = now
    return cache_data[group_key]


def flush_updates():
    """يرسل كل التحديثات المعلقة مرة واحدة كل 60 ثانية"""
    while True:
        time.sleep(60)
        for group, updates in pending_updates.items():
            if updates:
                try:
                    sheet = client.open_by_key(groups[group]).sheet1
                    sheet.batch_update([{
                        "range": u['cell'],
                        "values": [[u['value']]]
                    } for u in updates])
                    pending_updates[group].clear()
                    print(f"تم إرسال {len(updates)} تحديثات للمجموعة {group}")
                except Exception as e:
                    print(f"⚠️ خطأ أثناء إرسال التحديثات: {e}")


threading.Thread(target=flush_updates, daemon=True).start()

# ---------- API تسجيل الحضور ----------
@app.route('/mark', methods=['POST'])
def mark_attendance():
    try:
        data = request.get_json()
        code = data.get("code")
        group_from_app = data.get("group")
        lesson = data.get("lesson")

        if not (code and group_from_app and lesson):
            return jsonify({"status": "error", "message": "❌ البيانات ناقصة"}), 400

        group = group_mapping.get(group_from_app)
        if not group or group not in groups:
            return jsonify({"status": "error", "message": "❌ المجموعة غير موجودة"}), 404

        all_values = get_sheet_data(group)
        data_rows = all_values[1:]  # تجاهل الهيدر

        CODE_COL = 0
        NAME_COL = 1
        PARENT_PHONE_COL = 5
        PAID_STATUS_COL = 19

        lesson_num = int(lesson)
        if not (1 <= lesson_num <= 12):
            return jsonify({"status": "error", "message": "❌ رقم الحصة غير صحيح"}), 400

        COLUMN_FOR_LESSON = lesson_num + 6  # Lesson1 = العمود 7

        for i, row in enumerate(data_rows, start=2):
            student_code = row[CODE_COL] if len(row) > CODE_COL else ""
            if student_code.strip() == code.strip():
                col_letter = chr(64 + COLUMN_FOR_LESSON)
                pending_updates[group].append({
                    "cell": f"{col_letter}{i}",
                    "value": "✔"
                })

                student_name = row[NAME_COL] if len(row) > NAME_COL else "طالب"
                parent_phone = row[PARENT_PHONE_COL] if len(row) > PARENT_PHONE_COL else ""
                paid_status = row[PAID_STATUS_COL] if len(row) > PAID_STATUS_COL else ""

                return jsonify({
                    "status": "success",
                    "name": student_name,
                    "parent_phone": parent_phone,
                    "paid_status": paid_status
                }), 200

        return jsonify({"status": "error", "message": "❌ الطالب غير موجود"}), 404

    except Exception as e:
        traceback.print_exc()
        return jsonify({"status": "error", "message": f"⚠️ خطأ داخلي: {str(e)}"}), 500


# ---------- API استخراج الغياب ----------
@app.route('/absent', methods=['POST'])
def get_absent_students():
    try:
        data = request.get_json()
        group_from_app = data.get("group")
        lesson = data.get("lesson")

        if not (group_from_app and lesson):
            return jsonify({"status": "error", "message": "❌ البيانات ناقصة"}), 400

        group = group_mapping.get(group_from_app)
        if not group or group not in groups:
            return jsonify({"status": "error", "message": "❌ المجموعة غير موجودة"}), 404

        all_values = get_sheet_data(group)
        data_rows = all_values[1:]

        CODE_COL = 0
        NAME_COL = 1
        PARENT_PHONE_COL = 5
        PAID_STATUS_COL = 19

        lesson_num = int(lesson)
        COLUMN_FOR_LESSON = lesson_num + 6

        absentees = []

        for row in data_rows:
            status = row[COLUMN_FOR_LESSON - 1] if len(row) >= COLUMN_FOR_LESSON else ""
            if status.strip() == "":
                student_code = row[CODE_COL] if len(row) > CODE_COL else ""
                student_name = row[NAME_COL] if len(row) > NAME_COL else "غير معروف"
                parent_phone = row[PARENT_PHONE_COL] if len(row) > PARENT_PHONE_COL else ""
                paid_status = row[PAID_STATUS_COL] if len(row) > PAID_STATUS_COL else ""
                absentees.append({
                    "code": student_code,
                    "name": student_name,
                    "parent_phone": parent_phone,
                    "paid_status": paid_status
                })

        return jsonify({"status": "success", "absentees": absentees}), 200

    except Exception as e:
        traceback.print_exc()
        return jsonify({"status": "error", "message": f"⚠️ خطأ داخلي: {str(e)}"}), 500
