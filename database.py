"""
Database module for Assistance in Elective Course Selection application.
Handles SQLite schema creation, migrations, and sample data population.
"""

import sqlite3
import os
import json
from werkzeug.security import generate_password_hash

DB_PATH = os.path.join(os.path.dirname(__file__), 'database', 'elective.db')

def get_db_connection():
    """Returns a connection to the SQLite database with row factory enabled."""
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def init_db():
    """Initializes database tables and seeds demo records."""
    conn = get_db_connection()
    cursor = conn.cursor()

    # 1. Users Table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        email TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        role TEXT NOT NULL CHECK(role IN ('student', 'admin')),
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    ''')

    # 2. Students Table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS students (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER UNIQUE NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        roll_number TEXT UNIQUE NOT NULL,
        full_name TEXT NOT NULL,
        department TEXT NOT NULL,
        semester INTEGER NOT NULL DEFAULT 6,
        cgpa REAL DEFAULT 0.0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    ''')

    # 3. Courses Table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS courses (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        code TEXT UNIQUE NOT NULL,
        name TEXT NOT NULL,
        description TEXT NOT NULL,
        domain TEXT NOT NULL,
        credits INTEGER NOT NULL DEFAULT 3,
        prerequisites TEXT,
        required_skills TEXT,
        career_opportunities TEXT,
        faculty_name TEXT NOT NULL,
        available_seats INTEGER NOT NULL DEFAULT 60,
        total_seats INTEGER NOT NULL DEFAULT 60,
        workload TEXT DEFAULT 'Moderate',
        slot TEXT DEFAULT 'Slot A',
        min_cgpa REAL DEFAULT 6.0,
        syllabus TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    ''')

    # 4. Prerequisites Table (Detailed linking)
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS prerequisites (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
        prerequisite_name TEXT NOT NULL,
        is_mandatory INTEGER DEFAULT 1,
        min_grade TEXT DEFAULT 'C'
    )
    ''')

    # 5. Preferences Table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS preferences (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        student_id INTEGER UNIQUE NOT NULL REFERENCES students(id) ON DELETE CASCADE,
        interests TEXT NOT NULL,
        career_goals TEXT NOT NULL,
        programming_skills TEXT NOT NULL,
        cgpa REAL NOT NULL,
        completed_prerequisites TEXT,
        workload_preference TEXT NOT NULL,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    ''')

    # 6. Recommendations Table (Cached computed recommendations)
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS recommendations (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
        course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
        score REAL NOT NULL,
        interest_score REAL NOT NULL,
        career_score REAL NOT NULL,
        academic_score REAL NOT NULL,
        skill_score REAL NOT NULL,
        workload_score REAL NOT NULL,
        is_eligible INTEGER DEFAULT 1,
        ineligibility_reason TEXT,
        match_category TEXT NOT NULL,
        reasons TEXT NOT NULL,
        gat_score REAL DEFAULT NULL,
        hybrid_score REAL DEFAULT NULL,
        section TEXT DEFAULT 'A',
        alternative_reason TEXT DEFAULT NULL,
        computed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(student_id, course_id)
    )
    ''')

    # 7. Selections Table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS selections (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
        course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
        preference_rank INTEGER NOT NULL DEFAULT 1,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(student_id, course_id)
    )
    ''')

    # 8. Selection Submissions Table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS selection_submissions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        student_id INTEGER UNIQUE NOT NULL REFERENCES students(id) ON DELETE CASCADE,
        total_credits INTEGER NOT NULL DEFAULT 0,
        status TEXT DEFAULT 'Submitted' CHECK(status IN ('Draft', 'Submitted', 'Approved', 'Rejected')),
        submission_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        admin_remarks TEXT
    )
    ''')

    # 9. System Settings Table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS system_settings (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        key TEXT UNIQUE NOT NULL,
        value TEXT NOT NULL
    )
    ''')

    conn.commit()

    # Seed initial configuration if empty
    seed_settings(cursor)
    seed_sample_courses(cursor)
    seed_sample_users(cursor)

    conn.commit()
    conn.close()

def seed_settings(cursor):
    """Seeds default portal system settings."""
    defaults = [
        ('selection_deadline', '2026-12-15 23:59:59'),
        ('academic_semester', 'Spring 2027'),
        ('min_credits', '6'),
        ('max_credits', '12'),
        ('max_electives', '3'),
        ('submission_status', 'Open')
    ]
    for key, value in defaults:
        cursor.execute('''
        INSERT OR IGNORE INTO system_settings (key, value) VALUES (?, ?)
        ''', (key, value))

def seed_sample_courses(cursor):
    """Seeds at least 15 comprehensive elective courses."""
    courses_data = [
        (
            'CS401',
            'Artificial Intelligence',
            'Fundamental theories, heuristics, search algorithms, knowledge representation, logic, and intelligent agent systems.',
            'Artificial Intelligence',
            4,
            'Data Structures & Algorithms, Python Basics',
            'Python, C++',
            'AI Engineer, Machine Learning Engineer, Research Scientist',
            'Dr. Arvind Sharma',
            55,
            60,
            'Challenging',
            'Slot A',
            7.0,
            'Unit 1: Search algorithms & Game Theory. Unit 2: Knowledge Representation. Unit 3: Probabilistic Reasoning. Unit 4: Natural Learning agents.'
        ),
        (
            'CS402',
            'Machine Learning',
            'Supervised, unsupervised, reinforcement learning algorithms, regression, classification, clustering and model optimization.',
            'Artificial Intelligence',
            4,
            'Linear Algebra & Statistics, Python Basics',
            'Python, SQL',
            'Data Scientist, Machine Learning Engineer, Quantitative Analyst',
            'Prof. Priya Nair',
            48,
            60,
            'Challenging',
            'Slot B',
            7.5,
            'Unit 1: Supervised Learning (Linear, Logistic, SVM). Unit 2: Unsupervised (K-Means, PCA). Unit 3: Ensembles (Random Forest, XGBoost). Unit 4: Model evaluation.'
        ),
        (
            'CS403',
            'Data Science',
            'End-to-end data pipelines, exploratory data analysis, data storytelling, statistical hypothesis testing, and predictive modeling.',
            'Data Science',
            3,
            'Database Management Systems, Python Basics',
            'Python, SQL',
            'Data Scientist, Data Analyst, Business Analyst',
            'Dr. Rajesh Kulkarni',
            52,
            60,
            'Moderate',
            'Slot C',
            6.5,
            'Unit 1: EDA & Wrangling. Unit 2: Statistical Inference. Unit 3: Feature Engineering. Unit 4: Model Deployment & Dashboards.'
        ),
        (
            'CS404',
            'Cloud Computing',
            'Cloud architecture models (IaaS, PaaS, SaaS), virtualization, microservices, containerization with Docker and Kubernetes, and AWS/GCP orchestration.',
            'Cloud Computing',
            3,
            'Operating Systems, Computer Networks',
            'Java, Python',
            'Cloud Engineer, DevOps Specialist, Solutions Architect',
            'Prof. Meera Sen',
            58,
            60,
            'Moderate',
            'Slot D',
            6.0,
            'Unit 1: Cloud Architecture & Virtualization. Unit 2: Storage & Compute services. Unit 3: Docker & Kubernetes. Unit 4: Cloud Security & Serverless.'
        ),
        (
            'CS405',
            'Cyber Security',
            'Network security protocols, ethical hacking, cryptography, penetration testing, threat modeling, and defensive cyber security architectures.',
            'Cyber Security',
            3,
            'Computer Networks, Operating Systems',
            'C, C++, Python',
            'Cyber Security Analyst, Information Security Officer, Penetration Tester',
            'Dr. Vikram Seth',
            42,
            50,
            'Challenging',
            'Slot A',
            7.0,
            'Unit 1: Classical & Modern Cryptography. Unit 2: Network Defense & Firewalls. Unit 3: Web Application Vulnerabilities. Unit 4: Digital Forensics.'
        ),
        (
            'CS406',
            'Big Data Analytics',
            'Distributed storage and computing architectures including Hadoop, MapReduce, Apache Spark, NoSQL data storage, and streaming data analysis.',
            'Data Science',
            4,
            'Database Management Systems, Data Structures & Algorithms',
            'Java, Python, SQL',
            'Big Data Engineer, Data Architect, Data Scientist',
            'Prof. Ananya Roy',
            50,
            60,
            'Challenging',
            'Slot B',
            6.5,
            'Unit 1: Hadoop Ecosystem & HDFS. Unit 2: Spark Core & DataFrames. Unit 3: NoSQL (MongoDB, Cassandra). Unit 4: Streaming Analytics with Kafka.'
        ),
        (
            'CS407',
            'Web Development',
            'Modern full-stack web architectures, RESTful APIs, responsive interfaces, JavaScript frameworks, database integration, and web security.',
            'Web Development',
            3,
            'Web Fundamentals, Programming in C',
            'JavaScript, HTML5, Python',
            'Full Stack Developer, Software Developer, Frontend Engineer',
            'Prof. Rohan Verma',
            60,
            70,
            'Easy',
            'Slot C',
            5.5,
            'Unit 1: Semantic HTML5, CSS Grid, Flexbox. Unit 2: Modern JavaScript (ES6+). Unit 3: Backend APIs with Flask/Node. Unit 4: Database ORM and Security.'
        ),
        (
            'CS408',
            'Internet of Things',
            'Embedded sensor networks, IoT communication protocols (MQTT, CoAP), microcontrollers (Arduino, Raspberry Pi), and edge computing.',
            'IoT',
            3,
            'Computer Networks, Programming in C',
            'C, C++, Python',
            'IoT Specialist, Embedded Systems Engineer, Hardware Integration Lead',
            'Dr. Neha Gupta',
            45,
            50,
            'Moderate',
            'Slot D',
            6.0,
            'Unit 1: IoT Architecture & Sensors. Unit 2: Networking Protocols & Wireless tech. Unit 3: Arduino/Raspberry Pi Interfacing. Unit 4: Cloud IoT Platforms.'
        ),
        (
            'CS409',
            'Blockchain Technology',
            'Distributed ledger principles, consensus algorithms (PoW, PoS), smart contract development with Solidity, Ethereum ecosystem, and DeFi security.',
            'Blockchain',
            3,
            'Computer Networks, Data Structures & Algorithms',
            'JavaScript, C++, Java',
            'Blockchain Developer, Smart Contract Auditor, Software Developer',
            'Dr. Suresh Reddy',
            40,
            50,
            'Challenging',
            'Slot E',
            7.0,
            'Unit 1: Cryptographic Hashes & Ledgers. Unit 2: Consensus Protocols. Unit 3: Ethereum & Smart Contracts. Unit 4: Decentralized Applications (DApps).'
        ),
        (
            'CS410',
            'Computer Vision',
            'Image processing, feature extraction, object detection, segmentation, OpenCV, and convolutional neural networks for visual recognition.',
            'Artificial Intelligence',
            4,
            'Linear Algebra & Statistics, Python Basics',
            'Python, C++',
            'Computer Vision Specialist, AI Engineer, Autonomous Vehicle Engineer',
            'Dr. Arvind Sharma',
            35,
            45,
            'Challenging',
            'Slot F',
            7.5,
            'Unit 1: Image filtering & Spatial operations. Unit 2: Edge & Corner Detection. Unit 3: CNNs & YOLO for Object Detection. Unit 4: Image Segmentation.'
        ),
        (
            'CS411',
            'Natural Language Processing',
            'Text tokenization, syntax parsing, sentiment analysis, language models, word embeddings, transformers, and large language model architectures.',
            'Artificial Intelligence',
            4,
            'Linear Algebra & Statistics, Python Basics',
            'Python, Java',
            'NLP Researcher, AI Engineer, Conversational AI Specialist',
            'Prof. Priya Nair',
            38,
            45,
            'Challenging',
            'Slot E',
            7.5,
            'Unit 1: Text Preprocessing & N-Grams. Unit 2: Word2Vec & GloVe Embeddings. Unit 3: Seq2Seq & Attention Mechanism. Unit 4: Transformers & LLMs.'
        ),
        (
            'CS412',
            'Deep Learning',
            'Multilayer perceptrons, backpropagation, CNNs, RNNs, LSTMs, generative adversarial networks (GANs), and PyTorch model fine-tuning.',
            'Artificial Intelligence',
            4,
            'Linear Algebra & Statistics, Machine Learning',
            'Python',
            'Deep Learning Specialist, AI Engineer, Data Scientist',
            'Dr. Arvind Sharma',
            30,
            40,
            'Challenging',
            'Slot B',
            8.0,
            'Unit 1: Neural Network Architecture & Optimization. Unit 2: CNNs for Pattern Recognition. Unit 3: Recurrent & Attention Architectures. Unit 4: GANs & VAEs.'
        ),
        (
            'CS413',
            'Software Engineering',
            'Agile/Scrum methodologies, software architecture patterns, design principles (SOLID), automated testing (CI/CD), and software project management.',
            'Web Development',
            3,
            'Object-Oriented Programming',
            'Java, C++, Python',
            'Software Developer, Systems Architect, QA Automation Lead',
            'Prof. Sanjay Mehta',
            65,
            70,
            'Easy',
            'Slot C',
            5.5,
            'Unit 1: SDLC & Agile Frameworks. Unit 2: UML Modeling & Design Patterns. Unit 3: Unit Testing & CI/CD Pipelines. Unit 4: Quality Metrics & Maintenance.'
        ),
        (
            'CS414',
            'Data Analytics',
            'Business intelligence, SQL querying, KPI dashboard development, descriptive and diagnostic analysis, and predictive customer modeling.',
            'Data Science',
            3,
            'Database Management Systems',
            'SQL, Python',
            'Business Analyst, Data Analyst, BI Developer',
            'Dr. Rajesh Kulkarni',
            55,
            60,
            'Easy',
            'Slot D',
            6.0,
            'Unit 1: Advanced SQL & Data Warehousing. Unit 2: Business Metrics & KPIs. Unit 3: Interactive Dashboards & BI Tools. Unit 4: Diagnostic Analytics.'
        ),
        (
            'CS415',
            'Mobile Application Development',
            'Cross-platform and native mobile app development, UI/UX design patterns, asynchronous services, mobile offline caching, and store deployment.',
            'Web Development',
            3,
            'Object-Oriented Programming, Programming in C',
            'Java, JavaScript',
            'Mobile App Developer, Software Developer, Frontend Engineer',
            'Prof. Rohan Verma',
            48,
            55,
            'Moderate',
            'Slot F',
            6.0,
            'Unit 1: Mobile UI Principles & Layouts. Unit 2: State Management & Navigation. Unit 3: REST API Integration & Offline Storage. Unit 4: Device Hardware Access.'
        ),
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

    for c in courses_data:
        cursor.execute('''
        INSERT OR IGNORE INTO courses (
            code, name, description, domain, credits, prerequisites,
            required_skills, career_opportunities, faculty_name,
            available_seats, total_seats, workload, slot, min_cgpa, syllabus
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', c)

    # Insert explicit structured prerequisites
    prereq_mappings = [
        ('CS401', ['Data Structures & Algorithms', 'Python Basics']),
        ('CS402', ['Linear Algebra & Statistics', 'Python Basics']),
        ('CS403', ['Database Management Systems', 'Python Basics']),
        ('CS404', ['Operating Systems', 'Computer Networks']),
        ('CS405', ['Computer Networks', 'Operating Systems']),
        ('CS406', ['Database Management Systems', 'Data Structures & Algorithms']),
        ('CS407', ['Web Fundamentals', 'Programming in C']),
        ('CS408', ['Computer Networks', 'Programming in C']),
        ('CS409', ['Computer Networks', 'Data Structures & Algorithms']),
        ('CS410', ['Linear Algebra & Statistics', 'Python Basics']),
        ('CS411', ['Linear Algebra & Statistics', 'Python Basics']),
        ('CS412', ['Linear Algebra & Statistics', 'Data Structures & Algorithms']),
        ('CS413', ['Object-Oriented Programming']),
        ('CS414', ['Database Management Systems']),
        ('CS415', ['Object-Oriented Programming', 'Programming in C']),
        ('CS301', ['Programming in C']),
        ('CS302', ['Data Structures']),
        ('CS303', ['Data Structures']),
        ('CS304', ['Operating Systems']),
        ('CS305', ['Calculus & Basic Mathematics']),
        ('CS306', ['Introduction to Programming']),
        ('CS307', ['Data Structures']),
        ('CS308', ['Basic Mathematics'])
    ]

    for code, prereqs in prereq_mappings:
        cursor.execute("SELECT id FROM courses WHERE code = ?", (code,))
        course = cursor.fetchone()
        if course:
            course_id = course['id']
            for p in prereqs:
                cursor.execute('''
                INSERT OR IGNORE INTO prerequisites (course_id, prerequisite_name, is_mandatory, min_grade)
                SELECT ?, ?, 1, 'Pass'
                WHERE NOT EXISTS (
                    SELECT 1 FROM prerequisites WHERE course_id = ? AND prerequisite_name = ?
                )
                ''', (course_id, p, course_id, p))

def seed_sample_users(cursor):
    """Seeds demo admin and student accounts with realistic preferences."""
    # 1. Admin
    cursor.execute("SELECT id FROM users WHERE email = 'admin@university.edu'")
    if not cursor.fetchone():
        cursor.execute('''
        INSERT INTO users (username, email, password_hash, role)
        VALUES (?, ?, ?, ?)
        ''', ('admin', 'admin@university.edu', generate_password_hash('admin123'), 'admin'))

    # 2. Student 1: John Doe (Completed selections & preferences)
    cursor.execute("SELECT id FROM users WHERE email = 'john@university.edu'")
    if not cursor.fetchone():
        cursor.execute('''
        INSERT INTO users (username, email, password_hash, role)
        VALUES (?, ?, ?, ?)
        ''', ('john_doe', 'john@university.edu', generate_password_hash('password123'), 'student'))
        john_user_id = cursor.lastrowid

        cursor.execute('''
        INSERT INTO students (user_id, roll_number, full_name, department, semester, cgpa)
        VALUES (?, ?, ?, ?, ?, ?)
        ''', (john_user_id, 'CS2023001', 'John Doe', 'Computer Science & Engineering', 6, 8.65))
        john_student_id = cursor.lastrowid

        # Preferences for John: AI + Data Science enthusiast
        interests = json.dumps(['Artificial Intelligence', 'Data Science'])
        career_goals = json.dumps(['AI Engineer', 'Data Scientist'])
        skills = json.dumps(['Python', 'SQL', 'C++'])
        prereqs = json.dumps([
            'Data Structures & Algorithms',
            'Python Basics',
            'Linear Algebra & Statistics',
            'Database Management Systems',
            'Operating Systems'
        ])

        cursor.execute('''
        INSERT INTO preferences (
            student_id, interests, career_goals, programming_skills, cgpa, completed_prerequisites, workload_preference
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (john_student_id, interests, career_goals, skills, 8.65, prereqs, 'Challenging'))

        # Selections for John
        cursor.execute("SELECT id FROM courses WHERE code IN ('CS401', 'CS402', 'CS403')")
        c_rows = cursor.fetchall()
        for idx, crow in enumerate(c_rows, start=1):
            cursor.execute('''
            INSERT OR IGNORE INTO selections (student_id, course_id, preference_rank)
            VALUES (?, ?, ?)
            ''', (john_student_id, crow['id'], idx))

        cursor.execute('''
        INSERT OR IGNORE INTO selection_submissions (student_id, total_credits, status, admin_remarks)
        VALUES (?, 11, 'Submitted', 'Pending academic advisor sign-off')
        ''', (john_student_id,))

    # 3. Student 2: Sarah Connor (Web + Cloud focus)
    cursor.execute("SELECT id FROM users WHERE email = 'sarah@university.edu'")
    if not cursor.fetchone():
        cursor.execute('''
        INSERT INTO users (username, email, password_hash, role)
        VALUES (?, ?, ?, ?)
        ''', ('sarah_connor', 'sarah@university.edu', generate_password_hash('password123'), 'student'))
        sarah_user_id = cursor.lastrowid

        cursor.execute('''
        INSERT INTO students (user_id, roll_number, full_name, department, semester, cgpa)
        VALUES (?, ?, ?, ?, ?, ?)
        ''', (sarah_user_id, 'CS2023002', 'Sarah Connor', 'Information Technology', 6, 7.90))
        sarah_student_id = cursor.lastrowid

        interests_s = json.dumps(['Web Development', 'Cloud Computing', 'Cyber Security'])
        career_goals_s = json.dumps(['Software Developer', 'Cloud Engineer'])
        skills_s = json.dumps(['JavaScript', 'Java', 'Python', 'SQL'])
        prereqs_s = json.dumps([
            'Programming in C',
            'Web Fundamentals',
            'Computer Networks',
            'Operating Systems',
            'Database Management Systems'
        ])

        cursor.execute('''
        INSERT INTO preferences (
            student_id, interests, career_goals, programming_skills, cgpa, completed_prerequisites, workload_preference
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (sarah_student_id, interests_s, career_goals_s, skills_s, 7.90, prereqs_s, 'Moderate'))

        cursor.execute("SELECT id FROM courses WHERE code IN ('CS404', 'CS407', 'CS413')")
        s_rows = cursor.fetchall()
        for idx, crow in enumerate(s_rows, start=1):
            cursor.execute('''
            INSERT OR IGNORE INTO selections (student_id, course_id, preference_rank)
            VALUES (?, ?, ?)
            ''', (sarah_student_id, crow['id'], idx))

        cursor.execute('''
        INSERT OR IGNORE INTO selection_submissions (student_id, total_credits, status, admin_remarks)
        VALUES (?, 9, 'Approved', 'Elective selections verified and approved.')
        ''', (sarah_student_id,))

    # 4. Student 3: Alex Smith (Fresh student with basic profile, no preferences saved yet)
    cursor.execute("SELECT id FROM users WHERE email = 'alex@university.edu'")
    if not cursor.fetchone():
        cursor.execute('''
        INSERT INTO users (username, email, password_hash, role)
        VALUES (?, ?, ?, ?)
        ''', ('alex_smith', 'alex@university.edu', generate_password_hash('password123'), 'student'))
        alex_user_id = cursor.lastrowid

        cursor.execute('''
        INSERT INTO students (user_id, roll_number, full_name, department, semester, cgpa)
        VALUES (?, ?, ?, ?, ?, ?)
        ''', (alex_user_id, 'CS2023003', 'Alex Smith', 'Computer Science & Engineering', 6, 8.20))

if __name__ == '__main__':
    print("Initializing elective course selection database...")
    init_db()
    print("Database initialized successfully at:", DB_PATH)
