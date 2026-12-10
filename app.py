"""
Flask Application for Assistance in Elective Course Selection.
Handles authentication, role-based authorization, course catalogue,
student preferences, rule-based recommendation engine, course comparison,
elective selection & submissions, and administrative reporting with CSV export.
"""

import os
import json
import io
import csv
from datetime import datetime
from functools import wraps
import pandas as pd
from flask import (
    Flask, render_template, request, redirect, url_for,
    session, flash, jsonify, Response, send_file
)
from werkzeug.security import generate_password_hash, check_password_hash

from database import get_db_connection, init_db
from recommendation import (
    generate_recommendations_for_student,
    get_saved_recommendations,
    get_structured_recommendations,
    calculate_course_recommendation,
    parse_list
)

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'elective-selection-secret-key-2026-btech-minor')

# Ensure database is initialized on startup
with app.app_context():
    init_db()

# -------------------------------------------------------------
# HELPER DECORATORS & CONTEXT PROCESSORS
# -------------------------------------------------------------

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash('Please log in to access this page.', 'warning')
            return redirect(url_for('login', next=request.url))
        return f(*args, **kwargs)
    return decorated_function

def student_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash('Please log in as a student to access this page.', 'warning')
            return redirect(url_for('login', next=request.url))
        if session.get('role') != 'student':
            flash('Access restricted to students.', 'danger')
            return redirect(url_for('admin_dashboard'))
        return f(*args, **kwargs)
    return decorated_function

def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash('Please log in as an administrator to access this page.', 'warning')
            return redirect(url_for('login', next=request.url))
        if session.get('role') != 'admin':
            flash('Access restricted to administrators.', 'danger')
            return redirect(url_for('student_dashboard'))
        return f(*args, **kwargs)
    return decorated_function

@app.context_processor
def inject_global_data():
    """Injects system settings and current student details into all templates."""
    settings = {}
    student_info = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT key, value FROM system_settings")
        for row in cursor.fetchall():
            settings[row['key']] = row['value']

        if 'user_id' in session and session.get('role') == 'student':
            cursor.execute("SELECT * FROM students WHERE user_id = ?", (session['user_id'],))
            s = cursor.fetchone()
            if s:
                student_info = dict(s)
        conn.close()
    except Exception:
        pass

    return {
        'system_settings': settings,
        'current_student': student_info,
        'current_year': datetime.now().year
    }

# -------------------------------------------------------------
# PUBLIC ROUTES
# -------------------------------------------------------------

@app.route('/')
def index():
    """Homepage / Landing page."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) AS total_courses FROM courses")
    total_courses = cursor.fetchone()['total_courses']
    cursor.execute("SELECT COUNT(*) AS total_students FROM students")
    total_students = cursor.fetchone()['total_students']
    cursor.execute("SELECT COUNT(*) AS total_submissions FROM selection_submissions WHERE status = 'Submitted' OR status = 'Approved'")
    total_submissions = cursor.fetchone()['total_submissions']

    # Fetch featured courses (4 top courses)
    cursor.execute("SELECT * FROM courses ORDER BY code ASC LIMIT 4")
    featured_courses = cursor.fetchall()
    conn.close()

    return render_template('index.html',
                           total_courses=total_courses,
                           total_students=total_students,
                           total_submissions=total_submissions,
                           featured_courses=featured_courses)

@app.route('/about')
def about():
    """About page explaining project architecture and recommendation algorithm."""
    return render_template('about.html')

@app.route('/courses')
def course_catalogue():
    """Public and student accessible course catalogue with search, domain filter & sorting."""
    search_query = request.args.get('search', '').strip()
    domain_filter = request.args.get('domain', '').strip()
    workload_filter = request.args.get('workload', '').strip()
    sort_by = request.args.get('sort', 'code').strip()

    conn = get_db_connection()
    cursor = conn.cursor()

    # Get distinct domains for filter dropdown
    cursor.execute("SELECT DISTINCT domain FROM courses ORDER BY domain ASC")
    domains = [row['domain'] for row in cursor.fetchall()]

    query = "SELECT * FROM courses WHERE 1=1"
    params = []

    if search_query:
        query += " AND (code LIKE ? OR name LIKE ? OR description LIKE ? OR required_skills LIKE ?)"
        term = f"%{search_query}%"
        params.extend([term, term, term, term])

    if domain_filter:
        query += " AND domain = ?"
        params.append(domain_filter)

    if workload_filter:
        query += " AND workload = ?"
        params.append(workload_filter)

    if sort_by == 'name':
        query += " ORDER BY name ASC"
    elif sort_by == 'credits_desc':
        query += " ORDER BY credits DESC, name ASC"
    elif sort_by == 'credits_asc':
        query += " ORDER BY credits ASC, name ASC"
    elif sort_by == 'seats':
        query += " ORDER BY available_seats DESC"
    else:
        query += " ORDER BY code ASC"

    cursor.execute(query, params)
    courses = cursor.fetchall()
    conn.close()

    return render_template('courses.html',
                           courses=courses,
                           domains=domains,
                           selected_domain=domain_filter,
                           selected_workload=workload_filter,
                           selected_sort=sort_by,
                           search_query=search_query)

@app.route('/course/<int:course_id>')
def course_detail(course_id):
    """View details of a specific course."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM courses WHERE id = ?", (course_id,))
    course = cursor.fetchone()
    if not course:
        conn.close()
        flash('Course not found.', 'danger')
        return redirect(url_for('course_catalogue'))

    # Fetch formal prerequisites
    cursor.execute("SELECT * FROM prerequisites WHERE course_id = ?", (course_id,))
    prereqs = cursor.fetchall()
    conn.close()

    return render_template('course_detail.html', course=course, prereqs=prereqs)

# -------------------------------------------------------------
# AUTHENTICATION MODULE
# -------------------------------------------------------------

@app.route('/login', methods=['GET', 'POST'])
def login():
    """Login for both Students and Administrators."""
    if 'user_id' in session:
        if session.get('role') == 'admin':
            return redirect(url_for('admin_dashboard'))
        return redirect(url_for('student_dashboard'))

    if request.method == 'POST':
        identifier = request.form.get('identifier', '').strip()
        password = request.form.get('password', '')

        if not identifier or not password:
            flash('Please provide both username/email and password.', 'warning')
            return render_template('login.html')

        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM users WHERE email = ? OR username = ?", (identifier, identifier))
        user = cursor.fetchone()

        if user and check_password_hash(user['password_hash'], password):
            session['user_id'] = user['id']
            session['username'] = user['username']
            session['role'] = user['role']
            session['email'] = user['email']

            if user['role'] == 'student':
                cursor.execute("SELECT * FROM students WHERE user_id = ?", (user['id'],))
                student = cursor.fetchone()
                if student:
                    session['student_id'] = student['id']
                    session['student_name'] = student['full_name']
                    session['roll_number'] = student['roll_number']
                conn.close()
                flash(f'Welcome back, {session.get("student_name", user["username"])}!', 'success')
                return redirect(url_for('student_dashboard'))
            else:
                conn.close()
                flash('Welcome to the Administrator Dashboard.', 'success')
                return redirect(url_for('admin_dashboard'))
        else:
            conn.close()
            flash('Invalid username/email or password.', 'danger')

    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    """Student self-registration."""
    if 'user_id' in session:
        return redirect(url_for('student_dashboard'))

    if request.method == 'POST':
        full_name = request.form.get('full_name', '').strip()
        roll_number = request.form.get('roll_number', '').strip().upper()
        department = request.form.get('department', '').strip()
        semester = request.form.get('semester', '6')
        cgpa = request.form.get('cgpa', '0.0').strip()
        username = request.form.get('username', '').strip()
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        confirm_password = request.form.get('confirm_password', '')

        # Server-side validation
        if not (full_name and roll_number and department and username and email and password):
            flash('All fields are required.', 'warning')
            return render_template('register.html')

        if password != confirm_password:
            flash('Passwords do not match.', 'danger')
            return render_template('register.html')

        try:
            cgpa_val = float(cgpa)
            if cgpa_val < 0.0 or cgpa_val > 10.0:
                raise ValueError()
        except ValueError:
            flash('CGPA must be a valid number between 0.00 and 10.00.', 'danger')
            return render_template('register.html')

        conn = get_db_connection()
        cursor = conn.cursor()

        # Check existing user/student
        cursor.execute("SELECT id FROM users WHERE email = ? OR username = ?", (email, username))
        if cursor.fetchone():
            conn.close()
            flash('An account with this email or username already exists.', 'warning')
            return render_template('register.html')

        cursor.execute("SELECT id FROM students WHERE roll_number = ?", (roll_number,))
        if cursor.fetchone():
            conn.close()
            flash('A student with this Roll Number is already registered.', 'warning')
            return render_template('register.html')

        try:
            password_hash = generate_password_hash(password)
            cursor.execute('''
            INSERT INTO users (username, email, password_hash, role)
            VALUES (?, ?, ?, 'student')
            ''', (username, email, password_hash))
            user_id = cursor.lastrowid

            cursor.execute('''
            INSERT INTO students (user_id, roll_number, full_name, department, semester, cgpa)
            VALUES (?, ?, ?, ?, ?, ?)
            ''', (user_id, roll_number, full_name, department, int(semester), cgpa_val))
            student_id = cursor.lastrowid

            conn.commit()
            conn.close()

            flash('Registration successful! Please log in with your credentials.', 'success')
            return redirect(url_for('login'))
        except Exception as e:
            conn.rollback()
            conn.close()
            flash(f'Registration error: {str(e)}', 'danger')
            return render_template('register.html')

    return render_template('register.html')

@app.route('/logout')
def logout():
    """Logs out user and clears session."""
    session.clear()
    flash('You have been logged out successfully.', 'info')
    return redirect(url_for('login'))

# -------------------------------------------------------------
# STUDENT MODULE
# -------------------------------------------------------------

@app.route('/student/dashboard')
@student_required
def student_dashboard():
    """Student main dashboard overview."""
    student_id = session.get('student_id')
    conn = get_db_connection()
    cursor = conn.cursor()

    # Get student record
    cursor.execute("SELECT * FROM students WHERE id = ?", (student_id,))
    student = cursor.fetchone()

    # Course stats
    cursor.execute("SELECT COUNT(*) AS count FROM courses")
    available_electives = cursor.fetchone()['count']

    # Recommended courses count
    cursor.execute("SELECT COUNT(*) AS count FROM recommendations WHERE student_id = ? AND is_eligible = 1", (student_id,))
    recommended_count = cursor.fetchone()['count']

    # Selected courses
    cursor.execute('''
    SELECT s.id AS selection_id, s.preference_rank, c.*
    FROM selections s
    JOIN courses c ON s.course_id = c.id
    WHERE s.student_id = ?
    ORDER BY s.preference_rank ASC
    ''', (student_id,))
    selected_courses = cursor.fetchall()

    total_selected_credits = sum([c['credits'] for c in selected_courses])

    # Check preference completion
    cursor.execute("SELECT * FROM preferences WHERE student_id = ?", (student_id,))
    preferences = cursor.fetchone()

    # Check submission status
    cursor.execute("SELECT * FROM selection_submissions WHERE student_id = ?", (student_id,))
    submission = cursor.fetchone()

    # Structured Hybrid Recommendations (Section A & Section B)
    conn.close()
    structured = get_structured_recommendations(student_id)
    section_a_preview = structured['section_a'][:3]
    section_b_preview = structured['section_b'][:3]
    selected_course_ids = {c['id'] for c in selected_courses}

    return render_template('student_dashboard.html',
                           student=student,
                           available_electives=available_electives,
                           recommended_count=len(structured['section_a']) + len(structured['section_b']),
                           selected_courses=selected_courses,
                           selected_course_ids=selected_course_ids,
                           total_selected_credits=total_selected_credits,
                           preferences=preferences,
                           submission=submission,
                           top_recommendations=section_a_preview,
                           section_a_preview=section_a_preview,
                           section_b_preview=section_b_preview,
                           cgpa_fallback_applied=structured['cgpa_fallback_applied'],
                           fallback_type=structured['fallback_type'],
                           gat_active=structured['gat_active'])

@app.route('/student/preferences', methods=['GET', 'POST'])
@student_required
def student_preferences():
    """Set or update student elective preferences form."""
    student_id = session.get('student_id')
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM students WHERE id = ?", (student_id,))
    student = cursor.fetchone()

    cursor.execute("SELECT * FROM preferences WHERE student_id = ?", (student_id,))
    existing_pref = cursor.fetchone()

    available_interests = [
        'Artificial Intelligence', 'Data Science', 'Web Development',
        'Cloud Computing', 'Cyber Security', 'IoT', 'Blockchain'
    ]

    available_career_goals = [
        'Data Scientist', 'Software Developer', 'AI Engineer',
        'Cloud Engineer', 'Cyber Security Analyst', 'Business Analyst'
    ]

    available_programming_skills = [
        'Python', 'Java', 'C', 'C++', 'JavaScript', 'SQL'
    ]

    available_prerequisites = [
        'Data Structures & Algorithms',
        'Python Basics',
        'Programming in C',
        'Object-Oriented Programming',
        'Linear Algebra & Statistics',
        'Database Management Systems',
        'Operating Systems',
        'Computer Networks',
        'Web Fundamentals',
        'Calculus & Basic Mathematics',
        'Introduction to Programming',
        'Basic Mathematics'
    ]

    if request.method == 'POST':
        interests = request.form.getlist('interests')
        career_goals = request.form.getlist('career_goals')
        programming_skills = request.form.getlist('programming_skills')
        completed_prereqs = request.form.getlist('completed_prerequisites')
        cgpa_str = request.form.get('cgpa', str(student['cgpa'] if student else 0.0))
        workload_pref = request.form.get('workload_preference', 'Moderate')

        try:
            cgpa_val = float(cgpa_str)
        except ValueError:
            cgpa_val = student['cgpa'] if student else 7.0

        if not interests:
            flash('Please select at least one Area of Interest.', 'warning')
            conn.close()
            return redirect(url_for('student_preferences'))

        if not career_goals:
            flash('Please select at least one Career Goal.', 'warning')
            conn.close()
            return redirect(url_for('student_preferences'))

        interests_json = json.dumps(interests)
        career_goals_json = json.dumps(career_goals)
        skills_json = json.dumps(programming_skills)
        prereqs_json = json.dumps(completed_prereqs)

        # Update student CGPA in students table as well
        cursor.execute("UPDATE students SET cgpa = ? WHERE id = ?", (cgpa_val, student_id))

        if existing_pref:
            cursor.execute('''
            UPDATE preferences
            SET interests = ?, career_goals = ?, programming_skills = ?,
                cgpa = ?, completed_prerequisites = ?, workload_preference = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE student_id = ?
            ''', (interests_json, career_goals_json, skills_json, cgpa_val, prereqs_json, workload_pref, student_id))
        else:
            cursor.execute('''
            INSERT INTO preferences (
                student_id, interests, career_goals, programming_skills,
                cgpa, completed_prerequisites, workload_preference
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            ''', (student_id, interests_json, career_goals_json, skills_json, cgpa_val, prereqs_json, workload_pref))

        conn.commit()
        conn.close()

        # Recalculate recommendations immediately
        generate_recommendations_for_student(student_id)

        flash('Your preferences have been saved! Recommendations have been updated.', 'success')
        return redirect(url_for('recommendations_view'))

    # Prepare parsed existing preferences for checkboxes
    selected_interests = []
    selected_careers = []
    selected_skills = []
    selected_prereqs = []
    current_workload = 'Moderate'
    current_cgpa = student['cgpa'] if student else 7.0

    if existing_pref:
        selected_interests = parse_list(existing_pref['interests'])
        selected_careers = parse_list(existing_pref['career_goals'])
        selected_skills = parse_list(existing_pref['programming_skills'])
        selected_prereqs = parse_list(existing_pref['completed_prerequisites'])
        current_workload = existing_pref['workload_preference']
        current_cgpa = existing_pref['cgpa']

    conn.close()

    return render_template('preferences.html',
                           student=student,
                           available_interests=available_interests,
                           available_career_goals=available_career_goals,
                           available_programming_skills=available_programming_skills,
                           available_prerequisites=available_prerequisites,
                           selected_interests=selected_interests,
                           selected_careers=selected_careers,
                           selected_skills=selected_skills,
                           selected_prereqs=selected_prereqs,
                           current_workload=current_workload,
                           current_cgpa=current_cgpa)

@app.route('/student/recommendations')
@student_required
def recommendations_view():
    """Displays personalized elective course recommendations organized into Section A and Section B."""
    student_id = session.get('student_id')
    filter_type = request.args.get('filter', 'all')  # all, high, eligible, ineligible

    structured = get_structured_recommendations(student_id)

    # Check which courses are already selected by this student
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT course_id FROM selections WHERE student_id = ?", (student_id,))
    selected_ids = {row['course_id'] for row in cursor.fetchall()}
    conn.close()

    for r in structured['all_recommendations']:
        r['is_selected'] = (r['course_id'] in selected_ids)

    section_a = [
        r for r in structured['section_a']
        if (filter_type in ('all', 'eligible')) or (filter_type == 'high' and r.get('hybrid_score', r['score']) >= 75.0)
    ]
    for r in section_a:
        r['is_selected'] = (r['course_id'] in selected_ids)

    section_b = [
        r for r in structured['section_b']
        if (filter_type in ('all', 'eligible')) or (filter_type == 'high' and r.get('hybrid_score', r['score']) >= 70.0)
    ]
    for r in section_b:
        r['is_selected'] = (r['course_id'] in selected_ids)

    ineligible = structured['ineligible'] if filter_type in ('all', 'ineligible') else []
    for r in ineligible:
        r['is_selected'] = False

    return render_template('recommendations.html',
                           section_a=section_a,
                           section_b=section_b,
                           ineligible=ineligible,
                           all_recommendations=structured['all_recommendations'],
                           selected_filter=filter_type,
                           total_count=len(structured['all_recommendations']),
                           cgpa_fallback_applied=structured['cgpa_fallback_applied'],
                           fallback_type=structured['fallback_type'],
                           student_cgpa=structured['student_cgpa'],
                           gat_active=structured['gat_active'])

@app.route('/student/compare')
@student_required
def compare_courses():
    """Allows students to select two or more courses and compare attributes in a clean table."""
    course_ids = request.args.getlist('courses')
    conn = get_db_connection()
    cursor = conn.cursor()

    # Get all courses for dropdown selector
    cursor.execute("SELECT id, code, name FROM courses ORDER BY code ASC")
    all_courses = cursor.fetchall()

    student_id = session.get('student_id')

    compared_courses = []
    if course_ids:
        # Sanitize IDs
        valid_ids = []
        for cid in course_ids:
            try:
                valid_ids.append(int(cid))
            except ValueError:
                pass

        if valid_ids:
            placeholders = ','.join(['?'] * len(valid_ids))
            cursor.execute(f'''
            SELECT c.*,
                   COALESCE(r.score, 0) AS rec_score,
                   COALESCE(r.match_category, 'Not Calculated') AS match_category,
                   COALESCE(r.is_eligible, 1) AS is_eligible,
                   r.ineligibility_reason
            FROM courses c
            LEFT JOIN recommendations r ON c.id = r.course_id AND r.student_id = ?
            WHERE c.id IN ({placeholders})
            ''', [student_id] + valid_ids)
            compared_courses = cursor.fetchall()

    conn.close()

    return render_template('compare.html',
                           all_courses=all_courses,
                           compared_courses=compared_courses,
                           selected_ids=[int(cid) for cid in course_ids if cid.isdigit()])

@app.route('/student/selection')
@student_required
def selection_module():
    """Elective Selection page: view selected electives, rank choices, check credit limits and timetable conflicts."""
    student_id = session.get('student_id')
    conn = get_db_connection()
    cursor = conn.cursor()

    # Get student selections with course details
    cursor.execute('''
    SELECT s.id AS selection_id, s.preference_rank, c.*,
           COALESCE(r.score, 0) AS rec_score,
           COALESCE(r.is_eligible, 1) AS is_eligible,
           r.ineligibility_reason
    FROM selections s
    JOIN courses c ON s.course_id = c.id
    LEFT JOIN recommendations r ON c.id = r.course_id AND r.student_id = s.student_id
    WHERE s.student_id = ?
    ORDER BY s.preference_rank ASC
    ''', (student_id,))
    selections = cursor.fetchall()

    # Total credits
    total_credits = sum([c['credits'] for c in selections])

    # Check for timetable slot conflicts
    slot_counts = {}
    conflict_slots = []
    for c in selections:
        slot = c['slot']
        if slot:
            slot_counts[slot] = slot_counts.get(slot, 0) + 1
            if slot_counts[slot] > 1 and slot not in conflict_slots:
                conflict_slots.append(slot)

    # Check submission status
    cursor.execute("SELECT * FROM selection_submissions WHERE student_id = ?", (student_id,))
    submission = cursor.fetchone()

    # Ensure recommendations are computed so eligibility and quick-add are current
    cursor.execute("SELECT COUNT(*) AS cnt FROM recommendations WHERE student_id = ?", (student_id,))
    if cursor.fetchone()['cnt'] == 0:
        conn.close()
        generate_recommendations_for_student(student_id)
        conn = get_db_connection()
        cursor = conn.cursor()

    cursor.execute("SELECT COUNT(*) AS cnt FROM recommendations WHERE student_id = ? AND is_eligible = 1", (student_id,))
    total_eligible_count = cursor.fetchone()['cnt']

    # Available recommended courses to easily add
    cursor.execute('''
    SELECT c.id, c.code, c.name, c.domain, c.credits, c.slot, c.workload,
           r.score, COALESCE(r.hybrid_score, r.score) AS hybrid_score,
           COALESCE(r.section, 'A') AS section
    FROM recommendations r
    JOIN courses c ON r.course_id = c.id
    WHERE r.student_id = ? AND r.is_eligible = 1
      AND c.id NOT IN (SELECT course_id FROM selections WHERE student_id = ?)
    ORDER BY COALESCE(r.hybrid_score, r.score) DESC
    LIMIT 6
    ''', (student_id, student_id))
    quick_add_courses = cursor.fetchall()

    conn.close()

    return render_template('selection.html',
                           selections=selections,
                           total_credits=total_credits,
                           conflict_slots=conflict_slots,
                           submission=submission,
                           quick_add_courses=quick_add_courses,
                           total_eligible_count=total_eligible_count)

@app.route('/student/selection/add/<int:course_id>', methods=['POST', 'GET'])
@student_required
def add_to_selection(course_id):
    """Adds a course to the student's elective selection list."""
    student_id = session.get('student_id')
    conn = get_db_connection()
    cursor = conn.cursor()

    # Check if student already submitted and locked
    cursor.execute("SELECT status FROM selection_submissions WHERE student_id = ?", (student_id,))
    sub = cursor.fetchone()
    if sub and sub['status'] in ('Submitted', 'Approved'):
        conn.close()
        flash('Your selections have already been submitted and locked. Contact an administrator to make changes.', 'warning')
        return redirect(url_for('selection_module'))

    # Check course eligibility
    cursor.execute("SELECT * FROM courses WHERE id = ?", (course_id,))
    course = cursor.fetchone()
    if not course:
        conn.close()
        flash('Course not found.', 'danger')
        return redirect(url_for('selection_module'))

    # Check seat availability
    if course['available_seats'] <= 0:
        conn.close()
        flash(f'Cannot select {course["name"]}: No seats available (0 remaining).', 'danger')
        return redirect(url_for('recommendations_view'))

    # Check recommendation eligibility if computed
    cursor.execute("SELECT is_eligible, ineligibility_reason FROM recommendations WHERE student_id = ? AND course_id = ?", (student_id, course_id))
    rec = cursor.fetchone()
    if not rec:
        cursor.execute("SELECT * FROM students WHERE id = ?", (student_id,))
        st_info = cursor.fetchone()
        cursor.execute("SELECT * FROM preferences WHERE student_id = ?", (student_id,))
        pref_info = cursor.fetchone()
        if st_info and pref_info:
            eval_res = calculate_course_recommendation(dict(course), dict(pref_info), dict(st_info))
            if not eval_res['is_eligible']:
                conn.close()
                flash(f'Cannot select this course: {eval_res["ineligibility_reason"]}', 'danger')
                return redirect(url_for('recommendations_view'))
    elif not rec['is_eligible']:
        conn.close()
        flash(f'Cannot select this course: {rec["ineligibility_reason"]}', 'danger')
        return redirect(url_for('recommendations_view'))

    # Check maximum selection limit (e.g., maximum 4 electives)
    cursor.execute("SELECT COUNT(*) AS total FROM selections WHERE student_id = ?", (student_id,))
    current_count = cursor.fetchone()['total']
    if current_count >= 4:
        conn.close()
        flash('You have reached the maximum allowed limit of 4 elective choices.', 'warning')
        return redirect(url_for('selection_module'))

    # Check if already added
    cursor.execute("SELECT id FROM selections WHERE student_id = ? AND course_id = ?", (student_id, course_id))
    if cursor.fetchone():
        conn.close()
        flash('This course is already in your selection list.', 'info')
        return redirect(url_for('selection_module'))

    # Next rank
    next_rank = current_count + 1
    cursor.execute('''
    INSERT INTO selections (student_id, course_id, preference_rank)
    VALUES (?, ?, ?)
    ''', (student_id, course_id, next_rank))

    conn.commit()
    conn.close()

    flash(f'{course["name"]} ({course["code"]}) was added to your selection list (Rank #{next_rank}).', 'success')
    return redirect(url_for('selection_module'))

@app.route('/student/selection/remove/<int:course_id>', methods=['POST', 'GET'])
@student_required
def remove_from_selection(course_id):
    """Removes a course from the student's elective selection list and renumbers ranks."""
    student_id = session.get('student_id')
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT status FROM selection_submissions WHERE student_id = ?", (student_id,))
    sub = cursor.fetchone()
    if sub and sub['status'] in ('Submitted', 'Approved'):
        conn.close()
        flash('Your selections have already been submitted and cannot be modified.', 'warning')
        return redirect(url_for('selection_module'))

    cursor.execute("DELETE FROM selections WHERE student_id = ? AND course_id = ?", (student_id, course_id))

    # Re-rank remaining selections
    cursor.execute("SELECT id FROM selections WHERE student_id = ? ORDER BY preference_rank ASC", (student_id,))
    remaining = cursor.fetchall()
    for idx, row in enumerate(remaining, start=1):
        cursor.execute("UPDATE selections SET preference_rank = ? WHERE id = ?", (idx, row['id']))

    conn.commit()
    conn.close()

    flash('Course removed from your elective selection.', 'info')
    return redirect(url_for('selection_module'))

@app.route('/student/selection/rank', methods=['POST'])
@student_required
def update_preference_rank():
    """Updates order/rank of selected courses."""
    student_id = session.get('student_id')
    ranks_data = request.form.to_dict()  # e.g., rank_selection_id = rank_num

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT status FROM selection_submissions WHERE student_id = ?", (student_id,))
    sub = cursor.fetchone()
    if sub and sub['status'] in ('Submitted', 'Approved'):
        conn.close()
        flash('Selections already submitted and locked.', 'warning')
        return redirect(url_for('selection_module'))

    for key, value in ranks_data.items():
        if key.startswith('rank_'):
            try:
                sel_id = int(key.replace('rank_', ''))
                rank = int(value)
                cursor.execute("UPDATE selections SET preference_rank = ? WHERE id = ? AND student_id = ?", (rank, sel_id, student_id))
            except ValueError:
                pass

    conn.commit()
    conn.close()
    flash('Preference ranking updated successfully.', 'success')
    return redirect(url_for('selection_module'))

@app.route('/student/selection/submit', methods=['POST'])
@student_required
def submit_final_selections():
    """Final submission of elective choices."""
    student_id = session.get('student_id')
    conn = get_db_connection()
    cursor = conn.cursor()

    # Get selections
    cursor.execute('''
    SELECT s.id, c.credits, c.slot, c.code, c.name
    FROM selections s
    JOIN courses c ON s.course_id = c.id
    WHERE s.student_id = ?
    ''', (student_id,))
    selections = cursor.fetchall()

    if not selections:
        conn.close()
        flash('You must select at least one elective course before submitting.', 'warning')
        return redirect(url_for('selection_module'))

    total_credits = sum([c['credits'] for c in selections])
    if total_credits < 6:
        conn.close()
        flash(f'Total selected credits ({total_credits}) are below the minimum required 6 credits.', 'danger')
        return redirect(url_for('selection_module'))

    if total_credits > 12:
        conn.close()
        flash(f'Total selected credits ({total_credits}) exceed the maximum allowable 12 credits.', 'danger')
        return redirect(url_for('selection_module'))

    # Check for duplicate timetable slots
    slots = [c['slot'] for c in selections if c['slot']]
    if len(slots) != len(set(slots)):
        conn.close()
        flash('Timetable slot conflict detected! You cannot select two courses scheduled in the same time slot.', 'danger')
        return redirect(url_for('selection_module'))

    # Minimum 3 Electives Advisory Validation
    if len(selections) < 3:
        cursor.execute("SELECT COUNT(*) AS total_eligible FROM recommendations WHERE student_id = ? AND is_eligible = 1", (student_id,))
        elig_row = cursor.fetchone()
        total_eligible = elig_row['total_eligible'] if elig_row else 0
        confirmed_fewer = request.form.get('confirm_fewer_electives') == '1'

        if total_eligible >= 3 and not confirmed_fewer:
            conn.close()
            flash(
                f'University guidelines recommend selecting at least 3 electives (you currently have {len(selections)} selected). '
                f'Please explore Section B (Additional Alternatives) for foundational theory or complementary courses, '
                f'or check the confirmation box below to submit with {len(selections)} electives.',
                'warning'
            )
            return redirect(url_for('selection_module'))

    # Insert or update submission
    cursor.execute('''
    INSERT INTO selection_submissions (student_id, total_credits, status, submission_date)
    VALUES (?, ?, 'Submitted', CURRENT_TIMESTAMP)
    ON CONFLICT(student_id) DO UPDATE SET
        total_credits = excluded.total_credits,
        status = 'Submitted',
        submission_date = CURRENT_TIMESTAMP
    ''', (student_id, total_credits))

    conn.commit()
    conn.close()

    flash('Congratulations! Your elective course preferences have been successfully submitted.', 'success')
    return redirect(url_for('selection_module'))

# -------------------------------------------------------------
# ADMIN MODULE
# -------------------------------------------------------------

@app.route('/admin/dashboard')
@admin_required
def admin_dashboard():
    """Administrator dashboard overview with key KPI metrics and quick tables."""
    conn = get_db_connection()
    cursor = conn.cursor()

    # Stats
    cursor.execute("SELECT COUNT(*) AS count FROM students")
    total_students = cursor.fetchone()['count']

    cursor.execute("SELECT COUNT(*) AS count FROM courses")
    total_courses = cursor.fetchone()['count']

    cursor.execute("SELECT COUNT(*) AS count FROM selection_submissions WHERE status = 'Submitted' OR status = 'Approved'")
    total_submissions = cursor.fetchone()['count']

    cursor.execute("SELECT COUNT(*) AS count FROM selection_submissions WHERE status = 'Approved'")
    approved_count = cursor.fetchone()['count']

    # Most popular electives (courses with highest selections)
    cursor.execute('''
    SELECT c.code, c.name, c.domain, c.credits, COUNT(s.id) AS selection_count,
           c.available_seats, c.total_seats
    FROM courses c
    LEFT JOIN selections s ON c.id = s.course_id
    GROUP BY c.id
    ORDER BY selection_count DESC
    LIMIT 5
    ''')
    popular_courses = cursor.fetchall()

    # Recent submissions
    cursor.execute('''
    SELECT sub.*, st.roll_number, st.full_name, st.department, st.cgpa
    FROM selection_submissions sub
    JOIN students st ON sub.student_id = st.id
    ORDER BY sub.submission_date DESC
    LIMIT 6
    ''')
    recent_submissions = cursor.fetchall()

    # CGPA Distribution Summary
    cursor.execute("SELECT COUNT(*) AS cnt FROM students WHERE cgpa IS NOT NULL AND cgpa < 7.0")
    cgpa_below_7 = cursor.fetchone()['cnt']
    cursor.execute("SELECT COUNT(*) AS cnt FROM students WHERE cgpa = 7.0")
    cgpa_equal_7 = cursor.fetchone()['cnt']
    cursor.execute("SELECT COUNT(*) AS cnt FROM students WHERE cgpa IS NOT NULL AND cgpa > 7.0")
    cgpa_above_7 = cursor.fetchone()['cnt']

    # Domain Selection Summary
    cursor.execute('''
    SELECT c.domain, COUNT(s.id) AS selection_count
    FROM courses c
    LEFT JOIN selections s ON c.id = s.course_id
    GROUP BY c.domain
    ORDER BY selection_count DESC
    ''')
    domain_summary = cursor.fetchall()

    conn.close()

    # GAT Model Statistics
    gat_stats = {}
    stats_file = os.path.join(os.path.dirname(__file__), 'database', 'gat_stats.json')
    if os.path.exists(stats_file):
        try:
            with open(stats_file, 'r') as f:
                gat_stats = json.load(f)
        except Exception:
            pass

    return render_template('admin_dashboard.html',
                           total_students=total_students,
                           total_courses=total_courses,
                           total_submissions=total_submissions,
                           approved_count=approved_count,
                           popular_courses=popular_courses,
                           recent_submissions=recent_submissions,
                           cgpa_below_7=cgpa_below_7,
                           cgpa_equal_7=cgpa_equal_7,
                           cgpa_above_7=cgpa_above_7,
                           domain_summary=domain_summary,
                           gat_stats=gat_stats)

@app.route('/admin/courses')
@admin_required
def admin_courses():
    """Manage elective courses catalog."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('''
    SELECT c.*, COUNT(s.id) AS enrolled_count
    FROM courses c
    LEFT JOIN selections s ON c.id = s.course_id
    GROUP BY c.id
    ORDER BY c.code ASC
    ''')
    courses = cursor.fetchall()
    conn.close()
    return render_template('admin_courses.html', courses=courses)

@app.route('/admin/course/add', methods=['GET', 'POST'])
@admin_required
def admin_add_course():
    """Add a new elective course."""
    if request.method == 'POST':
        code = request.form.get('code', '').strip().upper()
        name = request.form.get('name', '').strip()
        domain = request.form.get('domain', '').strip()
        description = request.form.get('description', '').strip()
        credits_val = int(request.form.get('credits', 3))
        prerequisites = request.form.get('prerequisites', '').strip()
        required_skills = request.form.get('required_skills', '').strip()
        career_opportunities = request.form.get('career_opportunities', '').strip()
        faculty_name = request.form.get('faculty_name', '').strip()
        total_seats = int(request.form.get('total_seats', 60))
        available_seats = int(request.form.get('available_seats', total_seats))
        workload = request.form.get('workload', 'Moderate')
        slot = request.form.get('slot', 'Slot A')
        min_cgpa = float(request.form.get('min_cgpa', 6.0))
        syllabus = request.form.get('syllabus', '').strip()

        if not (code and name and domain and faculty_name):
            flash('Code, name, domain and faculty name are required.', 'warning')
            return render_template('admin_course_form.html', action='Add', course={})

        conn = get_db_connection()
        cursor = conn.cursor()

        # Check existing code
        cursor.execute("SELECT id FROM courses WHERE code = ?", (code,))
        if cursor.fetchone():
            conn.close()
            flash(f'Course with code {code} already exists.', 'danger')
            return render_template('admin_course_form.html', action='Add', course=request.form)

        cursor.execute('''
        INSERT INTO courses (
            code, name, description, domain, credits, prerequisites,
            required_skills, career_opportunities, faculty_name,
            available_seats, total_seats, workload, slot, min_cgpa, syllabus
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            code, name, description, domain, credits_val, prerequisites,
            required_skills, career_opportunities, faculty_name,
            available_seats, total_seats, workload, slot, min_cgpa, syllabus
        ))
        conn.commit()
        conn.close()

        flash(f'Elective course "{name}" ({code}) added successfully!', 'success')
        return redirect(url_for('admin_courses'))

    return render_template('admin_course_form.html', action='Add', course={})

@app.route('/admin/course/edit/<int:course_id>', methods=['GET', 'POST'])
@admin_required
def admin_edit_course(course_id):
    """Edit an existing elective course."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM courses WHERE id = ?", (course_id,))
    course = cursor.fetchone()

    if not course:
        conn.close()
        flash('Course not found.', 'danger')
        return redirect(url_for('admin_courses'))

    if request.method == 'POST':
        code = request.form.get('code', '').strip().upper()
        name = request.form.get('name', '').strip()
        domain = request.form.get('domain', '').strip()
        description = request.form.get('description', '').strip()
        credits_val = int(request.form.get('credits', 3))
        prerequisites = request.form.get('prerequisites', '').strip()
        required_skills = request.form.get('required_skills', '').strip()
        career_opportunities = request.form.get('career_opportunities', '').strip()
        faculty_name = request.form.get('faculty_name', '').strip()
        total_seats = int(request.form.get('total_seats', 60))
        available_seats = int(request.form.get('available_seats', total_seats))
        workload = request.form.get('workload', 'Moderate')
        slot = request.form.get('slot', 'Slot A')
        min_cgpa = float(request.form.get('min_cgpa', 6.0))
        syllabus = request.form.get('syllabus', '').strip()

        cursor.execute('''
        UPDATE courses SET
            code = ?, name = ?, description = ?, domain = ?, credits = ?,
            prerequisites = ?, required_skills = ?, career_opportunities = ?,
            faculty_name = ?, available_seats = ?, total_seats = ?,
            workload = ?, slot = ?, min_cgpa = ?, syllabus = ?
        WHERE id = ?
        ''', (
            code, name, description, domain, credits_val, prerequisites,
            required_skills, career_opportunities, faculty_name,
            available_seats, total_seats, workload, slot, min_cgpa, syllabus,
            course_id
        ))
        conn.commit()
        conn.close()

        flash(f'Course "{name}" updated successfully.', 'success')
        return redirect(url_for('admin_courses'))

    conn.close()
    return render_template('admin_course_form.html', action='Edit', course=course)

@app.route('/admin/course/delete/<int:course_id>', methods=['POST'])
@admin_required
def admin_delete_course(course_id):
    """Delete an elective course."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM courses WHERE id = ?", (course_id,))
    conn.commit()
    conn.close()
    flash('Course deleted successfully.', 'info')
    return redirect(url_for('admin_courses'))

@app.route('/admin/students')
@admin_required
def admin_students():
    """View registered students with preference and submission status."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('''
    SELECT st.*, u.email, u.username,
           CASE WHEN p.id IS NOT NULL THEN 1 ELSE 0 END AS has_preferences,
           sub.status AS submission_status,
           sub.total_credits AS submitted_credits,
           sub.submission_date
    FROM students st
    JOIN users u ON st.user_id = u.id
    LEFT JOIN preferences p ON st.id = p.student_id
    LEFT JOIN selection_submissions sub ON st.id = sub.student_id
    ORDER BY st.roll_number ASC
    ''')
    students = cursor.fetchall()
    conn.close()
    return render_template('admin_students.html', students=students)

@app.route('/admin/selections')
@admin_required
def admin_selections():
    """View all student elective selections and approve/reject submissions."""
    status_filter = request.args.get('status', 'all')
    dept_filter = request.args.get('department', 'all')

    conn = get_db_connection()
    cursor = conn.cursor()

    # Get departments for filtering
    cursor.execute("SELECT DISTINCT department FROM students ORDER BY department ASC")
    departments = [r['department'] for r in cursor.fetchall()]

    query = '''
    SELECT sub.*, st.roll_number, st.full_name, st.department, st.cgpa,
           GROUP_CONCAT(c.code || ' - ' || c.name, ' | ') AS selected_courses_list
    FROM selection_submissions sub
    JOIN students st ON sub.student_id = st.id
    LEFT JOIN selections s ON st.id = s.student_id
    LEFT JOIN courses c ON s.course_id = c.id
    WHERE 1=1
    '''
    params = []

    if status_filter != 'all':
        query += " AND sub.status = ?"
        params.append(status_filter)

    if dept_filter != 'all':
        query += " AND st.department = ?"
        params.append(dept_filter)

    query += " GROUP BY sub.id ORDER BY sub.submission_date DESC"

    cursor.execute(query, params)
    submissions = cursor.fetchall()
    conn.close()

    return render_template('admin_selections.html',
                           submissions=submissions,
                           departments=departments,
                           selected_status=status_filter,
                           selected_dept=dept_filter)

@app.route('/admin/submission/status/<int:submission_id>', methods=['POST'])
@admin_required
def update_submission_status(submission_id):
    """Admin updates status of a student submission (Approved, Rejected, Draft)."""
    new_status = request.form.get('status', 'Submitted')
    remarks = request.form.get('admin_remarks', '').strip()

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('''
    UPDATE selection_submissions
    SET status = ?, admin_remarks = ?
    WHERE id = ?
    ''', (new_status, remarks, submission_id))
    conn.commit()
    conn.close()

    flash(f'Submission status updated to {new_status}.', 'success')
    return redirect(url_for('admin_selections'))

@app.route('/admin/reports')
@admin_required
def admin_reports():
    """Reports and Analytics dashboard with Chart.js visual data."""
    return render_template('reports.html')

@app.route('/admin/settings', methods=['POST'])
@admin_required
def update_settings():
    """Update deadline and credit thresholds."""
    deadline = request.form.get('selection_deadline', '').strip()
    status = request.form.get('submission_status', 'Open')
    semester = request.form.get('academic_semester', 'Spring 2027')

    conn = get_db_connection()
    cursor = conn.cursor()

    if deadline:
        cursor.execute("UPDATE system_settings SET value = ? WHERE key = 'selection_deadline'", (deadline,))
    if status:
        cursor.execute("UPDATE system_settings SET value = ? WHERE key = 'submission_status'", (status,))
    if semester:
        cursor.execute("UPDATE system_settings SET value = ? WHERE key = 'academic_semester'", (semester,))

    conn.commit()
    conn.close()

    flash('System settings updated successfully.', 'success')
    return redirect(url_for('admin_dashboard'))

# -------------------------------------------------------------
# CHART.JS ANALYTICS API & CSV EXPORTS
# -------------------------------------------------------------

@app.route('/api/analytics')
@admin_required
def api_analytics():
    """Provides structured JSON data for Chart.js visual charts."""
    conn = get_db_connection()
    cursor = conn.cursor()

    # 1. Most Popular Electives (Course code and selection count)
    cursor.execute('''
    SELECT c.code, c.name, COUNT(s.id) AS selection_count
    FROM courses c
    LEFT JOIN selections s ON c.id = s.course_id
    GROUP BY c.id
    ORDER BY selection_count DESC
    LIMIT 8
    ''')
    popular = cursor.fetchall()
    popular_labels = [f"{row['code']} - {row['name'][:18]}..." for row in popular]
    popular_data = [row['selection_count'] for row in popular]

    # 2. Course Selection by Domain
    cursor.execute('''
    SELECT c.domain, COUNT(s.id) AS count
    FROM courses c
    JOIN selections s ON c.id = s.course_id
    GROUP BY c.domain
    ORDER BY count DESC
    ''')
    domain_rows = cursor.fetchall()
    domain_labels = [row['domain'] for row in domain_rows]
    domain_data = [row['count'] for row in domain_rows]

    # 3. Student Interest Distribution
    cursor.execute("SELECT interests FROM preferences")
    pref_rows = cursor.fetchall()
    interest_counts = {}
    for r in pref_rows:
        interests = parse_list(r['interests'])
        for item in interests:
            interest_counts[item] = interest_counts.get(item, 0) + 1

    interest_labels = list(interest_counts.keys())
    interest_data = list(interest_counts.values())

    # 4. Course Demand vs Capacity Analysis
    cursor.execute('''
    SELECT c.code, c.available_seats, c.total_seats, COUNT(s.id) AS demand
    FROM courses c
    LEFT JOIN selections s ON c.id = s.course_id
    GROUP BY c.id
    ORDER BY demand DESC
    LIMIT 8
    ''')
    demand_rows = cursor.fetchall()
    demand_labels = [row['code'] for row in demand_rows]
    capacity_data = [row['total_seats'] for row in demand_rows]
    demand_data = [row['demand'] for row in demand_rows]

    # 5. Student CGPA Distribution
    cursor.execute("SELECT cgpa FROM students WHERE cgpa IS NOT NULL")
    cgpa_rows = cursor.fetchall()
    cgpa_bins = {
        '< 6.0': 0,
        '6.0 - 6.99': 0,
        '7.0 - 7.99': 0,
        '8.0 - 8.99': 0,
        '9.0 - 10.0': 0
    }
    for row in cgpa_rows:
        c = float(row['cgpa'])
        if c < 6.0:
            cgpa_bins['< 6.0'] += 1
        elif c < 7.0:
            cgpa_bins['6.0 - 6.99'] += 1
        elif c < 8.0:
            cgpa_bins['7.0 - 7.99'] += 1
        elif c < 9.0:
            cgpa_bins['8.0 - 8.99'] += 1
        else:
            cgpa_bins['9.0 - 10.0'] += 1

    cgpa_labels = list(cgpa_bins.keys())
    cgpa_data = list(cgpa_bins.values())

    conn.close()

    # 6. GAT Model Statistics
    gat_stats = {}
    stats_file = os.path.join(os.path.dirname(__file__), 'database', 'gat_stats.json')
    if os.path.exists(stats_file):
        try:
            with open(stats_file, 'r') as f:
                gat_stats = json.load(f)
        except Exception:
            pass

    return jsonify({
        'popular': {
            'labels': popular_labels,
            'data': popular_data
        },
        'domains': {
            'labels': domain_labels,
            'data': domain_data
        },
        'interests': {
            'labels': interest_labels,
            'data': interest_data
        },
        'demand': {
            'labels': demand_labels,
            'capacity': capacity_data,
            'demand': demand_data
        },
        'cgpa': {
            'labels': cgpa_labels,
            'data': cgpa_data
        },
        'gat': gat_stats
    })

@app.route('/admin/export/selections')
@admin_required
def export_selections_csv():
    """Generates and downloads a CSV export of all student selections using Pandas."""
    conn = get_db_connection()
    query = '''
    SELECT st.roll_number AS "Roll Number",
           st.full_name AS "Student Name",
           st.department AS "Department",
           st.semester AS "Semester",
           st.cgpa AS "CGPA",
           s.preference_rank AS "Choice Rank",
           c.code AS "Course Code",
           c.name AS "Course Name",
           c.domain AS "Domain",
           c.credits AS "Credits",
           c.slot AS "Slot",
           sub.status AS "Submission Status",
           sub.submission_date AS "Submission Timestamp"
    FROM selections s
    JOIN students st ON s.student_id = st.id
    JOIN courses c ON s.course_id = c.id
    LEFT JOIN selection_submissions sub ON st.id = sub.student_id
    ORDER BY st.roll_number ASC, s.preference_rank ASC
    '''
    df = pd.read_sql_query(query, conn)
    conn.close()

    output = io.BytesIO()
    df.to_csv(output, index=False, encoding='utf-8')
    output.seek(0)

    filename = f"student_elective_selections_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    return send_file(
        output,
        mimetype='text/csv',
        as_attachment=True,
        download_name=filename
    )

@app.route('/admin/export/demand')
@admin_required
def export_demand_csv():
    """Generates and downloads a CSV export of elective course demand analytics."""
    conn = get_db_connection()
    query = '''
    SELECT c.code AS "Course Code",
           c.name AS "Course Name",
           c.domain AS "Domain",
           c.credits AS "Credits",
           c.faculty_name AS "Faculty",
           c.workload AS "Workload",
           c.total_seats AS "Total Capacity",
           c.available_seats AS "Available Seats",
           COUNT(s.id) AS "Total Students Applied",
           ROUND(COUNT(s.id) * 100.0 / NULLIF(c.total_seats, 0), 1) AS "Occupancy Demand %"
    FROM courses c
    LEFT JOIN selections s ON c.id = s.course_id
    GROUP BY c.id
    ORDER BY "Total Students Applied" DESC
    '''
    df = pd.read_sql_query(query, conn)
    conn.close()

    output = io.BytesIO()
    df.to_csv(output, index=False, encoding='utf-8')
    output.seek(0)

    filename = f"course_demand_analysis_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    return send_file(
        output,
        mimetype='text/csv',
        as_attachment=True,
        download_name=filename
    )

@app.route('/admin/database-viewer')
@admin_required
def admin_database_viewer():
    """Interactive GUI Database Viewer inside the web portal."""
    viewer_path = os.path.join(os.path.dirname(__file__), 'database_viewer.html')
    if not os.path.exists(viewer_path):
        import generate_db_viewer
        generate_db_viewer.generate_viewer()
    return send_file(viewer_path)

if __name__ == '__main__':
    # Default development server configuration
    app.run(host='0.0.0.0', port=5000, debug=True)
