"""
Seeds foundational theory courses into the elective course catalogue in elective.db.
These foundational courses provide high-quality fallback and alternative recommendations
as requested by university curriculum guidelines.
"""
import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'database', 'elective.db')

FOUNDATIONAL_COURSES = [
    (
        'CS301',
        'Data Structures',
        'Core computing theory covering linear and non-linear data structures, trees, graphs, sorting, and algorithmic complexity analysis.',
        'Core Computing',
        3,
        'Programming in C',
        'C, C++, Python',
        'Software Developer, Systems Engineer, Backend Engineer',
        'Prof. Sanjay Mehta',
        50,
        60,
        'Moderate',
        'Slot A',
        5.0,
        'Unit 1: Arrays, Stacks, Queues. Unit 2: Trees & Heaps. Unit 3: Graph Algorithms. Unit 4: Hashing & Complexity Analysis.'
    ),
    (
        'CS302',
        'Database Management Systems',
        'Relational database architecture, ER modeling, SQL querying, normalization, indexing, transaction processing, and concurrency control.',
        'Data Science',
        3,
        'Data Structures',
        'SQL, Python',
        'Database Administrator, Data Analyst, Backend Developer',
        'Dr. Rajesh Kulkarni',
        55,
        60,
        'Moderate',
        'Slot B',
        5.0,
        'Unit 1: Relational Model & Algebra. Unit 2: Advanced SQL. Unit 3: Normalization (1NF to BCNF). Unit 4: ACID & Concurrency.'
    ),
    (
        'CS303',
        'Operating Systems',
        'Operating systems design, process scheduling, memory management, virtual memory, synchronization primitives, file systems, and IPC.',
        'Systems Engineering',
        3,
        'Data Structures',
        'C, C++',
        'Systems Programmer, Cloud Engineer, Infrastructure Engineer',
        'Prof. Meera Sen',
        50,
        60,
        'Moderate',
        'Slot C',
        5.0,
        'Unit 1: Processes & Threads. Unit 2: CPU Scheduling. Unit 3: Memory Management & Paging. Unit 4: Deadlocks & File Systems.'
    ),
    (
        'CS304',
        'Computer Networks',
        'OSI and TCP/IP protocol stacks, socket programming, routing algorithms, transport layer protocols (TCP/UDP), and network security.',
        'Computer Networks',
        3,
        'Operating Systems',
        'Python, C',
        'Network Engineer, Cyber Security Analyst, Cloud Engineer',
        'Dr. Vikram Seth',
        50,
        60,
        'Moderate',
        'Slot D',
        5.0,
        'Unit 1: Network Models & Physical Layer. Unit 2: Data Link Layer & MAC. Unit 3: Routing & IP Addressing. Unit 4: TCP/UDP & Applications.'
    ),
    (
        'CS305',
        'Linear Algebra',
        'Matrix operations, vector spaces, eigenvalues, eigenvectors, singular value decomposition (SVD), and applications in machine learning.',
        'Mathematical Foundations',
        3,
        'Calculus & Basic Mathematics',
        'Python',
        'Machine Learning Engineer, Data Scientist, Research Analyst',
        'Dr. Priya Nair',
        60,
        65,
        'Moderate',
        'Slot E',
        5.0,
        'Unit 1: Matrices & Systems of Equations. Unit 2: Vector Spaces & Basis. Unit 3: Eigenvalues & Diagonalization. Unit 4: SVD & PCA.'
    ),
    (
        'CS306',
        'Python Programming',
        'Comprehensive problem-solving with Python: object-oriented programming, data structures, functional paradigms, standard libraries, and scripting.',
        'Programming Foundations',
        3,
        'Introduction to Programming',
        'Python',
        'Software Developer, Python Developer, Automation Engineer',
        'Prof. Rohan Verma',
        65,
        70,
        'Easy',
        'Slot F',
        5.0,
        'Unit 1: Syntax & Data Types. Unit 2: OOP & Exception Handling. Unit 3: Collections & Generators. Unit 4: File I/O & Modules.'
    ),
    (
        'CS307',
        'Design and Analysis of Algorithms (DAA)',
        'Advanced algorithmic design paradigms: divide and conquer, dynamic programming, greedy algorithms, branch and bound, and NP-completeness.',
        'Core Computing',
        3,
        'Data Structures',
        'C++, Python, Java',
        'Algorithm Engineer, Software Developer, Systems Architect',
        'Dr. Arvind Sharma',
        45,
        50,
        'Challenging',
        'Slot B',
        5.0,
        'Unit 1: Asymptotic Analysis & Recurrences. Unit 2: Divide & Conquer and Greedy. Unit 3: Dynamic Programming. Unit 4: P vs NP & Approximations.'
    ),
    (
        'CS308',
        'Discrete Mathematics',
        'Mathematical foundations of computer science: propositional logic, set theory, combinatorics, recurrence relations, graph theory, and Boolean algebra.',
        'Mathematical Foundations',
        3,
        'Basic Mathematics',
        'Python',
        'Algorithm Engineer, Research Scientist, Cryptographer',
        'Dr. Suresh Reddy',
        55,
        60,
        'Moderate',
        'Slot C',
        5.0,
        'Unit 1: Sets, Relations & Functions. Unit 2: Propositional & Predicate Logic. Unit 3: Combinatorics & Counting. Unit 4: Graphs & Trees.'
    )
]

def seed_foundational():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    inserted = 0
    for c in FOUNDATIONAL_COURSES:
        cursor.execute("SELECT id FROM courses WHERE code = ?", (c[0],))
        if not cursor.fetchone():
            cursor.execute('''
            INSERT INTO courses (
                code, name, description, domain, credits, prerequisites,
                required_skills, career_opportunities, faculty_name,
                available_seats, total_seats, workload, slot, min_cgpa, syllabus
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', c)
            inserted += 1
            course_id = cursor.lastrowid
            # Also insert prerequisite record
            if c[5]:
                for prereq in [p.strip() for p in c[5].split(',') if p.strip()]:
                    cursor.execute('''
                    INSERT OR IGNORE INTO prerequisites (course_id, prerequisite_name, is_mandatory, min_grade)
                    VALUES (?, ?, 1, 'Pass')
                    ''', (course_id, prereq))

    conn.commit()
    total = cursor.execute("SELECT COUNT(*) FROM courses").fetchone()[0]
    conn.close()
    print(f"Added {inserted} foundational courses. Total courses in catalogue: {total}")

if __name__ == '__main__':
    seed_foundational()
