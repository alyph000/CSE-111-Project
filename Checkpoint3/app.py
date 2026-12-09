import sqlite3
from flask import Flask, render_template, request, redirect, url_for, flash

# To do:
# Add enrollments page with CRUD functions
# Add more filters (order by, having) for sections, courses
# - dropdown sort by: ascending, descending
# ? Add sections editing page for creating/updating section data
# ? Add pages to view students (CRUD) and instructors
# Search by course id
# Show course prerequisites
# Add styling (optional)

app = Flask(__name__)
app.config['SECRET_KEY'] = 'secret-key'

GRADES = ['A+', 'A', 'A-', 'B+', 'B', 'B-', 'C+', 'C', 'C-', 'D+', 'D', 'D-', 'F']

def get_db_connection():
    conn = sqlite3.connect('Checkpoint2-dbase.sqlite3')
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@app.route('/', methods=['GET'])
def courses():
    conn = get_db_connection()
    cur = conn.cursor()

    # Fetch distinct catalog years for dropdown menu
    years_q = """SELECT DISTINCT course_catalog_year FROM Courses
                WHERE course_catalog_year IS NOT NULL 
                ORDER BY course_catalog_year ASC"""
    years_rows = cur.execute(years_q).fetchall()
    years = [row['course_catalog_year'] for row in years_rows]

    # Fetch distinct section terms for dropdown menu
    terms_q = """SELECT DISTINCT section_term FROM Sections
                    WHERE section_term IS NOT NULL 
                    ORDER BY section_term ASC"""
    terms_rows = cur.execute(terms_q).fetchall()
    terms = [row['section_term'] for row in terms_rows]
    

    # Grab filter values from the HTML form query string
    prefix = request.args.get('prefix', '').strip().upper()
    code = request.args.get('code', '').strip()
    year = request.args.get('year', '').strip()
    term = request.args.get('term', '').strip()
    course_id = request.args.get('courseId', '').strip()
    section_id = request.args.get('sectionId', '').strip()
    view = request.args.get('view', 'courses')

    filter = ""
    params = []

    if prefix:
        # Matches the course prefix (start of course_code)
        filter += ' AND course_code LIKE ?'
        params.extend([f'{prefix} %'])

    if code:
        # Matches course code
        filter += ' AND course_code LIKE ?'
        params.append(f'% {code}%')

    if year:
        # Matches course catalog year
        filter += ' AND course_catalog_year = ?'
        params.append(year)

    # Parameterized queries for displaying sections and courses
    if view == 'sections':
        if section_id:
            # Matches ID
            filter += ' AND section_id = ?'
            params.append(section_id)
        if term:
            # Matches course section term
            filter += ' AND section_term = ?'
            params.append(term)
        q = f"""
            SELECT 
                course_code,
                course_name,
                section_id,
                section_term,
                COALESCE(instructor_lastname || ', ' || instructor_firstname , 'TBA') AS instructor,
                COALESCE(room_building || ' ' || room_number, 'TBA') AS location,
                section_meeting_days || ' ' || section_start_time || '-' || section_end_time AS schedule,
                COUNT(enrollment_student_id) AS enrolled,
                section_capacity
            FROM Sections
            JOIN Courses ON section_course_id = course_id
            LEFT JOIN Instructors ON section_instructor_id = instructor_id
            LEFT JOIN Classrooms ON section_room_id = room_id
            -- LEFT JOIN + COUNT gives each section's enrollment count (0 if empty); Checkpoint 2, Statement 17
            LEFT JOIN Enrollments ON enrollment_section_id = section_id
            WHERE 1=1 {filter}
            GROUP BY section_id
            ORDER BY course_code ASC, section_term DESC
        """
    else:
        if course_id:
            # Matches ID
            filter += ' AND course_id = ?'
            params.append(course_id)
        q = f"""
            SELECT 
                course_id,
                course_code, 
                course_name,
                course_credits,
                COALESCE((
                    SELECT GROUP_CONCAT(pre.course_code, ', ')
                    FROM Prerequisites
                    JOIN Courses pre ON prerequisite_prereq_course_id = pre.course_id
                    WHERE prerequisite_course_id = Courses.course_id
                ), 'None') AS prerequisites,
                course_description,
                course_catalog_year
            FROM Courses
            WHERE 1=1 {filter}
            ORDER BY course_code ASC
        """
    rows = cur.execute(q, params).fetchall()
    conn.close()

    return render_template(
        'index.html',
        view=view,
        rows=rows,
        years=years,
        terms=terms,
        selected_prefix=prefix,
        selected_code=code,
        selected_year=year,
        selected_term=term,
        selected_courseId=course_id,
        selected_sectionId=section_id,
    )

@app.route('/enrollments', methods=['GET','POST'])
def enrollments():
    #Look up a student by ID and show their info, transcript, and GPA.
    if request.method == 'POST':
        action = request.form.get('action', '')
        student_id = request.form.get('student_id', '').strip()
        section_id = request.form.get('section_id', '').strip()
        grade = request.form.get('grade', '').strip()

        if not student_id.isdigit() or not section_id.isdigit():
            flash('Student ID and section ID must be numbers.', 'error')
        else:
            conn = get_db_connection()
            cur = conn.cursor()

            if action == 'update':
                if grade and grade not in GRADES:
                    flash('Invalid grade.', 'error')
                else:
                    # blank grade is stored as null, shown as in progrss
                    update_q = """
                        UPDATE Enrollments
                        SET enrollment_grade = ?
                        WHERE enrollment_student_id = ? AND enrollment_section_id = ?
                    """
                    cur.execute(update_q, [grade or None, student_id, section_id])
                    conn.commit()
                    flash(f'Updated grade for section {section_id}.', 'success')

            elif action == 'drop':
                drop_q = """
                    DELETE FROM Enrollments
                    WHERE enrollment_student_id = ? AND enrollment_section_id = ?
                """
                cur.execute(drop_q, [student_id, section_id])
                conn.commit()
                flash(f'Dropped section {section_id}.', 'success')

            elif action == 'add':
                student_q = "SELECT 1 FROM Students WHERE student_id = ?"
                section_q = "SELECT section_term, section_capacity FROM Sections WHERE section_id = ?"
                enrolled_q = """
                    SELECT 1 FROM Enrollments
                    WHERE enrollment_student_id = ? AND enrollment_section_id = ?
                """
                # current number of students in the section
                count_q = "SELECT COUNT(*) FROM Enrollments WHERE enrollment_section_id = ?"

                section = cur.execute(section_q, [section_id]).fetchone()

                if grade and grade not in GRADES:
                    flash('Invalid grade.', 'error')
                elif cur.execute(student_q, [student_id]).fetchone() is None:
                    flash(f'No student found with ID {student_id}.', 'error')
                elif section is None:
                    flash(f'Section {section_id} not found.', 'error')
                elif cur.execute(enrolled_q, [student_id, section_id]).fetchone():
                    flash(f'Already enrolled in section {section_id}.', 'error')
                else:
                    enrolled = cur.execute(count_q, [section_id]).fetchone()[0]
                    capacity = section['section_capacity']
                    if capacity is not None and enrolled >= capacity:
                        flash(f'Section {section_id} is full ({enrolled}/{capacity}).', 'error')
                    else:
                        insert_q = """
                            INSERT INTO Enrollments (enrollment_student_id, enrollment_section_id,
                                                     enrollment_grade, enrollment_enrollment_date)
                            VALUES (?, ?, ?, ?)
                        """
                        cur.execute(insert_q, [student_id, section_id, grade or None, section['section_term']])
                        conn.commit()
                        flash(f"Enrolled in section {section_id} ({section['section_term']}).", 'success')

            conn.close()

        return redirect(url_for('enrollments', student_id=student_id))

    student_id = request.args.get('student_id', '').strip()

    student = None
    rows = []
    summary = None
    message = ''

    if student_id and not student_id.isdigit():
        message = 'Student ID must be a number.'
    elif student_id:
        conn = get_db_connection()
        cur = conn.cursor()

        student_q = """
            SELECT
                student_id,
                student_firstname,
                student_lastname,
                student_email,
                student_enrollment_year,
                COALESCE(department_name, 'Undeclared') AS major
            FROM Students
            LEFT JOIN Departments ON student_major_department_id = department_id
            WHERE student_id = ?
        """
        student = cur.execute(student_q, [student_id]).fetchone()

        if student is None:
            message = f'No student found with ID {student_id}.'
        else:
            transcript_q = """
                SELECT
                    section_id,
                    section_term,
                    course_code,
                    course_name,
                    course_credits,
                    enrollment_grade
                FROM Enrollments
                JOIN Sections ON enrollment_section_id = section_id
                JOIN Courses ON section_course_id = course_id
                WHERE enrollment_student_id = ?
                ORDER BY
                    substr(section_term, -4) ASC,
                    CASE WHEN section_term LIKE 'Spring%' THEN 0 ELSE 1 END ASC,
                    course_code ASC
            """
            rows = cur.execute(transcript_q, [student_id]).fetchall()

            summary_q = """
                SELECT
                    COUNT(*) AS num_courses,
                    COALESCE(SUM(course_credits), 0) AS total_credits,
                    ROUND(AVG(CASE enrollment_grade
                        WHEN 'A+' THEN 4.0
                        WHEN 'A'  THEN 4.0
                        WHEN 'A-' THEN 3.7
                        WHEN 'B+' THEN 3.3
                        WHEN 'B'  THEN 3.0
                        WHEN 'B-' THEN 2.7
                        WHEN 'C+' THEN 2.3
                        WHEN 'C'  THEN 2.0
                        WHEN 'C-' THEN 1.7
                        WHEN 'D+' THEN 1.3
                        WHEN 'D'  THEN 1.0
                        WHEN 'D-' THEN 0.7
                        WHEN 'F'  THEN 0.0
                    END), 2) AS gpa
                FROM StudentTranscript
                WHERE student_id = ?
            """
            summary = cur.execute(summary_q, [student_id]).fetchone()

        conn.close()

    return render_template(
        'enrollments.html',
        student=student,
        rows=rows,
        summary=summary,
        grades=GRADES,
        selected_student_id=student_id,
        message=message,
    )

@app.route('/people', methods=['GET'])
def people():
    conn = get_db_connection()
    cur = conn.cursor()

    # Fetch distinct enrollment years for dropdown menu
    enroll_years_q = """SELECT DISTINCT student_enrollment_year FROM Students
                ORDER BY student_enrollment_year ASC"""
    enroll_years_rows = cur.execute(enroll_years_q).fetchall()
    years = [row['student_enrollment_year'] for row in enroll_years_rows]

    # Fetch departments for dropdown menu
    departments_q = """SELECT department_prefix FROM Departments
                    ORDER BY department_prefix ASC"""
    departments_rows = cur.execute(departments_q).fetchall()
    departments = [row['department_prefix'] for row in departments_rows]

    # Grab filter values from the HTML form query string
    first_name = request.args.get('firstname', '').strip()
    last_name = request.args.get('lastname', '').strip()
    email = request.args.get('email', '').strip()
    department = request.args.get('department', '').strip().upper()
    year = request.args.get('year', '').strip()
    id = request.args.get('id', '').strip()
    sort = request.args.get('sort', '').strip()
    sort_order = 'DESC' if sort == 'DESC' else 'ASC'
    view = request.args.get('view', 'students')

    filter = ""
    params = []

    if department:
        # Matches the department prefix
        filter += ' AND department_prefix LIKE ?'
        params.extend([f'{department}%'])

    # Parameterized queries for displaying students and instructors
    if view == 'students':
        if first_name:
            filter += ' AND student_firstname LIKE ?'
            params.append(f'%{first_name}%')
        if last_name:
            filter += ' AND student_lastname LIKE ?'
            params.append(f'%{last_name}%')
        if email:
            filter += ' AND student_email LIKE ?'
            params.append(f'%{email}%')
        if year:
            filter += ' AND student_enrollment_year = ?'
            params.append(year)
        if id:
            filter += ' AND student_id = ?'
            params.append(id)
        q = f"""
            SELECT
                student_id,
                student_firstname || ' ' || student_lastname AS name,
                student_email,
                student_enrollment_year,
                COALESCE(department_name, 'Undeclared') AS major
                FROM Students
                LEFT JOIN Departments ON student_major_department_id = department_id
            WHERE 1=1 {filter}
            ORDER BY student_id {sort_order}
        """
    else:
        if first_name:
            filter += ' AND instructor_firstname LIKE ?'
            params.append(f'%{first_name}%')
        if last_name:
            filter += ' AND instructor_lastname LIKE ?'
            params.append(f'%{last_name}%')
        if email:
            filter += ' AND instructor_email LIKE ?'
            params.append(f'%{email}%')
        if id:
            filter += ' AND instructor_id = ?'
            params.append(id)
        q = f"""
            SELECT
                instructor_id,
                instructor_firstname || ' ' || instructor_lastname AS name,
                instructor_email,
                department_name
                FROM Instructors
                LEFT JOIN Departments ON instructor_department_id = department_id
            WHERE 1=1 {filter}
            ORDER BY instructor_id {sort_order}
        """
    rows = cur.execute(q, params).fetchall()
    conn.close()

    return render_template(
        'people.html',
        view=view,
        rows=rows,
        years=years,
        departments=departments,
        selected_firstname=first_name,
        selected_lastname=last_name,
        selected_email=email,
        selected_department=department,
        selected_year=year,
        selected_sort=sort,
    )

@app.route('/people/new_student', methods=['GET','POST'])
def new_student():
    conn = get_db_connection()
    cur = conn.cursor()

    # Fetch distinct enrollment years for dropdown menu
    enroll_years_q = """SELECT DISTINCT student_enrollment_year FROM Students
                ORDER BY student_enrollment_year ASC"""
    enroll_years_rows = cur.execute(enroll_years_q).fetchall()
    years = [row['student_enrollment_year'] for row in enroll_years_rows]

    # Fetch departments for dropdown menu
    departments_q = """SELECT department_prefix FROM Departments
                    ORDER BY department_prefix ASC"""
    departments_rows = cur.execute(departments_q).fetchall()
    departments = [row['department_prefix'] for row in departments_rows]

     # Grab values from the HTML form query string
    first_name = request.form.get('firstname', '').strip()
    last_name = request.form.get('lastname', '').strip()
    email = request.form.get('email', '').strip()
    department = request.form.get('department', '').strip().upper()
    year = request.form.get('year', '').strip()

    # Insert new student data
    if request.method == 'POST':
        if not first_name or not last_name or not email or not department or not year:
            flash('All fields required', 'error')
        else:
            get_dep_id = """SELECT department_id FROM Departments WHERE department_prefix = ?"""
            dep_row = cur.execute(get_dep_id, [department]).fetchone()
            dep_id = dep_row['department_id']

            data = [first_name, last_name, email, year, dep_id]

            insert = """
                    INSERT INTO Students(student_firstname, student_lastname, student_email, student_enrollment_year, student_major_department_id)
                    VALUES(?, ?, ?, ?, ?)
                """

            cur.execute(insert, data)
            conn.commit()
            conn.close()
            return redirect(url_for('people', view='students'))

    conn.close()

    return render_template(
        'new_student.html',
        years=years,
        departments=departments,
        selected_firstname=first_name,
        selected_lastname=last_name,
        selected_email=email,
        selected_department=department,
        selected_year=year,
    )

@app.route('/people/delete_student', methods=['GET','POST'])
def delete_student():
    conn = get_db_connection()
    cur = conn.cursor()
    id = request.form.get('id', '').strip()

    # Fetch ID list to check if ID exists
    get_id_list = """
            SELECT student_id FROM Students
        """
    id_list_rows = cur.execute(get_id_list).fetchall()
    id_list = [row['student_id'] for row in id_list_rows]

    if request.method == 'POST':
        if not id:
            flash('Input required', 'error')
        elif not id.isdigit() or int(id) not in id_list:
            flash('ID does not exist', 'error')
        else:
            student_id = int(id)
            # First deletes any enrollments using student id as foreign key
            cur.execute("DELETE FROM Enrollments WHERE enrollment_student_id = ?", [student_id])
            cur.execute("DELETE FROM Students WHERE student_id = ?", [student_id])
            conn.commit()
            conn.close()
            return redirect(url_for('people', view='students'))
        
    conn.close()

    return render_template(
        'delete_student.html',
        selected_id=id,
    )


if __name__ == '__main__':
    app.run(debug=True)
