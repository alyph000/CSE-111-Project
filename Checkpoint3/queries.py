import sqlite3
from sqlite3 import Error


def open_connection(db_file):
    conn = sqlite3.connect(db_file)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def close_connection(conn):
    conn.close()


# Fetch distinct catalog years for dropdown menu
def get_catalog_years(conn):
    sql = """SELECT DISTINCT course_catalog_year FROM Courses
                WHERE course_catalog_year IS NOT NULL
                ORDER BY course_catalog_year ASC"""
    rows = conn.execute(sql).fetchall()
    return [row['course_catalog_year'] for row in rows]


# Fetch distinct section terms for dropdown menu
def get_section_terms(conn):
    sql = """SELECT DISTINCT section_term FROM Sections
                    WHERE section_term IS NOT NULL
                    ORDER BY section_term ASC"""
    rows = conn.execute(sql).fetchall()
    return [row['section_term'] for row in rows]


# Fetch distinct enrollment years for dropdown menu
def get_enrollment_years(conn):
    sql = """SELECT DISTINCT student_enrollment_year FROM Students
                ORDER BY student_enrollment_year ASC"""
    rows = conn.execute(sql).fetchall()
    return [row['student_enrollment_year'] for row in rows]


# Fetch departments for dropdown menu
def get_department_prefixes(conn):
    sql = """SELECT department_prefix FROM Departments
                    ORDER BY department_prefix ASC"""
    rows = conn.execute(sql).fetchall()
    return [row['department_prefix'] for row in rows]


COURSE_SORTS = {
    'code': ['course_code'],
    'name': ['course_name'],
    'credits': ['course_credits'],
    'year': ['course_catalog_year'],
}

SECTION_SORTS = {
    'code': ['course_code'],
    'term': ["substr(section_term, -4)", "CASE WHEN section_term LIKE 'Spring%' THEN 0 ELSE 1 END"],
    'enrolled': ['enrolled'],
    'capacity': ['section_capacity'],
}


def order_by(sorts, sort_by, sort_order, default):
    if sort_by not in sorts:
        if sort_order != 'DESC':
            return default
        sort_by = 'code'
    columns = [f'{column} {sort_order}' for column in sorts[sort_by]]
    return ', '.join(columns) + ', ' + default


def course_filter(prefix, code, year):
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

    return filter, params


def search_courses(conn, prefix, code, year, course_id, sort_by, sort_order):
    filter, params = course_filter(prefix, code, year)

    if course_id:
        # Matches ID
        filter += ' AND course_id = ?'
        params.append(course_id)
    sql = f"""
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
        ORDER BY {order_by(COURSE_SORTS, sort_by, sort_order, 'course_code ASC')}
    """
    return conn.execute(sql, params).fetchall()


def search_sections(conn, prefix, code, year, term, section_id, sort_by, sort_order, empty_sections):
    filter, params = course_filter(prefix, code, year)

    if section_id:
        # Matches ID
        filter += ' AND section_id = ?'
        params.append(section_id)
    if term:
        # Matches course section term
        filter += ' AND section_term = ?'
        params.append(term)
    if empty_sections:
        # Filter out sections with any students enrolled
        filter += ' AND section_id NOT IN (SELECT enrollment_section_id FROM Enrollments)'
    sql = f"""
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
        LEFT JOIN Enrollments ON enrollment_section_id = section_id
        WHERE 1=1 {filter}
        GROUP BY section_id
        ORDER BY {order_by(SECTION_SORTS, sort_by, sort_order, 'course_code ASC, section_term DESC')}
    """
    return conn.execute(sql, params).fetchall()


def get_student(conn, student_id):
    sql = """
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
    return conn.execute(sql, [student_id]).fetchone()


def get_transcript(conn, student_id):
    sql = """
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
    return conn.execute(sql, [student_id]).fetchall()


def get_transcript_summary(conn, student_id):
    sql = """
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
    return conn.execute(sql, [student_id]).fetchone()


def student_exists(conn, student_id):
    sql = "SELECT 1 FROM Students WHERE student_id = ?"
    return conn.execute(sql, [student_id]).fetchone() is not None


def get_section(conn, section_id):
    sql = "SELECT section_term, section_capacity FROM Sections WHERE section_id = ?"
    return conn.execute(sql, [section_id]).fetchone()


def is_enrolled(conn, student_id, section_id):
    sql = """
        SELECT 1 FROM Enrollments
        WHERE enrollment_student_id = ? AND enrollment_section_id = ?
    """
    return conn.execute(sql, [student_id, section_id]).fetchone() is not None


# current number of students in the section
def count_enrolled(conn, section_id):
    sql = "SELECT COUNT(*) FROM Enrollments WHERE enrollment_section_id = ?"
    return conn.execute(sql, [section_id]).fetchone()[0]


def add_enrollment(conn, student_id, section_id, grade, term):
    sql = """
        INSERT INTO Enrollments (enrollment_student_id, enrollment_section_id,
                                 enrollment_grade, enrollment_enrollment_date)
        VALUES (?, ?, ?, ?)
    """
    try:
        conn.execute(sql, [student_id, section_id, grade, term])
        conn.commit()
        return True
    except Error:
        conn.rollback()
        return False


# blank grade is stored as null, shown as in progrss
def update_grade(conn, student_id, section_id, grade):
    sql = """
        UPDATE Enrollments
        SET enrollment_grade = ?
        WHERE enrollment_student_id = ? AND enrollment_section_id = ?
    """
    try:
        conn.execute(sql, [grade, student_id, section_id])
        conn.commit()
        return True
    except Error:
        conn.rollback()
        return False


def drop_enrollment(conn, student_id, section_id):
    sql = """
        DELETE FROM Enrollments
        WHERE enrollment_student_id = ? AND enrollment_section_id = ?
    """
    try:
        conn.execute(sql, [student_id, section_id])
        conn.commit()
        return True
    except Error:
        conn.rollback()
        return False


def people_filter(department):
    filter = ""
    params = []

    if department:
        # Matches the department prefix
        filter += ' AND department_prefix LIKE ?'
        params.extend([f'{department}%'])

    return filter, params


def search_students(conn, first_name, last_name, email, department, year, id, sort_order):
    filter, params = people_filter(department)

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
    sql = f"""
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
    return conn.execute(sql, params).fetchall()


def search_instructors(conn, first_name, last_name, email, department, id, sort_order):
    filter, params = people_filter(department)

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
    sql = f"""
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
    return conn.execute(sql, params).fetchall()


def get_department_id(conn, department_prefix):
    sql = """SELECT department_id FROM Departments WHERE department_prefix = ?"""
    row = conn.execute(sql, [department_prefix]).fetchone()
    return row['department_id']


def add_student(conn, first_name, last_name, email, year, department_id):
    sql = """
            INSERT INTO Students(student_firstname, student_lastname, student_email, student_enrollment_year, student_major_department_id)
            VALUES(?, ?, ?, ?, ?)
        """
    try:
        conn.execute(sql, [first_name, last_name, email, year, department_id])
        conn.commit()
        return True
    except Error:
        conn.rollback()
        return False


def delete_student(conn, student_id):
    try:
        # First deletes any enrollments using student id as foreign key
        conn.execute("DELETE FROM Enrollments WHERE enrollment_student_id = ?", [student_id])
        conn.execute("DELETE FROM Students WHERE student_id = ?", [student_id])
        conn.commit()
        return True
    except Error:
        conn.rollback()
        return False
