"""
Database Inspector Script: Dumps database schema and actual records from elective.db
"""
import sqlite3
import os
import json

DB_PATH = os.path.join(os.path.dirname(__file__), 'database', 'elective.db')

def inspect():
    if not os.path.exists(DB_PATH):
        print(f"Database not found at: {DB_PATH}")
        return

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    size_bytes = os.path.getsize(DB_PATH)
    print("=" * 70)
    print(f"DATABASE FILE LOCATION: {DB_PATH}")
    print(f"DATABASE FILE SIZE: {size_bytes} bytes ({round(size_bytes / 1024, 2)} KB)")
    print("=" * 70)

    cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")
    tables = [r[0] for r in cursor.fetchall()]

    for table in tables:
        cursor.execute(f"PRAGMA table_info({table})")
        columns = [f"{col['name']} ({col['type']})" for col in cursor.fetchall()]

        cursor.execute(f"SELECT COUNT(*) FROM {table}")
        count = cursor.fetchone()[0]

        print(f"\nTABLE: {table}  [Total Records: {count}]")
        print(f"Columns: {', '.join(columns)}")
        print("-" * 70)

        cursor.execute(f"SELECT * FROM {table} LIMIT 4")
        rows = cursor.fetchall()
        for idx, row in enumerate(rows, 1):
            d = dict(row)
            # Shorten password hash or large text for clean display
            if 'password_hash' in d:
                d['password_hash'] = d['password_hash'][:22] + '...'
            if 'syllabus' in d and d['syllabus']:
                d['syllabus'] = d['syllabus'][:50] + '...'
            if 'description' in d and d['description']:
                d['description'] = d['description'][:50] + '...'
            print(f"  Row {idx}: {d}")

    conn.close()

if __name__ == '__main__':
    inspect()
