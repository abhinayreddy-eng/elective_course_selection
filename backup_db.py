import shutil
import os
import sqlite3

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
db_path = os.path.join(BASE_DIR, 'database', 'elective.db')
backup_path = os.path.join(BASE_DIR, 'database', 'elective_backup.db')

shutil.copy2(db_path, backup_path)
print(f"Backed up {db_path} -> {backup_path}")

conn = sqlite3.connect(backup_path)
cursor = conn.cursor()
tables = [row[0] for row in cursor.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
print(f"Tables verified in backup: {tables}")
for t in ['users', 'students', 'courses', 'preferences', 'selections']:
    cnt = cursor.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
    print(f"  {t}: {cnt} rows")
conn.close()
