"""Generate the fictional JSON "database" for the static YADUNEX demo.

Run: python demo/generate.py   (writes demo/data/*.json; deterministic)
All people and the institute are invented.
"""
import json
import random
from datetime import date, timedelta
from pathlib import Path

R = random.Random(42)
OUT = Path(__file__).parent / "data"
TODAY = date(2026, 12, 3)

FIRST = ["Aarav", "Diya", "Kabir", "Meera", "Rohan", "Ananya", "Ishaan", "Saanvi", "Vihaan", "Tara", "Arjun", "Nisha",
         "Dev", "Kavya", "Reyansh", "Zara", "Aditya", "Riya", "Yash", "Pooja", "Neil", "Sara", "Omkar", "Leela",
         "Farhan", "Ira", "Kunal", "Mira", "Samar", "Anika"]
LAST = ["Sharma", "Iyer", "Khan", "Patel", "Reddy", "Nair", "Gupta", "Das", "Menon", "Joshi", "Bose", "Kapoor",
        "Rao", "Singh", "Verma", "Pillai", "Chopra", "Mehta"]


def school_days(n):
    d, days = TODAY, []
    while len(days) < n:
        if d.weekday() < 5:
            days.append(d)
        d -= timedelta(days=1)
    return sorted(days)


def dump(name, rows):
    """One record per line, as the artifact guide asks for datasets."""
    if isinstance(rows, list):
        text = "[\n" + ",\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n]\n"
    else:
        text = json.dumps(rows, ensure_ascii=False, indent=2) + "\n"
    (OUT / f"{name}.json").write_text(text)


institute = {
    "id": "inst-1", "name": "Sunrise Academy", "short": "SA", "academic_year": "2026–27",
    "campuses": [
        {"id": "cmp-north", "name": "North Campus", "city": "Pune"},
        {"id": "cmp-lake", "name": "Lakeside Campus", "city": "Pune"},
    ],
    "attendance_threshold": 75,
    "today": TODAY.isoformat(),
}

staff = [
    {"id": "stf-1", "name": "Priya Raman", "role": "Institute admin", "campus_id": None, "email": "priya.raman@sunrise.example"},
    {"id": "stf-2", "name": "Vikram Sethi", "role": "Teacher", "campus_id": "cmp-north", "email": "vikram.sethi@sunrise.example"},
    {"id": "stf-3", "name": "Anjali Deshpande", "role": "Teacher", "campus_id": "cmp-north", "email": "anjali.d@sunrise.example"},
    {"id": "stf-4", "name": "Rahul Bhatt", "role": "Teacher", "campus_id": "cmp-lake", "email": "rahul.bhatt@sunrise.example"},
    {"id": "stf-5", "name": "Sneha Kulkarni", "role": "Teacher", "campus_id": "cmp-lake", "email": "sneha.k@sunrise.example"},
    {"id": "stf-6", "name": "Imran Qureshi", "role": "Campus admin", "campus_id": "cmp-lake", "email": "imran.q@sunrise.example"},
    {"id": "stf-7", "name": "Lata Gokhale", "role": "Accountant", "campus_id": None, "email": "lata.g@sunrise.example"},
]

sections = [
    {"id": "sec-6a", "name": "Grade 6 – A", "grade": 6, "campus_id": "cmp-north", "class_teacher_id": "stf-2"},
    {"id": "sec-6b", "name": "Grade 6 – B", "grade": 6, "campus_id": "cmp-north", "class_teacher_id": "stf-3"},
    {"id": "sec-7a", "name": "Grade 7 – A", "grade": 7, "campus_id": "cmp-north", "class_teacher_id": "stf-2"},
    {"id": "sec-8a", "name": "Grade 8 – A", "grade": 8, "campus_id": "cmp-lake", "class_teacher_id": "stf-4"},
    {"id": "sec-9a", "name": "Grade 9 – A", "grade": 9, "campus_id": "cmp-lake", "class_teacher_id": "stf-5"},
    {"id": "sec-10a", "name": "Grade 10 – A", "grade": 10, "campus_id": "cmp-lake", "class_teacher_id": "stf-4"},
]

students, guardians = [], []
n = 0
for sec in sections:
    for roll in range(1, 21):
        n += 1
        first, last = R.choice(FIRST), R.choice(LAST)
        sid = f"stu-{n:03d}"
        gid = f"grd-{n:03d}"
        students.append({
            "id": sid, "admission_no": f"SA-{2020 + (12 - sec['grade']) % 6}-{n:04d}", "name": f"{first} {last}",
            "section_id": sec["id"], "roll": roll, "gender": R.choice(["F", "M"]),
            "dob": (date(2026 - sec["grade"] - 5, 1, 1) + timedelta(days=R.randint(0, 364))).isoformat(),
            "status": "active" if R.random() > 0.03 else "transferred", "guardian_id": gid,
        })
        guardians.append({"id": gid, "name": f"{R.choice(['Sunil', 'Kiran', 'Asha', 'Manoj', 'Deepa', 'Nitin', 'Rekha'])} {last}",
                          "relation": R.choice(["Mother", "Father", "Guardian"]), "phone": f"+91 9{R.randint(100000000, 999999999)}",
                          "student_ids": [sid]})

days = school_days(20)
attendance = []
for s in students:
    if s["status"] != "active":
        continue
    absent_rate = R.choice([0.02, 0.04, 0.06, 0.08, 0.3])
    for d in days:
        if d == TODAY:
            continue  # today's register is open for the teacher to take
        x = R.random()
        status = "absent" if x < absent_rate else "late" if x < absent_rate + 0.04 else "present"
        attendance.append({"date": d.isoformat(), "section_id": s["section_id"], "student_id": s["id"], "status": status})

leave_types = [{"id": "lt-cl", "name": "Casual leave", "days": 12}, {"id": "lt-sl", "name": "Sick leave", "days": 10},
               {"id": "lt-el", "name": "Earned leave", "days": 15}]
leave = [
    {"id": "lv-1", "staff_id": "stf-2", "type_id": "lt-cl", "from": "2026-12-10", "to": "2026-12-11", "days": 2, "reason": "Family function", "status": "pending", "applied": "2026-12-01"},
    {"id": "lv-2", "staff_id": "stf-4", "type_id": "lt-sl", "from": "2026-11-24", "to": "2026-11-25", "days": 2, "reason": "Fever", "status": "approved", "applied": "2026-11-24"},
    {"id": "lv-3", "staff_id": "stf-5", "type_id": "lt-el", "from": "2026-12-22", "to": "2026-12-31", "days": 8, "reason": "Winter travel", "status": "pending", "applied": "2026-11-28"},
    {"id": "lv-4", "staff_id": "stf-3", "type_id": "lt-cl", "from": "2026-11-14", "to": "2026-11-14", "days": 1, "reason": "Personal work", "status": "approved", "applied": "2026-11-12"},
    {"id": "lv-5", "staff_id": "stf-2", "type_id": "lt-sl", "from": "2026-10-06", "to": "2026-10-07", "days": 2, "reason": "Viral infection", "status": "approved", "applied": "2026-10-06"},
    {"id": "lv-6", "staff_id": "stf-6", "type_id": "lt-cl", "from": "2026-11-03", "to": "2026-11-03", "days": 1, "reason": "Bank work", "status": "rejected", "applied": "2026-11-01"},
]

announcements = [
    {"id": "ann-1", "title": "Annual Day rehearsals begin Monday", "body": "Rehearsals for Annual Day run 2:30–4:00 pm in the main hall from 7 December. Students in the cultural programme should carry their practice kits.", "audience": "Whole institute", "author_id": "stf-1", "sent": "2026-12-02T09:15", "channels": ["inbox", "email"]},
    {"id": "ann-2", "title": "Grade 10 pre-board timetable", "body": "The pre-board examinations start on 5 January. The timetable is attached in Documents. Doubt-clearing sessions are held every Saturday in December.", "audience": "Grade 10 – A", "author_id": "stf-4", "sent": "2026-11-30T16:40", "channels": ["inbox", "sms"]},
    {"id": "ann-3", "title": "Science fair projects due 12 December", "body": "Grade 6 and 7 students submit their science fair models to the lab by 12 December. Groups of up to three are allowed.", "audience": "North Campus", "author_id": "stf-2", "sent": "2026-11-27T11:05", "channels": ["inbox"]},
    {"id": "ann-4", "title": "Lakeside bus route 4 timing change", "body": "From 1 December, route 4 leaves the depot at 6:55 am, ten minutes earlier than before.", "audience": "Lakeside Campus", "author_id": "stf-6", "sent": "2026-11-25T18:20", "channels": ["inbox", "sms", "push"]},
    {"id": "ann-5", "title": "Parent–teacher meeting, 13 December", "body": "PTM slots are 9:00 am to 12:30 pm. Please book a slot with the class teacher through the app.", "audience": "Whole institute", "author_id": "stf-1", "sent": "2026-11-20T10:00", "channels": ["inbox", "email", "push"]},
]

documents = [
    {"id": "doc-1", "title": "Pre-board timetable – Grade 10", "file": "preboard-timetable.pdf", "size_kb": 184, "scope": "Grade 10 – A", "audience": "Staff and families", "uploaded_by": "stf-4", "uploaded": "2026-11-30"},
    {"id": "doc-2", "title": "Academic calendar 2026–27", "file": "academic-calendar.pdf", "size_kb": 412, "scope": "Whole institute", "audience": "Staff and families", "uploaded_by": "stf-1", "uploaded": "2026-06-02"},
    {"id": "doc-3", "title": "Fee structure 2026–27", "file": "fee-structure.pdf", "size_kb": 96, "scope": "Whole institute", "audience": "Staff and families", "uploaded_by": "stf-7", "uploaded": "2026-05-20"},
    {"id": "doc-4", "title": "Staff handbook", "file": "staff-handbook.pdf", "size_kb": 1320, "scope": "Whole institute", "audience": "Staff only", "uploaded_by": "stf-1", "uploaded": "2026-06-10"},
    {"id": "doc-5", "title": "Science fair guidelines", "file": "science-fair.docx", "size_kb": 58, "scope": "North Campus", "audience": "Staff and families", "uploaded_by": "stf-2", "uploaded": "2026-11-27"},
    {"id": "doc-6", "title": "Lab safety checklist", "file": "lab-safety.pdf", "size_kb": 74, "scope": "Lakeside Campus", "audience": "Staff only", "uploaded_by": "stf-6", "uploaded": "2026-08-14"},
]

courses = [
    {"id": "crs-1", "title": "Mathematics – Grade 6", "section_id": "sec-6a", "teacher_id": "stf-2", "items": [
        {"id": "it-1", "kind": "lesson", "title": "Fractions on a number line"}, {"id": "it-2", "kind": "lesson", "title": "Comparing fractions"},
        {"id": "it-3", "kind": "assignment", "title": "Worksheet: equivalent fractions", "due": "2026-12-08"}, {"id": "it-4", "kind": "lesson", "title": "Decimals and place value"}]},
    {"id": "crs-2", "title": "Science – Grade 7", "section_id": "sec-7a", "teacher_id": "stf-2", "items": [
        {"id": "it-5", "kind": "lesson", "title": "Nutrition in plants"}, {"id": "it-6", "kind": "lesson", "title": "Heat and temperature"},
        {"id": "it-7", "kind": "assignment", "title": "Science fair proposal", "due": "2026-12-12"}]},
    {"id": "crs-3", "title": "English – Grade 6", "section_id": "sec-6b", "teacher_id": "stf-3", "items": [
        {"id": "it-8", "kind": "lesson", "title": "Reading for the main idea"}, {"id": "it-9", "kind": "assignment", "title": "Book review: a story of your choice", "due": "2026-12-15"}]},
    {"id": "crs-4", "title": "Physics – Grade 10", "section_id": "sec-10a", "teacher_id": "stf-4", "items": [
        {"id": "it-10", "kind": "lesson", "title": "Light: reflection"}, {"id": "it-11", "kind": "lesson", "title": "Light: refraction"},
        {"id": "it-12", "kind": "lesson", "title": "Electricity: Ohm's law"}, {"id": "it-13", "kind": "assignment", "title": "Numericals set 3", "due": "2026-12-05"}]},
]
first_6a = next(s for s in students if s["section_id"] == "sec-6a" and s["status"] == "active")
progress = [{"student_id": first_6a["id"], "item_id": i} for i in ["it-1", "it-2"]]

users = [
    {"id": "usr-admin", "name": "Priya Raman", "persona": "admin", "title": "Institute admin", "staff_id": "stf-1"},
    {"id": "usr-teacher", "name": "Vikram Sethi", "persona": "teacher", "title": "Class teacher, Grade 6 – A and 7 – A", "staff_id": "stf-2"},
    {"id": "usr-guardian", "name": guardians[0]["name"], "persona": "guardian", "title": f"Guardian of {first_6a['name']}", "guardian_id": first_6a["guardian_id"]},
]
notifications = [
    {"id": "ntf-1", "user_id": "usr-admin", "text": "2 leave requests are waiting for your decision", "link": "leave", "at": "2026-12-02T08:00", "read": False},
    {"id": "ntf-2", "user_id": "usr-admin", "text": "Attendance alert: 5 students are below 75% this month", "link": "attendance", "at": "2026-12-01T19:00", "read": False},
    {"id": "ntf-3", "user_id": "usr-teacher", "text": "Today's register for Grade 6 – A is open", "link": "take", "at": "2026-12-03T07:30", "read": False},
    {"id": "ntf-4", "user_id": "usr-teacher", "text": "New announcement: Annual Day rehearsals begin Monday", "link": "comms", "at": "2026-12-02T09:15", "read": True},
    {"id": "ntf-5", "user_id": "usr-guardian", "text": "New announcement: Parent–teacher meeting, 13 December", "link": "comms", "at": "2026-11-20T10:00", "read": False},
    {"id": "ntf-6", "user_id": "usr-guardian", "text": "New assignment: Worksheet: equivalent fractions", "link": "courses", "at": "2026-11-29T15:00", "read": True},
]

dump("institute", institute)
for name, rows in [("staff", staff), ("sections", sections), ("students", students), ("guardians", guardians),
                   ("attendance", attendance), ("leave_types", leave_types), ("leave", leave),
                   ("announcements", announcements), ("documents", documents), ("courses", courses),
                   ("lms_progress", progress), ("users", users), ("notifications", notifications)]:
    dump(name, rows)
print("ok", len(students), "students,", len(attendance), "attendance rows")
