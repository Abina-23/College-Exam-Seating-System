import csv
import io
import os
from datetime import datetime
from functools import wraps

import mysql.connector
from mysql.connector import Error
from dotenv import load_dotenv
from flask import (
    Flask, render_template, request, redirect, url_for, flash,
    abort, make_response, send_file
)
from flask_login import (
    LoginManager, UserMixin, login_user, logout_user, login_required, current_user
)
from flask_wtf.csrf import CSRFProtect
from werkzeug.security import generate_password_hash, check_password_hash
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet
from openpyxl import Workbook, load_workbook

load_dotenv()
app = Flask(__name__)
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "dev-only-change-this-secret")
app.config["WTF_CSRF_TIME_LIMIT"] = None
csrf = CSRFProtect(app)

login_manager = LoginManager(app)
login_manager.login_view = "login"
login_manager.login_message_category = "warning"


def get_db():
    return mysql.connector.connect(
        host=os.getenv("MYSQL_HOST", "localhost"),
        port=int(os.getenv("MYSQL_PORT", "3306")),
        user=os.getenv("MYSQL_USER", "root"),
        password=os.getenv("MYSQL_PASSWORD", ""),
        database=os.getenv("MYSQL_DATABASE", "college_exam_seating"),
        autocommit=False,
    )


def query(sql, params=(), one=False, commit=False):
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    try:
        cur.execute(sql, params)
        result = cur.fetchone() if one else cur.fetchall()
        if commit:
            conn.commit()
        return result
    finally:
        cur.close()
        conn.close()


def execute(sql, params=()):
    conn = get_db()
    cur = conn.cursor()
    try:
        cur.execute(sql, params)
        conn.commit()
        return cur.lastrowid, cur.rowcount
    finally:
        cur.close()
        conn.close()


def log_activity(action, details=""):
    try:
        execute(
            "INSERT INTO activity_logs (user_id, action, details) VALUES (%s,%s,%s)",
            (current_user.id if current_user.is_authenticated else None, action, details),
        )
    except Error:
        app.logger.exception("Could not write activity log")


class User(UserMixin):
    def __init__(self, row):
        self.id = row["id"]
        self.username = row["username"]
        self.full_name = row["full_name"]
        self.role = row["role"]
        self.active = row["active"]


@login_manager.user_loader
def load_user(user_id):
    row = query(
        "SELECT id, username, full_name, role, active FROM users WHERE id=%s",
        (user_id,), one=True
    )
    return User(row) if row and row["active"] else None


def roles_required(*roles):
    def decorator(fn):
        @wraps(fn)
        @login_required
        def wrapped(*args, **kwargs):
            if current_user.role not in roles:
                abort(403)
            return fn(*args, **kwargs)
        return wrapped
    return decorator


@app.context_processor
def inject_globals():
    return {"now": datetime.now}


@app.route("/")
def index():
    return redirect(url_for("dashboard")) if current_user.is_authenticated else redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        row = query(
            "SELECT id, username, full_name, password_hash, role, active FROM users WHERE username=%s",
            (username,), one=True
        )
        if row and row["active"] and check_password_hash(row["password_hash"], password):
            login_user(User(row))
            log_activity("Logged in", "Successful sign-in")
            flash("Welcome back!", "success")
            return redirect(url_for("dashboard"))
        flash("Invalid username or password.", "danger")
    return render_template("login.html")


@app.route("/logout", methods=["POST"])
@login_required
def logout():
    log_activity("Logged out")
    logout_user()
    flash("You have been signed out.", "info")
    return redirect(url_for("login"))


@app.route("/dashboard")
@login_required
def dashboard():
    stats = {
        "students": query("SELECT COUNT(*) AS n FROM students WHERE active=1", one=True)["n"],
        "departments": query("SELECT COUNT(*) AS n FROM departments", one=True)["n"],
        "halls": query("SELECT COUNT(*) AS n FROM halls WHERE active=1", one=True)["n"],
        "exams": query("SELECT COUNT(*) AS n FROM examinations", one=True)["n"],
    }
    upcoming = query(
        """SELECT id, exam_name, exam_date, session, status
           FROM examinations WHERE exam_date >= CURDATE()
           ORDER BY exam_date, session LIMIT 6"""
    )
    recent = query(
        """SELECT l.action, l.details, l.created_at, u.full_name
           FROM activity_logs l LEFT JOIN users u ON u.id=l.user_id
           ORDER BY l.id DESC LIMIT 6"""
    )
    return render_template("dashboard.html", stats=stats, upcoming=upcoming, recent=recent)


@app.route("/departments", methods=["GET", "POST"])
@roles_required("admin", "staff")
def departments():
    if request.method == "POST":
        code = request.form.get("code", "").strip().upper()
        name = request.form.get("name", "").strip()
        if not code or not name:
            flash("Department code and name are required.", "danger")
        else:
            try:
                execute("INSERT INTO departments (code,name) VALUES (%s,%s)", (code, name))
                log_activity("Added department", f"{code} — {name}")
                flash("Department added.", "success")
            except Error as exc:
                flash("Could not add department. Check that the code is unique.", "danger")
                app.logger.warning(str(exc))
        return redirect(url_for("departments"))
    rows = query("SELECT * FROM departments ORDER BY code")
    return render_template("departments.html", departments=rows)


@app.route("/departments/<int:dept_id>/delete", methods=["POST"])
@roles_required("admin")
def delete_department(dept_id):
    try:
        execute("DELETE FROM departments WHERE id=%s", (dept_id,))
        flash("Department deleted.", "success")
    except Error:
        flash("This department is in use and cannot be deleted.", "danger")
    return redirect(url_for("departments"))


@app.route("/students", methods=["GET", "POST"])
@roles_required("admin", "staff")
def students():
    if request.method == "POST":
        data = (
            request.form.get("register_no", "").strip().upper(),
            request.form.get("full_name", "").strip(),
            request.form.get("department_id", type=int),
            request.form.get("year_of_study", type=int),
            request.form.get("section", "").strip(),
        )
        if not all(data[:4]) or data[3] not in (1, 2, 3, 4):
            flash("Enter all required student details and a valid year (1–4).", "danger")
        else:
            try:
                execute(
                    """INSERT INTO students
                       (register_no,full_name,department_id,year_of_study,section)
                       VALUES (%s,%s,%s,%s,%s)""", data
                )
                log_activity("Added student", data[0])
                flash("Student added successfully.", "success")
            except Error:
                flash("Could not add student. Register number may already exist.", "danger")
        return redirect(url_for("students"))
    search = request.args.get("q", "").strip()
    params = []
    where = ""
    if search:
        where = "WHERE s.register_no LIKE %s OR s.full_name LIKE %s OR d.code LIKE %s"
        params = [f"%{search}%"] * 3
    rows = query(
        f"""SELECT s.*, d.code AS department_code, d.name AS department_name
            FROM students s JOIN departments d ON d.id=s.department_id
            {where} ORDER BY s.register_no LIMIT 500""", tuple(params)
    )
    depts = query("SELECT id, code, name FROM departments ORDER BY code")
    return render_template("students.html", students=rows, departments=depts, search=search)


@app.route("/students/<int:student_id>/delete", methods=["POST"])
@roles_required("admin")
def delete_student(student_id):
    try:
        execute("DELETE FROM students WHERE id=%s", (student_id,))
        flash("Student deleted.", "success")
    except Error:
        flash("Student cannot be deleted because an examination allocation references them.", "danger")
    return redirect(url_for("students"))


@app.route("/students/import", methods=["POST"])
@roles_required("admin", "staff")
def import_students():
    file = request.files.get("file")
    if not file or not file.filename.lower().endswith(".xlsx"):
        flash("Upload an .xlsx Excel workbook.", "danger")
        return redirect(url_for("students"))
    try:
        workbook = load_workbook(file, read_only=True, data_only=True)
        sheet = workbook.active
        # Expected columns: register_no, full_name, department_code, year, section
        imported = 0
        for values in sheet.iter_rows(min_row=2, values_only=True):
            if not values or not values[0]:
                continue
            reg, name, dept_code, year, section = (list(values) + [""] * 5)[:5]
            dept = query("SELECT id FROM departments WHERE code=%s", (str(dept_code).strip().upper(),), one=True)
            if not dept:
                continue
            execute(
                """INSERT INTO students (register_no,full_name,department_id,year_of_study,section)
                   VALUES (%s,%s,%s,%s,%s)
                   ON DUPLICATE KEY UPDATE full_name=VALUES(full_name),
                   department_id=VALUES(department_id), year_of_study=VALUES(year_of_study),
                   section=VALUES(section)""",
                (str(reg).strip().upper(), str(name).strip(), dept["id"], int(year), str(section or "").strip())
            )
            imported += 1
        flash(f"Imported/updated {imported} student records.", "success")
    except Exception as exc:
        app.logger.exception("Student import failed")
        flash(f"Import failed: {exc}", "danger")
    return redirect(url_for("students"))


@app.route("/examinations", methods=["GET", "POST"])
@roles_required("admin", "staff")
def examinations():
    if request.method == "POST":
        name = request.form.get("exam_name", "").strip()
        date = request.form.get("exam_date", "")
        session = request.form.get("session", "FN")
        code = request.form.get("subject_code", "").strip().upper()
        subject = request.form.get("subject_name", "").strip()
        selected = request.form.getlist("student_ids")
        if not name or not date or session not in ("FN", "AN"):
            flash("Exam name, date and session are required.", "danger")
            return redirect(url_for("examinations"))
        conn = get_db()
        cur = conn.cursor()
        try:
            cur.execute(
                """INSERT INTO examinations
                   (exam_name,exam_date,session,subject_code,subject_name,created_by)
                   VALUES (%s,%s,%s,%s,%s,%s)""",
                (name, date, session, code, subject, current_user.id)
            )
            exam_id = cur.lastrowid
            if selected:
                cur.executemany(
                    "INSERT INTO exam_students (exam_id,student_id) VALUES (%s,%s)",
                    [(exam_id, int(sid)) for sid in selected]
                )
            conn.commit()
            log_activity("Created examination", f"{name} ({date} {session})")
            flash("Examination created.", "success")
        except Error as exc:
            conn.rollback()
            app.logger.exception(str(exc))
            flash("Could not create examination.", "danger")
        finally:
            cur.close()
            conn.close()
        return redirect(url_for("examinations"))
    exams = query(
        """SELECT e.*, COUNT(es.student_id) AS student_count
           FROM examinations e LEFT JOIN exam_students es ON es.exam_id=e.id
           GROUP BY e.id ORDER BY e.exam_date DESC, e.id DESC"""
    )
    students_list = query(
        """SELECT s.id,s.register_no,s.full_name,d.code
           FROM students s JOIN departments d ON d.id=s.department_id
           WHERE s.active=1 ORDER BY s.register_no"""
    )
    return render_template("examinations.html", exams=exams, students=students_list)


@app.route("/examinations/<int:exam_id>/delete", methods=["POST"])
@roles_required("admin")
def delete_exam(exam_id):
    execute("DELETE FROM examinations WHERE id=%s AND status <> 'finalized'", (exam_id,))
    flash("Examination deleted if it was not finalized.", "info")
    return redirect(url_for("examinations"))


@app.route("/halls", methods=["GET", "POST"])
@roles_required("admin", "staff")
def halls():
    if request.method == "POST":
        name = request.form.get("hall_name", "").strip()
        building = request.form.get("building", "").strip()
        rows = request.form.get("rows_count", type=int)
        cols = request.form.get("columns_count", type=int)
        if not name or not rows or not cols or rows < 1 or cols < 1 or rows * cols > 1000:
            flash("Enter a hall name and valid rows/columns (maximum 1,000 seats per hall).", "danger")
        else:
            try:
                execute(
                    "INSERT INTO halls (hall_name,building,rows_count,columns_count) VALUES (%s,%s,%s,%s)",
                    (name, building, rows, cols)
                )
                log_activity("Added hall", f"{name}: {rows} x {cols}")
                flash("Examination hall added.", "success")
            except Error:
                flash("Could not add hall. Hall name may already exist.", "danger")
        return redirect(url_for("halls"))
    rows = query(
        """SELECT h.*, (h.rows_count*h.columns_count) AS capacity
           FROM halls h ORDER BY h.hall_name"""
    )
    return render_template("halls.html", halls=rows)


@app.route("/halls/<int:hall_id>/toggle", methods=["POST"])
@roles_required("admin")
def toggle_hall(hall_id):
    execute("UPDATE halls SET active=1-active WHERE id=%s", (hall_id,))
    flash("Hall status updated.", "success")
    return redirect(url_for("halls"))


def arrange_students(student_rows, method):
    """Return an ordered list of student records using the selected policy."""
    students = list(student_rows)
    if method == "department":
        return sorted(students, key=lambda x: (x["department_code"], x["register_no"]))
    if method == "mixed":
        # Round-robin by department, preserving register number order within each group.
        groups = {}
        for student in sorted(students, key=lambda x: x["register_no"]):
            groups.setdefault(student["department_code"], []).append(student)
        result = []
        while any(groups.values()):
            for code in sorted(groups):
                if groups[code]:
                    result.append(groups[code].pop(0))
        return result
    if method == "alternate":
        # Interleave departments; starts with the department having the most students.
        groups = {}
        for student in sorted(students, key=lambda x: x["register_no"]):
            groups.setdefault(student["department_code"], []).append(student)
        result = []
        while any(groups.values()):
            active = sorted((k for k, v in groups.items() if v), key=lambda k: (-len(groups[k]), k))
            for code in active:
                if groups[code]:
                    result.append(groups[code].pop(0))
        return result
    return sorted(students, key=lambda x: x["register_no"])


@app.route("/seating/<int:exam_id>", methods=["GET", "POST"])
@roles_required("admin", "staff")
def seating(exam_id):
    exam = query("SELECT * FROM examinations WHERE id=%s", (exam_id,), one=True)
    if not exam:
        abort(404)
    if request.method == "POST":
        if exam["status"] == "finalized":
            flash("This seating plan is finalized and cannot be regenerated.", "danger")
            return redirect(url_for("seating", exam_id=exam_id))
        method = request.form.get("method", "mixed")
        if method not in ("department", "mixed", "alternate", "register"):
            flash("Select a valid allocation method.", "danger")
            return redirect(url_for("seating", exam_id=exam_id))
        students_list = query(
            """SELECT s.id,s.register_no,s.full_name,d.code AS department_code
               FROM exam_students es JOIN students s ON s.id=es.student_id
               JOIN departments d ON d.id=s.department_id
               WHERE es.exam_id=%s ORDER BY s.register_no""", (exam_id,)
        )
        halls_list = query(
            """SELECT id,hall_name,building,rows_count,columns_count
               FROM halls WHERE active=1 ORDER BY hall_name"""
        )
        total_capacity = sum(h["rows_count"] * h["columns_count"] for h in halls_list)
        if not students_list:
            flash("No students are linked to this examination. Edit the exam and select students.", "danger")
        elif len(students_list) > total_capacity:
            flash(f"Not enough active hall capacity. Students: {len(students_list)}, seats: {total_capacity}.", "danger")
        else:
            ordered = arrange_students(students_list, method)
            conn = get_db()
            cur = conn.cursor()
            try:
                cur.execute("DELETE FROM allocations WHERE exam_id=%s", (exam_id,))
                seat_index = 0
                for hall in halls_list:
                    for row in range(1, hall["rows_count"] + 1):
                        for col in range(1, hall["columns_count"] + 1):
                            if seat_index >= len(ordered):
                                break
                            student = ordered[seat_index]
                            cur.execute(
                                """INSERT INTO allocations
                                   (exam_id,student_id,hall_id,seat_row,seat_column,allocation_method)
                                   VALUES (%s,%s,%s,%s,%s,%s)""",
                                (exam_id, student["id"], hall["id"], row, col, method)
                            )
                            seat_index += 1
                        if seat_index >= len(ordered):
                            break
                    if seat_index >= len(ordered):
                        break
                cur.execute("UPDATE examinations SET status='allocated' WHERE id=%s", (exam_id,))
                conn.commit()
                log_activity("Generated seating plan", f"Exam #{exam_id}, method={method}")
                flash(f"Seating generated for {len(ordered)} students.", "success")
            except Error:
                conn.rollback()
                app.logger.exception("Allocation failed")
                flash("Allocation failed; the previous allocation was preserved if the transaction rolled back.", "danger")
            finally:
                cur.close()
                conn.close()
        return redirect(url_for("seating", exam_id=exam_id))
    halls_data = query(
        """SELECT h.id,h.hall_name,h.building,h.rows_count,h.columns_count,
                  a.seat_row,a.seat_column,s.register_no,s.full_name,d.code AS department_code
           FROM halls h
           LEFT JOIN allocations a ON a.hall_id=h.id AND a.exam_id=%s
           LEFT JOIN students s ON s.id=a.student_id
           LEFT JOIN departments d ON d.id=s.department_id
           WHERE h.active=1
           ORDER BY h.hall_name,a.seat_row,a.seat_column""", (exam_id,)
    )
    # Build one visual model per hall.
    hall_map = {}
    for item in halls_data:
        hid = item["id"]
        if hid not in hall_map:
            hall_map[hid] = {
                "id": hid, "name": item["hall_name"], "building": item["building"],
                "rows": item["rows_count"], "cols": item["columns_count"], "seats": {}
            }
        if item["seat_row"] is not None:
            hall_map[hid]["seats"][(item["seat_row"], item["seat_column"])] = item
    allocated = query(
        """SELECT COUNT(*) AS n FROM allocations WHERE exam_id=%s""", (exam_id,), one=True
    )["n"]
    return render_template(
        "seating.html", exam=exam, halls=list(hall_map.values()), allocated=allocated
    )


@app.route("/examinations/<int:exam_id>/finalize", methods=["POST"])
@roles_required("admin")
def finalize_exam(exam_id):
    count = query("SELECT COUNT(*) AS n FROM allocations WHERE exam_id=%s", (exam_id,), one=True)["n"]
    expected = query("SELECT COUNT(*) AS n FROM exam_students WHERE exam_id=%s", (exam_id,), one=True)["n"]
    if count == 0 or count != expected:
        flash("Cannot finalize: allocation is empty or does not cover all selected students.", "danger")
    else:
        execute("UPDATE examinations SET status='finalized' WHERE id=%s", (exam_id,))
        log_activity("Finalized seating plan", f"Exam #{exam_id}")
        flash("Seating plan finalized and locked.", "success")
    return redirect(url_for("seating", exam_id=exam_id))


@app.route("/reports/<int:exam_id>/csv")
@roles_required("admin", "staff")
def report_csv(exam_id):
    exam = query("SELECT * FROM examinations WHERE id=%s", (exam_id,), one=True)
    if not exam:
        abort(404)
    rows = query(
        """SELECT s.register_no,s.full_name,d.code,h.hall_name,a.seat_row,a.seat_column
           FROM allocations a JOIN students s ON s.id=a.student_id
           JOIN departments d ON d.id=s.department_id JOIN halls h ON h.id=a.hall_id
           WHERE a.exam_id=%s ORDER BY h.hall_name,a.seat_row,a.seat_column""", (exam_id,)
    )
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Register Number", "Student Name", "Department", "Hall", "Row", "Column"])
    for r in rows:
        writer.writerow([r["register_no"], r["full_name"], r["code"], r["hall_name"], r["seat_row"], r["seat_column"]])
    response = make_response("\ufeff" + output.getvalue())
    response.headers["Content-Type"] = "text/csv; charset=utf-8"
    response.headers["Content-Disposition"] = f'attachment; filename="exam_{exam_id}_seating.csv"'
    return response


@app.route("/reports/<int:exam_id>/pdf")
@roles_required("admin", "staff")
def report_pdf(exam_id):
    exam = query("SELECT * FROM examinations WHERE id=%s", (exam_id,), one=True)
    if not exam:
        abort(404)
    rows = query(
        """SELECT s.register_no,s.full_name,d.code,h.hall_name,a.seat_row,a.seat_column
           FROM allocations a JOIN students s ON s.id=a.student_id
           JOIN departments d ON d.id=s.department_id JOIN halls h ON h.id=a.hall_id
           WHERE a.exam_id=%s ORDER BY h.hall_name,a.seat_row,a.seat_column""", (exam_id,)
    )
    if not rows:
        flash("Generate a seating plan before downloading a report.", "warning")
        return redirect(url_for("seating", exam_id=exam_id))
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=landscape(A4), rightMargin=28, leftMargin=28)
    styles = getSampleStyleSheet()
    elements = [
        Paragraph("College Examination Seating Arrangement", styles["Title"]),
        Paragraph(f'{exam["exam_name"]} | {exam["exam_date"]} | {exam["session"]}', styles["Heading2"]),
        Spacer(1, 12),
    ]
    data = [["Register Number", "Student Name", "Department", "Hall", "Row", "Column"]]
    data.extend([[r["register_no"], r["full_name"], r["code"], r["hall_name"], str(r["seat_row"]), str(r["seat_column"])] for r in rows])
    table = Table(data, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#172554")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F1F5F9")]),
        ("PADDING", (0, 0), (-1, -1), 7),
    ]))
    elements.append(table)
    doc.build(elements)
    buffer.seek(0)
    return send_file(buffer, as_attachment=True, download_name=f"exam_{exam_id}_seating.pdf", mimetype="application/pdf")


@app.route("/staff", methods=["GET", "POST"])
@roles_required("admin")
def staff():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        full_name = request.form.get("full_name", "").strip()
        password = request.form.get("password", "")
        role = request.form.get("role", "staff")
        if not username or not full_name or len(password) < 8 or role not in ("admin", "staff"):
            flash("Enter all details. Password must contain at least 8 characters.", "danger")
        else:
            try:
                execute(
                    "INSERT INTO users (username,full_name,password_hash,role) VALUES (%s,%s,%s,%s)",
                    (username, full_name, generate_password_hash(password), role)
                )
                log_activity("Created user", username)
                flash("Account created.", "success")
            except Error:
                flash("Username already exists or account could not be created.", "danger")
        return redirect(url_for("staff"))
    users = query("SELECT id,username,full_name,role,active,created_at FROM users ORDER BY id DESC")
    return render_template("staff.html", users=users)


@app.route("/staff/<int:user_id>/toggle", methods=["POST"])
@roles_required("admin")
def toggle_staff(user_id):
    if user_id == current_user.id:
        flash("You cannot deactivate your own account.", "danger")
    else:
        execute("UPDATE users SET active=1-active WHERE id=%s", (user_id,))
        flash("Account status updated.", "success")
    return redirect(url_for("staff"))


@app.errorhandler(403)
def forbidden(_):
    return render_template("error.html", code=403, message="You do not have permission to access this page."), 403


@app.errorhandler(404)
def not_found(_):
    return render_template("error.html", code=404, message="The page you requested could not be found."), 404


@app.cli.command("create-admin")
def create_admin():
    """Create the first administrator account from the terminal."""
    import getpass
    username = input("Admin username: ").strip()
    full_name = input("Admin full name: ").strip()
    password = getpass.getpass("Admin password (minimum 8 characters): ")
    if len(password) < 8:
        print("Password must be at least 8 characters.")
        return
    try:
        execute(
            "INSERT INTO users (username,full_name,password_hash,role) VALUES (%s,%s,%s,'admin')",
            (username, full_name, generate_password_hash(password))
        )
        print("Admin account created. You can now sign in.")
    except Error as exc:
        print(f"Could not create admin: {exc}")


if __name__ == "__main__":
    app.run(debug=True)
