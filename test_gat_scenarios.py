"""
Verification Script for 10 Specific Scenarios in Assistance in Elective Course Selection:
1. Student with CGPA 6.0
2. Student with CGPA 7.0
3. Student with CGPA 8.5
4. Student receiving exactly 1 recommendation
5. Student receiving exactly 2 recommendations
6. Student receiving 3 or more recommendations
7. Student with no exact domain match in preferences
8. Student missing a prerequisite for a high-scoring course
9. Student attempting to exceed the maximum credit limit (12 credits)
10. Student selecting courses with a timetable clash
"""

import os
import sys
import json
import sqlite3
import unittest

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)

from app import app
from database import get_db_connection
from recommendation import (
    calculate_course_recommendation,
    generate_recommendations_for_student,
    get_structured_recommendations,
    FOUNDATIONAL_COURSE_CODES
)

class VerificationScenariosTest(unittest.TestCase):
    def setUp(self):
        self.app = app.test_client()
        self.app.testing = True

    def test_scenario_01_cgpa_6_0(self):
        """Scenario 1: Student with CGPA 6.0"""
        print("\n--- Running Scenario 1: Student with CGPA 6.0 ---")
        conn = get_db_connection()
        cursor = conn.cursor()

        # Query course with min_cgpa 7.5 (e.g. CS402 Machine Learning)
        cursor.execute("SELECT * FROM courses WHERE code = 'CS402'")
        cs402 = dict(cursor.fetchone())

        # Query course with min_cgpa 5.0 (e.g. CS301 Data Structures)
        cursor.execute("SELECT * FROM courses WHERE code = 'CS301'")
        cs301 = dict(cursor.fetchone())
        conn.close()

        student_info = {'id': 9991, 'cgpa': 6.00}
        student_pref = {
            'interests': json.dumps(['Artificial Intelligence', 'Core Computing']),
            'career_goals': json.dumps(['AI Engineer']),
            'programming_skills': json.dumps(['Python', 'C']),
            'completed_prerequisites': json.dumps(['Programming in C']),
            'cgpa': 6.00,
            'workload_preference': 'Moderate'
        }

        # Test CS402: Must be ineligible due to CGPA < 7.5
        rec_cs402 = calculate_course_recommendation(cs402, student_pref, student_info)
        self.assertFalse(rec_cs402['is_eligible'])
        self.assertIn("minimum eligibility threshold", rec_cs402['ineligibility_reason'])

        # Test CS301: Eligible (min_cgpa 5.0 <= 6.0)
        rec_cs301 = calculate_course_recommendation(cs301, student_pref, student_info)
        self.assertTrue(rec_cs301['is_eligible'])
        print("  [PASSED] CGPA 6.0 correctly filtered high-cutoff course CS402 and allowed foundational CS301.")

    def test_scenario_02_cgpa_7_0(self):
        """Scenario 2: Student with CGPA 7.0 (Boundary Condition)"""
        print("\n--- Running Scenario 2: Student with CGPA 7.0 ---")
        conn = get_db_connection()
        cursor = conn.cursor()

        # CS401 min_cgpa is exactly 7.0
        cursor.execute("SELECT * FROM courses WHERE code = 'CS401'")
        cs401 = dict(cursor.fetchone())

        # CS412 Deep Learning min_cgpa is 8.0
        cursor.execute("SELECT * FROM courses WHERE code = 'CS412'")
        cs412 = dict(cursor.fetchone())
        conn.close()

        student_info = {'id': 9992, 'cgpa': 7.00}
        student_pref = {
            'interests': json.dumps(['Artificial Intelligence']),
            'career_goals': json.dumps(['AI Engineer']),
            'programming_skills': json.dumps(['Python', 'C++']),
            'completed_prerequisites': json.dumps(['Data Structures & Algorithms', 'Python Basics', 'Linear Algebra & Statistics', 'Machine Learning']),
            'cgpa': 7.00,
            'workload_preference': 'Challenging'
        }

        rec_cs401 = calculate_course_recommendation(cs401, student_pref, student_info)
        self.assertTrue(rec_cs401['is_eligible'], "Course with cutoff 7.0 must be eligible for CGPA 7.0")

        rec_cs412 = calculate_course_recommendation(cs412, student_pref, student_info)
        self.assertFalse(rec_cs412['is_eligible'], "Course with cutoff 8.0 must be ineligible for CGPA 7.0")
        print("  [PASSED] CGPA 7.0 boundary strictly permits cutoff 7.0 and blocks cutoff 8.0.")

    def test_scenario_03_cgpa_8_5(self):
        """Scenario 3: Student with CGPA 8.5"""
        print("\n--- Running Scenario 3: Student with CGPA 8.5 ---")
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM courses WHERE code = 'CS412'")  # Cutoff 8.0
        cs412 = dict(cursor.fetchone())
        conn.close()

        student_info = {'id': 9993, 'cgpa': 8.50}
        student_pref = {
            'interests': json.dumps(['Artificial Intelligence']),
            'career_goals': json.dumps(['AI Engineer']),
            'programming_skills': json.dumps(['Python']),
            'completed_prerequisites': json.dumps(['Data Structures & Algorithms', 'Linear Algebra & Statistics', 'Machine Learning']),
            'cgpa': 8.50,
            'workload_preference': 'Challenging'
        }

        rec_cs412 = calculate_course_recommendation(cs412, student_pref, student_info)
        self.assertTrue(rec_cs412['is_eligible'], "CGPA 8.5 meets the 8.0 threshold for CS412")
        print(f"  [PASSED] CGPA 8.5 cleared highest academic cutoff (CS412) with score {rec_cs412['score']}%.")

    def test_scenario_04_exactly_1_recommendation(self):
        """Scenario 4: Student receiving exactly 1 recommendation in Section A"""
        print("\n--- Running Scenario 4: Student receiving exactly 1 recommendation in Section A ---")
        uid, sid = self._create_temp_student()
        try:
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute("UPDATE students SET cgpa = 6.80 WHERE id = ?", (sid,))
            cursor.execute('''
            INSERT INTO preferences (student_id, interests, career_goals, programming_skills, cgpa, completed_prerequisites, workload_preference)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ''', (
                sid,
                json.dumps(['Cloud Computing']),
                json.dumps(['Cloud Engineer']),
                json.dumps(['Python']),
                6.80,
                json.dumps(['Operating Systems', 'Computer Networks']),
                'Moderate'
            ))
            conn.commit()
            conn.close()

            structured = generate_recommendations_for_student(sid)
            print(f"  Section A count: {len(structured['section_a'])} ({[c['course_code'] for c in structured['section_a']]}), Section B count: {len(structured['section_b'])}")
            self.assertEqual(len(structured['section_a']), 1, "Expected exactly 1 Section A recommendation (CS404)")
            self.assertTrue(structured['cgpa_fallback_applied'], "Fallback must trigger when Section A < 3")
            self.assertIn("Foundational Theory Pathway", structured['fallback_type'])
            self.assertGreaterEqual(len(structured['section_b']), 1, "Section B must supply alternatives")
            print("  [PASSED] Exactly 1 Section A recommendation triggered Section B foundational theory fallback.")
        finally:
            self._delete_temp_student(uid)

    def test_scenario_05_exactly_2_recommendations(self):
        """Scenario 5: Student receiving exactly 2 recommendations in Section A"""
        print("\n--- Running Scenario 5: Student receiving exactly 2 recommendations in Section A ---")
        uid, sid = self._create_temp_student()
        try:
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute("UPDATE students SET cgpa = 7.20 WHERE id = ?", (sid,))
            cursor.execute('''
            INSERT INTO preferences (student_id, interests, career_goals, programming_skills, cgpa, completed_prerequisites, workload_preference)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ''', (
                sid,
                json.dumps(['Cloud Computing', 'Cyber Security']),
                json.dumps(['Cloud Engineer', 'Cyber Security Analyst']),
                json.dumps(['Python', 'C']),
                7.20,
                json.dumps(['Operating Systems', 'Computer Networks']),
                'Moderate'
            ))
            conn.commit()
            conn.close()

            structured = generate_recommendations_for_student(sid)
            print(f"  Section A count: {len(structured['section_a'])} ({[c['course_code'] for c in structured['section_a']]}), Section B count: {len(structured['section_b'])}")
            self.assertEqual(len(structured['section_a']), 2, "Expected exactly 2 Section A recommendations (CS404, CS405)")
            self.assertTrue(structured['cgpa_fallback_applied'], "Fallback must trigger when Section A < 3")
            self.assertIn("Cross-Domain Specialization Pathway", structured['fallback_type'])
            self.assertGreaterEqual(len(structured['section_b']), 1, "Section B must supply alternatives")
            print("  [PASSED] Exactly 2 Section A recommendations triggered Section B cross-domain fallback.")
        finally:
            self._delete_temp_student(uid)

    def test_scenario_06_three_or_more_recommendations(self):
        """Scenario 6: Student receiving 3 or more recommendations in Section A"""
        print("\n--- Running Scenario 6: Student receiving 3 or more recommendations in Section A ---")
        # Student 1 (John Doe) has AI + Data Science with comprehensive prerequisites
        structured = get_structured_recommendations(1)
        self.assertGreaterEqual(len(structured['section_a']), 3, "Student 1 must have >= 3 Section A electives")
        print(f"  Section A count for Student 1: {len(structured['section_a'])} (Self-sufficient)")
        print("  [PASSED] Student 1 successfully received >= 3 recommendations in Section A.")

    def test_scenario_07_no_exact_domain_match(self):
        """Scenario 7: Student with no exact domain match in preferences"""
        print("\n--- Running Scenario 7: Student with no exact domain match in preferences ---")
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM courses WHERE domain = 'Artificial Intelligence' LIMIT 1")
        course = dict(cursor.fetchone())
        conn.close()

        student_info = {'id': 9997, 'cgpa': 7.50}
        student_pref = {
            'interests': json.dumps(['Robotics & Quantum Mechanics']),  # No exact match in catalog
            'career_goals': json.dumps(['Hardware Specialist']),
            'programming_skills': json.dumps(['C++']),
            'completed_prerequisites': json.dumps(['Data Structures & Algorithms', 'Python Basics']),
            'cgpa': 7.50,
            'workload_preference': 'Moderate'
        }

        rec = calculate_course_recommendation(course, student_pref, student_info)
        # Interest score must receive baseline partial credit without crashing
        self.assertLessEqual(rec['interest_score'], 10.0, "No exact match should yield low interest score")
        self.assertTrue(rec['score'] > 0, "Total score should be calculated gracefully")
        print(f"  [PASSED] Unmatched domain handled gracefully with baseline score {rec['score']}%.")

    def test_scenario_08_missing_prerequisite(self):
        """Scenario 8: Student missing a prerequisite for a high-scoring course"""
        print("\n--- Running Scenario 8: Student missing a prerequisite for a high-scoring course ---")
        conn = get_db_connection()
        cursor = conn.cursor()
        # CS401 requires 'Data Structures & Algorithms' and 'Python Basics'
        cursor.execute("SELECT * FROM courses WHERE code = 'CS401'")
        cs401 = dict(cursor.fetchone())
        conn.close()

        student_info = {'id': 9998, 'cgpa': 9.20}  # Excellent CGPA
        student_pref = {
            'interests': json.dumps(['Artificial Intelligence']),  # 100% interest match
            'career_goals': json.dumps(['AI Engineer']),         # 100% career match
            'programming_skills': json.dumps(['Python', 'C++']),  # 100% skill match
            'completed_prerequisites': json.dumps([]),            # Missing ALL prerequisites!
            'cgpa': 9.20,
            'workload_preference': 'Challenging'
        }

        rec = calculate_course_recommendation(cs401, student_pref, student_info)
        self.assertFalse(rec['is_eligible'], "High match score must NOT override missing prerequisites")
        self.assertIn("Missing mandatory prerequisite", rec['ineligibility_reason'])
        print(f"  [PASSED] Despite 9.2 CGPA and AI interest, CS401 is strictly blocked: {rec['ineligibility_reason']}.")

    def _create_temp_student(self):
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("DELETE FROM users WHERE username = 'temp_test_scen'")
        cursor.execute("INSERT INTO users (username, email, password_hash, role) VALUES ('temp_test_scen', 'temptest@demo.edu', 'hash', 'student')")
        uid = cursor.lastrowid
        cursor.execute("INSERT INTO students (user_id, roll_number, full_name, department, semester, cgpa) VALUES (?, 'TEST_SCEN', 'Temp Scenario Student', 'CSE', 6, 8.5)", (uid,))
        sid = cursor.lastrowid
        conn.commit()
        conn.close()
        return uid, sid

    def _delete_temp_student(self, uid):
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("DELETE FROM users WHERE id = ?", (uid,))
        conn.commit()
        conn.close()

    def test_scenario_09_exceed_credit_limit(self):
        """Scenario 9: Student attempting to exceed maximum credit limit (12 credits)"""
        print("\n--- Running Scenario 9: Student attempting to exceed credit limit (12 credits) ---")
        uid, sid = self._create_temp_student()
        try:
            with self.app as c:
                with c.session_transaction() as sess:
                    sess['user_id'] = uid
                    sess['student_id'] = sid
                    sess['role'] = 'student'

                conn = get_db_connection()
                cursor = conn.cursor()
                # Insert 4 courses of 4 credits = 16 credits (exceeding max 12 credits)
                cursor.execute("INSERT INTO selections (student_id, course_id, preference_rank) VALUES (?, 1, 1)", (sid,))
                cursor.execute("INSERT INTO selections (student_id, course_id, preference_rank) VALUES (?, 2, 2)", (sid,))
                cursor.execute("INSERT INTO selections (student_id, course_id, preference_rank) VALUES (?, 6, 3)", (sid,))
                cursor.execute("INSERT INTO selections (student_id, course_id, preference_rank) VALUES (?, 10, 4)", (sid,))
                conn.commit()
                conn.close()

                response = c.post('/student/selection/submit', follow_redirects=True)
                self.assertIn(b'exceed the maximum allowable 12 credits', response.data)
                print("  [PASSED] Submitting 16 credits was blocked by credit threshold validation.")
        finally:
            self._delete_temp_student(uid)

    def test_scenario_10_timetable_clash(self):
        """Scenario 10: Student selecting courses with a timetable clash"""
        print("\n--- Running Scenario 10: Student selecting courses with timetable clash ---")
        uid, sid = self._create_temp_student()
        try:
            with self.app as c:
                with c.session_transaction() as sess:
                    sess['user_id'] = uid
                    sess['student_id'] = sid
                    sess['role'] = 'student'

                conn = get_db_connection()
                cursor = conn.cursor()
                # CS401 (Slot A, 4 Cr) and CS405 (Slot A, 3 Cr) -> 7 credits but clash in Slot A!
                cursor.execute("INSERT INTO selections (student_id, course_id, preference_rank) VALUES (?, 1, 1)", (sid,))
                cursor.execute("INSERT INTO selections (student_id, course_id, preference_rank) VALUES (?, 5, 2)", (sid,))
                conn.commit()
                conn.close()

                response = c.post('/student/selection/submit', follow_redirects=True)
                self.assertIn(b'Timetable slot conflict detected', response.data)
                print("  [PASSED] Submitting courses in Slot A + Slot A was blocked by timetable conflict check.")
        finally:
            self._delete_temp_student(uid)

if __name__ == '__main__':
    unittest.main()
