"""
Script to capture high-resolution screenshots of all major application views using Chrome headless.
"""

import os
import sys
import time
import subprocess
import threading
import shutil

current_dir = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, current_dir)

from app import app, init_db
from flask import session, redirect, request

# Add dev authentication bypass route for headless screenshot tool
@app.route('/dev/auth-view')
def dev_auth_view():
    role = request.args.get('role', 'student')
    target_url = request.args.get('url', '/student/dashboard')
    if role == 'student':
        session['user_id'] = 2
        session['username'] = 'john_doe'
        session['role'] = 'student'
        session['student_id'] = 1
        session['student_name'] = 'John Doe'
        session['roll_number'] = 'CS2023001'
    elif role == 'admin':
        session['user_id'] = 1
        session['username'] = 'admin'
        session['role'] = 'admin'
    return redirect(target_url)

def run_server():
    app.run(host='127.0.0.1', port=5055, debug=False)

def capture_all():
    init_db()

    # Start Flask in background thread
    t = threading.Thread(target=run_server, daemon=True)
    t.start()
    print("Waiting for local server to spin up on port 5055...")
    time.sleep(2)

    # Browser executable
    chrome_path = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
    if not os.path.exists(chrome_path):
        chrome_path = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"

    print(f"Using browser binary: {chrome_path}")

    screenshot_dir = os.path.join(current_dir, 'screenshots')
    os.makedirs(screenshot_dir, exist_ok=True)

    pages = [
        ('01_homepage.png', 'http://127.0.0.1:5055/'),
        ('02_courses_catalogue.png', 'http://127.0.0.1:5055/courses'),
        ('03_login_page.png', 'http://127.0.0.1:5055/login'),
        ('04_registration_page.png', 'http://127.0.0.1:5055/register'),
        ('05_student_dashboard.png', 'http://127.0.0.1:5055/dev/auth-view?role=student&url=/student/dashboard'),
        ('06_student_preferences.png', 'http://127.0.0.1:5055/dev/auth-view?role=student&url=/student/preferences'),
        ('07_recommendations.png', 'http://127.0.0.1:5055/dev/auth-view?role=student&url=/student/recommendations'),
        ('08_course_comparison.png', 'http://127.0.0.1:5055/dev/auth-view?role=student&url=/student/compare%3Fcourses=1%26courses=2%26courses=3'),
        ('09_elective_selection.png', 'http://127.0.0.1:5055/dev/auth-view?role=student&url=/student/selection'),
        ('10_admin_dashboard.png', 'http://127.0.0.1:5055/dev/auth-view?role=admin&url=/admin/dashboard'),
        ('11_admin_courses.png', 'http://127.0.0.1:5055/dev/auth-view?role=admin&url=/admin/courses'),
        ('12_analytics_and_reports.png', 'http://127.0.0.1:5055/dev/auth-view?role=admin&url=/admin/reports')
    ]

    for filename, url in pages:
        out_path = os.path.join(screenshot_dir, filename)
        print(f"Capturing {filename} from {url}...")
        cmd = [
            chrome_path,
            '--headless',
            '--disable-gpu',
            '--hide-scrollbars',
            '--window-size=1280,1000',
            f'--screenshot={out_path}',
            url
        ]
        try:
            subprocess.run(cmd, check=True, timeout=15)
            print(f"  -> Captured: {out_path} ({os.path.getsize(out_path)} bytes)")
        except Exception as e:
            print(f"  -> Error capturing {filename}: {e}")

    # Copy screenshots to artifact directory if artifact path provided or exists
    artifact_dir = r"C:\Users\Admin\.gemini\antigravity\brain\af3e4389-b339-49da-b9a8-ebb4814d68c5"
    if os.path.exists(artifact_dir):
        artifact_screenshots = os.path.join(artifact_dir, 'screenshots')
        os.makedirs(artifact_screenshots, exist_ok=True)
        for f in os.listdir(screenshot_dir):
            if f.endswith('.png'):
                shutil.copy2(os.path.join(screenshot_dir, f), os.path.join(artifact_screenshots, f))
        print(f"Screenshots copied to artifact folder: {artifact_screenshots}")

if __name__ == '__main__':
    capture_all()
