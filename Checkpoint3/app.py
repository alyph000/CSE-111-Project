import sqlite3
from flask import Flask, render_template, request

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

def get_db_connection():
    conn = sqlite3.connect('Checkpoint2-dbase.sqlite3')
    conn.row_factory = sqlite3.Row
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

    # Parameterized queries for sections and courses
    if view == 'sections':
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
                section_capacity
            FROM Sections
            JOIN Courses ON section_course_id = course_id
            LEFT JOIN Instructors ON section_instructor_id = instructor_id
            LEFT JOIN Classrooms ON section_room_id = room_id
            WHERE 1=1 {filter}
            ORDER BY course_code ASC, section_term DESC
        """
    else:
        q = f"""
            SELECT 
                course_code, 
                course_name, 
                course_credits, 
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
    )

@app.route('/enrollments', methods=['GET','POST'])
def enrollments():
    return render_template(
        'index.html'
    )

if __name__ == '__main__':
    app.run(debug=True)
