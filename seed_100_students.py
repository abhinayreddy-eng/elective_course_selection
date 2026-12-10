"""
Seed at least 100 realistic demonstration student records into the existing SQLite database.
Follows existing schema: users, students, preferences, and selections.
Demonstration data is clearly labeled.
"""
import sqlite3
import os
import json
import random
from werkzeug.security import generate_password_hash

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'database', 'elective.db')

FIRST_NAMES = [
    "Aarav", "Vivaan", "Aditya", "Vihaan", "Arjun", "Sai", "Reyansh", "Ayaan", "Krishna", "Ishaan",
    "Shaurya", "Atharva", "Advik", "Pranav", "Advaith", "Aaryan", "Dhruv", "Kabir", "Rudra", "Anay",
    "Diya", "Saanvi", "Aanya", "Aadhya", "Pari", "Ananya", "Myra", "Kiara", "Riya", "Isha",
    "Anvi", "Fatima", "Navya", "Avani", "Tanvi", "Zara", "Trisha", "Sara", "Tara", "Nisha"
]

LAST_NAMES = [
    "Patel", "Sharma", "Verma", "Singh", "Gupta", "Nair", "Reddy", "Kulkarni", "Mehta", "Bose",
    "Chopra", "Iyer", "Rao", "Joshi", "Das", "Bhat", "Deshmukh", "Malhotra", "Kapoor", "Saxena"
]

DOMAINS = [
    'Artificial Intelligence', 'Data Science', 'Web Development',
    'Cloud Computing', 'Cyber Security', 'IoT', 'Blockchain'
]

CAREERS_BY_DOMAIN = {
    'Artificial Intelligence': ['AI Engineer', 'Machine Learning Engineer', 'Research Scientist'],
    'Data Science': ['Data Scientist', 'Data Analyst', 'Business Analyst'],
    'Web Development': ['Software Developer', 'Full Stack Developer', 'Frontend Engineer'],
    'Cloud Computing': ['Cloud Engineer', 'DevOps Specialist', 'Solutions Architect'],
    'Cyber Security': ['Cyber Security Analyst', 'Information Security Officer', 'Penetration Tester'],
    'IoT': ['IoT Specialist', 'Embedded Systems Engineer', 'Hardware Integration Lead'],
    'Blockchain': ['Blockchain Developer', 'Smart Contract Auditor', 'Software Developer']
}

SKILLS_ALL = ['Python', 'Java', 'C', 'C++', 'JavaScript', 'SQL']
PREREQS_ALL = [
    'Data Structures & Algorithms', 'Python Basics', 'Linear Algebra & Statistics',
    'Database Management Systems', 'Operating Systems', 'Computer Networks',
    'Web Fundamentals', 'Programming in C', 'Object-Oriented Programming'
]

def generate_students(count=110):
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")
    cursor = conn.cursor()

    # Get course map: code -> id, min_cgpa, domain
    cursor.execute("SELECT id, code, domain, min_cgpa FROM courses")
    courses = cursor.fetchall()
    course_by_code = {c[1]: {'id': c[0], 'domain': c[2], 'min_cgpa': c[3]} for c in courses}
    course_by_domain = {}
    for c in courses:
        course_by_domain.setdefault(c[2], []).append(c[0])

    # Hash demo password once
    demo_pw_hash = generate_password_hash('Password@123')

    # Prepare CGPAs:
    # 40 students with CGPA < 7.0 (5.10 to 6.95)
    # 15 students with CGPA == 7.0
    # 55 students with CGPA > 7.0 (7.05 to 9.85)
    random.seed(42)  # reproducible demonstration data

    low_cgpas = [round(random.uniform(5.15, 6.95), 2) for _ in range(40)]
    mid_cgpas = [7.00 for _ in range(15)]
    high_cgpas = [round(random.uniform(7.05, 9.85), 2) for _ in range(55)]
    all_cgpas = low_cgpas + mid_cgpas + high_cgpas
    random.shuffle(all_cgpas)

    inserted_users = 0
    inserted_students = 0
    inserted_prefs = 0
    inserted_selections = 0

    departments = [
        'Computer Science & Engineering',
        'Information Technology',
        'Data Science & AI',
        'Electronics & Computer Engineering'
    ]

    for idx, cgpa in enumerate(all_cgpas, start=101):
        roll_number = f"CS2023{idx:03d}"
        username = f"demo_student_{idx}"
        email = f"demo{idx}@demo.university.edu"
        fname = random.choice(FIRST_NAMES)
        lname = random.choice(LAST_NAMES)
        full_name = f"{fname} {lname} [Demo {idx}]"
        dept = random.choice(departments)

        # Check if user already exists
        cursor.execute("SELECT id FROM users WHERE username = ? OR email = ?", (username, email))
        if cursor.fetchone():
            continue

        # Insert into users
        cursor.execute('''
        INSERT INTO users (username, email, password_hash, role)
        VALUES (?, ?, ?, 'student')
        ''', (username, email, demo_pw_hash))
        user_id = cursor.lastrowid
        inserted_users += 1

        # Insert into students
        cursor.execute('''
        INSERT INTO students (user_id, roll_number, full_name, department, semester, cgpa)
        VALUES (?, ?, ?, ?, 6, ?)
        ''', (user_id, roll_number, full_name, dept, cgpa))
        student_id = cursor.lastrowid
        inserted_students += 1

        # Determine realistic preferences based on CGPA and random profile
        primary_domain = random.choice(DOMAINS)
        secondary_domains = [d for d in DOMAINS if d != primary_domain]
        num_interests = random.choice([1, 2, 3])
        student_interests = [primary_domain] + random.sample(secondary_domains, num_interests - 1)

        # Career goals aligned with interests
        careers = []
        for d in student_interests:
            careers.extend(CAREERS_BY_DOMAIN.get(d, ['Software Developer']))
        student_careers = list(dict.fromkeys(random.sample(careers, min(len(careers), random.choice([1, 2, 3])))))

        # Skills
        num_skills = random.choice([2, 3, 4, 5])
        student_skills = random.sample(SKILLS_ALL, num_skills)
        if primary_domain in ['Artificial Intelligence', 'Data Science'] and 'Python' not in student_skills:
            student_skills.append('Python')

        # Completed Prerequisites: based on CGPA
        if cgpa >= 7.5:
            num_prereqs = random.choice([5, 6, 7, 8])
        elif cgpa >= 7.0:
            num_prereqs = random.choice([4, 5, 6])
        else:
            num_prereqs = random.choice([2, 3, 4])
        student_prereqs = random.sample(PREREQS_ALL, min(num_prereqs, len(PREREQS_ALL)))

        # Workload preference
        if cgpa >= 8.0:
            workload_pref = random.choice(['Moderate', 'Challenging', 'Challenging'])
        elif cgpa >= 7.0:
            workload_pref = random.choice(['Moderate', 'Moderate', 'Challenging'])
        else:
            workload_pref = random.choice(['Easy', 'Moderate', 'Moderate'])

        # Insert into preferences
        cursor.execute('''
        INSERT INTO preferences (
            student_id, interests, career_goals, programming_skills,
            cgpa, completed_prerequisites, workload_preference
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (
            student_id,
            json.dumps(student_interests),
            json.dumps(student_careers),
            json.dumps(student_skills),
            cgpa,
            json.dumps(student_prereqs),
            workload_pref
        ))
        inserted_prefs += 1

        # Insert previous elective selections (1 to 3 electives)
        # Select eligible courses matching interest domain or foundational
        candidate_course_ids = []
        for d in student_interests:
            candidate_course_ids.extend(course_by_domain.get(d, []))
        # Add some foundational courses as candidates
        candidate_course_ids.extend(course_by_domain.get('Core Computing', []))
        candidate_course_ids.extend(course_by_domain.get('Mathematical Foundations', []))
        candidate_course_ids.extend(course_by_domain.get('Programming Foundations', []))
        candidate_course_ids = list(dict.fromkeys(candidate_course_ids))

        # Filter by cgpa
        eligible_candidates = [
            cid for cid in candidate_course_ids
            if next((c['min_cgpa'] for c in course_by_code.values() if c['id'] == cid), 6.0) <= cgpa
        ]
        if not eligible_candidates:
            eligible_candidates = [c['id'] for c in courses if c[3] <= cgpa]

        if eligible_candidates:
            num_selections = min(len(eligible_candidates), random.choice([1, 2, 3]))
            chosen_courses = random.sample(eligible_candidates, num_selections)
            for rank, cid in enumerate(chosen_courses, start=1):
                cursor.execute('''
                INSERT OR IGNORE INTO selections (student_id, course_id, preference_rank)
                VALUES (?, ?, ?)
                ''', (student_id, cid, rank))
                inserted_selections += 1

    conn.commit()

    # Summary
    total_users = cursor.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    total_students = cursor.execute("SELECT COUNT(*) FROM students").fetchone()[0]
    total_prefs = cursor.execute("SELECT COUNT(*) FROM preferences").fetchone()[0]
    total_selections = cursor.execute("SELECT COUNT(*) FROM selections").fetchone()[0]
    below_7 = cursor.execute("SELECT COUNT(*) FROM students WHERE cgpa < 7.0").fetchone()[0]
    exactly_7 = cursor.execute("SELECT COUNT(*) FROM students WHERE cgpa = 7.0").fetchone()[0]
    above_7 = cursor.execute("SELECT COUNT(*) FROM students WHERE cgpa > 7.0").fetchone()[0]

    conn.close()

    print(f"Successfully inserted {inserted_students} demonstration students!")
    print(f"Total Users: {total_users}")
    print(f"Total Students: {total_students}")
    print(f"Total Preferences: {total_prefs}")
    print(f"Total Selections: {total_selections}")
    print(f"CGPA Breakdown: Below 7.0 = {below_7}, Exactly 7.0 = {exactly_7}, Above 7.0 = {above_7}")

if __name__ == '__main__':
    generate_students(110)
