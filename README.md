# College Examination Seating Arrangement Management System

A Flask + MySQL internal application for a single college's examination office. It is intended for Admin and Examination Cell Staff only; it does not provide student login access.

## Features in this starter release

- Admin and staff login with password hashing and role checks
- Dashboard overview and activity log
- Department management
- Student records and `.xlsx` import
- Examination creation with selected eligible students
- Hall configuration using rows × columns
- Seating generation: department-wise, mixed round-robin, alternate departments, or register-number order
- Database uniqueness constraints to prevent duplicate students/seats in the same examination
- Admin-only finalization/locking
- CSV and PDF allocation reports
- Admin account and staff account management
- CSRF protection on forms

## Requirements

- Python 3.10+
- MySQL Server 8+
- VS Code (recommended)

## Setup on Windows

1. Extract the ZIP.
2. Open the extracted `College_Exam_Seating_System` folder in VS Code.
3. Open Terminal and create/activate a virtual environment:

   ```powershell
   python -m venv venv
   venv\Scripts\activate
   ```

4. Install packages:

   ```powershell
   pip install -r requirements.txt
   ```

5. Create the database:
   - Open MySQL Workbench or MySQL command line.
   - Run the full contents of `schema.sql`.

6. Create your local environment file:
   - Copy `.env.example` and rename the copy to `.env`.
   - Enter your MySQL password and a strong random `SECRET_KEY`.
   - Do not upload `.env` to GitHub.

7. Create the first admin account:

   ```powershell
   flask --app app create-admin
   ```

   Enter a username, full name, and password (at least 8 characters).

8. Start the application:

   ```powershell
   python app.py
   ```

9. Open http://127.0.0.1:5000 and sign in with the admin account you created.

## Initial setup workflow

1. Sign in as Admin.
2. Add departments.
3. Add students individually or import an Excel workbook.
4. Add examination halls. Capacity = rows × columns.
5. Create an examination and select its eligible students.
6. Open the seating plan and choose an allocation method.
7. Review the generated hall layout.
8. Admin finalizes the arrangement to lock it.
9. Download PDF or CSV reports.

## Excel import format

Use an `.xlsx` workbook with a header row. The first worksheet must contain these columns in this order:

| register_no | full_name | department_code | year | section |
|---|---|---|---|---|
| 24CSE001 | Sample Student | CSE | 2 | A |

The department code must already exist in the Departments page. Duplicate register numbers are updated by the import.

## Allocation method notes

- **Department-wise:** sorts students by department code and register number.
- **Mixed departments:** round-robin distribution across departments.
- **Alternate departments:** interleaves available departments, prioritizing the department with the most remaining students.
- **Register number order:** sorts by register number.

This is a practical first release. Before using it for a live university examination, test it with realistic sample data, confirm the institution's official seating rules, add backups and HTTPS, and conduct a full staff acceptance test.

## Security / production checklist

- Set a long, random `SECRET_KEY` in `.env`.
- Use a dedicated MySQL account with only the permissions the application needs; do not use the MySQL root account in production.
- Set `debug=False` behind a production WSGI server.
- Serve over HTTPS.
- Back up the database regularly.
- Restrict access to the college network or VPN if appropriate.
- Review the college's privacy and student-record retention requirements.
- Add password reset, rate limiting, audit review, and tested database restore procedures before production use.

## Current limitations

- The initial release creates new exams and student lists but does not yet include a rich edit screen for an existing examination.
- Manual seat drag-and-drop editing is not included; seating generation is automatic and plans can be reviewed before finalization.
- Seating plans are per examination session. The college should confirm whether its rules require spacing/alternate-row restrictions or other constraints before real use.
- A production deployment requires server configuration and operational security hardening.
