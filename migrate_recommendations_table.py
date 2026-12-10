"""
Database migration script to add GAT and hybrid recommendation columns
to the recommendations table if not already present.
Preserves all existing records.
"""
import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'database', 'elective.db')

def migrate_db():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # Get existing columns in recommendations table
    cursor.execute("PRAGMA table_info(recommendations)")
    columns = [row[1] for row in cursor.fetchall()]

    new_columns = [
        ('gat_score', 'REAL DEFAULT NULL'),
        ('hybrid_score', 'REAL DEFAULT NULL'),
        ('section', "TEXT DEFAULT 'A'"),
        ('alternative_reason', 'TEXT DEFAULT NULL')
    ]

    for col_name, col_type in new_columns:
        if col_name not in columns:
            cursor.execute(f"ALTER TABLE recommendations ADD COLUMN {col_name} {col_type}")
            print(f"Added column {col_name} to recommendations table.")

    conn.commit()
    conn.close()
    print("Migration completed successfully.")

if __name__ == '__main__':
    migrate_db()
