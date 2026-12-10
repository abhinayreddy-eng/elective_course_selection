"""
Comprehensive Test Harness for Assistance in Elective Course Selection application.
Tests complete functional workflow for Students and Administrators.
"""

import sys
import os
import unittest
import json
import io

# Ensure project path is accessible
current_dir = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, current_dir)

from app import app
from database import init_db, get_db_connection

class ElectiveAppTestCase(unittest.TestCase):
    def setUp(self):
        app.config['TESTING'] = True
        app.config['WTF_CSRF_ENABLED'] = False
        self.client = app.test_client()
        init_db()

    def test_01_public_routes(self):
        """Test landing page, course catalogue, about and login pages."""
        print("\n[TEST] 1. Testing Public Routes...")
        res = self.client.get('/')
        self.assertEqual(res.status_code, 200)
        self.assertIn(b'Choose the Right Electives', res.data)

        res = self.client.get('/about')
        self.assertEqual(res.status_code, 200)
        self.assertIn(b'Recommendation Engine Mathematical Model', res.data)

        res = self.client.get('/courses')
        self.assertEqual(res.status_code, 200)
        self.assertIn(b'Artificial Intelligence', res.data)
        self.assertIn(b'CS401', res.data)

        res = self.client.get('/course/1')
        self.assertEqual(res.status_code, 200)
        self.assertIn(b'Syllabus', res.data)

        res = self.client.get('/login')
        self.assertEqual(res.status_code, 200)
        self.assertIn(b'Portal Sign In', res.data)

        res = self.client.get('/register')
        self.assertEqual(res.status_code, 200)
        self.assertIn(b'Student Registration', res.data)
        print("  --> Public routes verified successfully.")

    def test_02_student_registration_and_login(self):
        """Test registering a new student and logging in."""
        print("\n[TEST] 2. Testing Student Registration & Login...")
        reg_data = {
            'full_name': 'Test Student',
            'roll_number': 'CS2023999',
            'department': 'Computer Science & Engineering',
            'semester': '6',
            'cgpa': '8.50',
            'username': 'test_student',
            'email': 'test_student@university.edu',
            'password': 'testpassword',
            'confirm_password': 'testpassword'
        }
        res = self.client.post('/register', data=reg_data, follow_redirects=True)
        self.assertEqual(res.status_code, 200)

        # Login with registered account
        login_data = {
            'identifier': 'test_student@university.edu',
            'password': 'testpassword'
        }
        res = self.client.post('/login', data=login_data, follow_redirects=True)
        self.assertEqual(res.status_code, 200)
        self.assertIn(b'Welcome back, Test Student', res.data)
        print("  --> Student registration & login verified.")

    def test_03_student_preferences_and_recommendations(self):
        """Test setting student preferences and calculating explainable recommendations."""
        print("\n[TEST] 3. Testing Preferences & Recommendation Engine...")
        # Login as student John Doe
        self.client.post('/login', data={'identifier': 'john@university.edu', 'password': 'password123'}, follow_redirects=True)

        pref_data = {
            'interests': ['Artificial Intelligence', 'Data Science'],
            'career_goals': ['AI Engineer', 'Data Scientist'],
            'programming_skills': ['Python', 'SQL', 'C++'],
            'completed_prerequisites': ['Data Structures & Algorithms', 'Python Basics', 'Linear Algebra & Statistics'],
            'cgpa': '8.65',
            'workload_preference': 'Challenging'
        }
        res = self.client.post('/student/preferences', data=pref_data, follow_redirects=True)
        self.assertEqual(res.status_code, 200)
        self.assertIn(b'Hybrid Graph Attention', res.data)
        self.assertIn(b'Top Recommended Electives', res.data)
        self.assertIn(b'Additional Suitable Alternatives', res.data)

        # Recommendations view
        res = self.client.get('/student/recommendations')
        self.assertEqual(res.status_code, 200)
        self.assertIn(b'SECTION A', res.data)
        self.assertIn(b'SECTION B', res.data)
        print("  --> Preferences & recommendation engine verified.")

    def test_04_course_comparison(self):
        """Test course comparison module."""
        print("\n[TEST] 4. Testing Course Comparison Module...")
        self.client.post('/login', data={'identifier': 'john@university.edu', 'password': 'password123'}, follow_redirects=True)
        res = self.client.get('/student/compare?courses=1&courses=2')
        self.assertEqual(res.status_code, 200)
        self.assertIn(b'Comparative Analysis Matrix', res.data)
        self.assertIn(b'CS401', res.data)
        self.assertIn(b'CS402', res.data)
        print("  --> Course comparison verified.")

    def test_05_selection_and_submission_workflow(self):
        """Test adding course to selection, ranking, timetable validation, and submission."""
        print("\n[TEST] 5. Testing Selection & Final Submission...")
        # Login as Alex Smith (Fresh student)
        self.client.post('/login', data={'identifier': 'alex@university.edu', 'password': 'password123'}, follow_redirects=True)

        # Set preferences for Alex
        self.client.post('/student/preferences', data={
            'interests': ['Web Development', 'Cloud Computing'],
            'career_goals': ['Software Developer', 'Cloud Engineer'],
            'programming_skills': ['Python', 'JavaScript', 'Java'],
            'completed_prerequisites': ['Programming in C', 'Web Fundamentals', 'Operating Systems', 'Computer Networks'],
            'cgpa': '8.20',
            'workload_preference': 'Moderate'
        }, follow_redirects=True)

        # Add CS404 (Cloud Computing, 3 Cr, Slot D)
        res = self.client.get('/student/selection/add/4', follow_redirects=True)
        self.assertEqual(res.status_code, 200)

        # Add CS407 (Web Development, 3 Cr, Slot C)
        res = self.client.get('/student/selection/add/7', follow_redirects=True)
        self.assertEqual(res.status_code, 200)

        # Check selection page: total credits should be 6
        res = self.client.get('/student/selection')
        self.assertEqual(res.status_code, 200)
        self.assertIn(b'6 / 12 Credits', res.data)

        # Submit final selections (with confirmation since 2 courses < 3 recommended)
        res = self.client.post('/student/selection/submit', data={'confirm_fewer_electives': '1'}, follow_redirects=True)
        self.assertEqual(res.status_code, 200)
        self.assertIn(b'successfully submitted', res.data)
        print("  --> Selection & submission workflow verified.")

    def test_06_admin_dashboard_and_crud(self):
        """Test admin dashboard, course CRUD operations and status updates."""
        print("\n[TEST] 6. Testing Admin Dashboard & Course CRUD...")
        # Login as Admin
        res = self.client.post('/login', data={'identifier': 'admin@university.edu', 'password': 'admin123'}, follow_redirects=True)
        self.assertEqual(res.status_code, 200)
        self.assertIn(b'Administrative Dashboard', res.data)

        # Add a new course
        new_course = {
            'code': 'CS499',
            'name': 'Quantum Machine Learning',
            'domain': 'Artificial Intelligence',
            'description': 'Quantum computing primitives applied to machine learning algorithms and quantum variational circuits.',
            'credits': 4,
            'prerequisites': 'Linear Algebra & Statistics, Python Basics',
            'required_skills': 'Python, C++',
            'career_opportunities': 'Quantum AI Researcher, Algorithm Scientist',
            'faculty_name': 'Dr. Homi Bhabha',
            'total_seats': 40,
            'available_seats': 40,
            'workload': 'Challenging',
            'slot': 'Slot E',
            'min_cgpa': 8.0,
            'syllabus': 'Unit 1: Quantum States. Unit 2: Quantum Gates. Unit 3: QML Models.'
        }
        res = self.client.post('/admin/course/add', data=new_course, follow_redirects=True)
        self.assertEqual(res.status_code, 200)
        self.assertIn(b'Quantum Machine Learning', res.data)

        # Edit course
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM courses WHERE code = 'CS499'")
        c_id = cursor.fetchone()['id']
        conn.close()

        new_course['name'] = 'Advanced Quantum Machine Learning'
        res = self.client.post(f'/admin/course/edit/{c_id}', data=new_course, follow_redirects=True)
        self.assertEqual(res.status_code, 200)
        self.assertIn(b'updated successfully', res.data)

        # View student submissions
        res = self.client.get('/admin/selections')
        self.assertEqual(res.status_code, 200)
        self.assertIn(b'Submitted Choices', res.data)

        # Approve submission
        res = self.client.post('/admin/submission/status/1', data={'status': 'Approved', 'admin_remarks': 'Approved by Department Head'}, follow_redirects=True)
        self.assertEqual(res.status_code, 200)
        self.assertIn(b'updated to Approved', res.data)
        print("  --> Admin dashboard & Course CRUD verified.")

    def test_07_analytics_and_csv_exports(self):
        """Test Chart.js analytics API and Pandas-driven CSV export endpoints."""
        print("\n[TEST] 7. Testing Chart.js Analytics API & CSV Exports...")
        self.client.post('/login', data={'identifier': 'admin@university.edu', 'password': 'admin123'}, follow_redirects=True)

        # Analytics API
        res = self.client.get('/api/analytics')
        self.assertEqual(res.status_code, 200)
        json_data = json.loads(res.data.decode('utf-8'))
        self.assertIn('popular', json_data)
        self.assertIn('domains', json_data)
        self.assertIn('interests', json_data)
        self.assertIn('demand', json_data)
        self.assertIn('cgpa', json_data)
        self.assertIn('gat', json_data)
        self.assertTrue(len(json_data['popular']['labels']) > 0)

        # CSV Export 1: Selections
        res = self.client.get('/admin/export/selections')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.headers.get('Content-Type'), 'text/csv; charset=utf-8')
        self.assertIn(b'Roll Number,Student Name,Department', res.data)

        # CSV Export 2: Demand
        res = self.client.get('/admin/export/demand')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.headers.get('Content-Type'), 'text/csv; charset=utf-8')
        self.assertIn(b'Course Code,Course Name,Domain', res.data)
        print("  --> Analytics API and Pandas CSV exports verified.")

if __name__ == '__main__':
    unittest.main()
