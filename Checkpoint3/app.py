from flask import Flask, render_template, request, redirect, url_for, flash
import queries as q

# To do:
# Add more filters (order by, having) for sections, courses
# Add styling (optional)

app = Flask(__name__)
app.config['SECRET_KEY'] = 'secret-key'

DATABASE = 'Checkpoint2-dbase.sqlite3'

GRADES = ['A+', 'A', 'A-', 'B+', 'B', 'B-', 'C+', 'C', 'C-', 'D+', 'D', 'D-', 'F']


@app.route('/', methods=['GET'])
def courses():
    conn = q.open_connection(DATABASE)

    years = q.get_catalog_years(conn)
    terms = q.get_section_terms(conn)

    # Grab filter values from the HTML form query string
    prefix = request.args.get('prefix', '').strip().upper()
    code = request.args.get('code', '').strip()
    year = request.args.get('year', '').strip()
    term = request.args.get('term', '').strip()
    course_id = request.args.get('courseId', '').strip()
    section_id = request.args.get('sectionId', '').strip()
    sort_by = request.args.get('sortBy', '').strip()
    sort = request.args.get('sort', '').strip()
    sort_order = 'DESC' if sort == 'DESC' else 'ASC'
    empty_sections = request.args.get('emptysections','')
    view = request.args.get('view', 'courses')

    # Parameterized queries for displaying sections and courses
    if view == 'sections':
        rows = q.search_sections(conn, prefix, code, year, term, section_id, sort_by, sort_order, empty_sections)
    else:
        rows = q.search_courses(conn, prefix, code, year, course_id, sort_by, sort_order)
    q.close_connection(conn)

    return render_template(
        'index.html',
        view=view,
        rows=rows,
        years=years,
        terms=terms,
        emptysections=empty_sections,
        selected_prefix=prefix,
        selected_code=code,
        selected_year=year,
        selected_term=term,
        selected_course_id=course_id,
        selected_section_id=section_id,
        selected_sort_by=sort_by,
        selected_sort=sort,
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
            conn = q.open_connection(DATABASE)

            if action == 'update':
                if grade and grade not in GRADES:
                    flash('Invalid grade.', 'error')
                elif q.update_grade(conn, student_id, section_id, grade or None):
                    flash(f'Updated grade for section {section_id}.', 'success')
                else:
                    flash(f'Could not update grade for section {section_id}.', 'error')

            elif action == 'drop':
                if q.drop_enrollment(conn, student_id, section_id):
                    flash(f'Dropped section {section_id}.', 'success')
                else:
                    flash(f'Could not drop section {section_id}.', 'error')

            elif action == 'add':
                section = q.get_section(conn, section_id)

                if grade and grade not in GRADES:
                    flash('Invalid grade.', 'error')
                elif not q.student_exists(conn, student_id):
                    flash(f'No student found with ID {student_id}.', 'error')
                elif section is None:
                    flash(f'Section {section_id} not found.', 'error')
                elif q.is_enrolled(conn, student_id, section_id):
                    flash(f'Already enrolled in section {section_id}.', 'error')
                else:
                    enrolled = q.count_enrolled(conn, section_id)
                    capacity = section['section_capacity']
                    if capacity is not None and enrolled >= capacity:
                        flash(f'Section {section_id} is full ({enrolled}/{capacity}).', 'error')
                    elif q.add_enrollment(conn, student_id, section_id, grade or None, section['section_term']):
                        flash(f"Enrolled in section {section_id} ({section['section_term']}).", 'success')
                    else:
                        flash(f'Could not enroll in section {section_id}.', 'error')

            q.close_connection(conn)

        return redirect(url_for('enrollments', student_id=student_id))

    student_id = request.args.get('student_id', '').strip()

    student = None
    rows = []
    summary = None
    message = ''

    if student_id and not student_id.isdigit():
        message = 'Student ID must be a number.'
    elif student_id:
        conn = q.open_connection(DATABASE)

        student = q.get_student(conn, student_id)

        if student is None:
            message = f'No student found with ID {student_id}.'
        else:
            rows = q.get_transcript(conn, student_id)
            summary = q.get_transcript_summary(conn, student_id)

        q.close_connection(conn)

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
    conn = q.open_connection(DATABASE)

    years = q.get_enrollment_years(conn)
    departments = q.get_department_prefixes(conn)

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

    # Parameterized queries for displaying students and instructors
    if view == 'students':
        rows = q.search_students(conn, first_name, last_name, email, department, year, id, sort_order)
    else:
        rows = q.search_instructors(conn, first_name, last_name, email, department, id, sort_order)
    q.close_connection(conn)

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
    conn = q.open_connection(DATABASE)

    years = q.get_enrollment_years(conn)
    departments = q.get_department_prefixes(conn)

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
            dep_id = q.get_department_id(conn, department)

            if q.add_student(conn, first_name, last_name, email, year, dep_id):
                q.close_connection(conn)
                return redirect(url_for('people', view='students'))
            flash('Could not add student (email may already exist)', 'error')

    q.close_connection(conn)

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
    conn = q.open_connection(DATABASE)
    id = request.form.get('id', '').strip()

    # Delete student data
    if request.method == 'POST':
        if not id:
            flash('Input required', 'error')
        elif not id.isdigit() or not q.student_exists(conn, id):
            flash('ID does not exist', 'error')
        elif q.delete_student(conn, int(id)):
            q.close_connection(conn)
            return redirect(url_for('people', view='students'))
        else:
            flash('Could not delete student', 'error')

    q.close_connection(conn)

    return render_template(
        'delete_student.html',
        selected_id=id,
    )


if __name__ == '__main__':
    app.run(debug=True)
