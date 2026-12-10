import os
import shutil
import zipfile

PROJECT_DIR = r"C:\Users\Admin\.gemini\antigravity\scratch\elective-course-selection"
REPORT_SRC = r"C:\Users\Admin\.gemini\antigravity\brain\af3e4389-b339-49da-b9a8-ebb4814d68c5\project_report.md"
REPORT_DEST = os.path.join(PROJECT_DIR, "project_report.md")

ZIP_DEST_SCRATCH = r"C:\Users\Admin\.gemini\antigravity\scratch\elective-course-selection.zip"
ZIP_DEST_DOWNLOADS = r"C:\Users\Admin\Downloads\elective-course-selection.zip"

# 1. Copy latest project_report.md into project folder
if os.path.exists(REPORT_SRC):
    shutil.copy2(REPORT_SRC, REPORT_DEST)
    print(f"Copied latest project_report.md -> {REPORT_DEST}")

# 2. Files and directories to exclude
EXCLUDE_DIRS = {'.venv', '__pycache__', '.pytest_cache', '.git', '.idea', '.vscode'}
EXCLUDE_EXTS = {'.pyc', '.pyo'}

# 3. Create zip file
print(f"Creating zip file at {ZIP_DEST_SCRATCH}...")
file_count = 0
total_uncompressed_bytes = 0

with zipfile.ZipFile(ZIP_DEST_SCRATCH, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
    for root, dirs, files in os.walk(PROJECT_DIR):
        # Filter directories in-place
        dirs[:] = [d for d in dirs if d not in EXCLUDE_DIRS]
        
        for file in files:
            ext = os.path.splitext(file)[1].lower()
            if ext in EXCLUDE_EXTS:
                continue
            
            full_path = os.path.join(root, file)
            # Relative path inside the zip file (packaged under folder elective-course-selection/)
            rel_path = os.path.relpath(full_path, os.path.dirname(PROJECT_DIR))
            
            zf.write(full_path, rel_path)
            file_count += 1
            total_uncompressed_bytes += os.path.getsize(full_path)

# Verify zip integrity
with zipfile.ZipFile(ZIP_DEST_SCRATCH, 'r') as zf:
    bad_file = zf.testzip()
    if bad_file:
        raise RuntimeError(f"Zip test failed for file: {bad_file}")

zip_size_bytes = os.path.getsize(ZIP_DEST_SCRATCH)
zip_size_mb = zip_size_bytes / (1024 * 1024)
uncompressed_mb = total_uncompressed_bytes / (1024 * 1024)

print(f"Zip created successfully!")
print(f"  Files packaged: {file_count}")
print(f"  Uncompressed size: {uncompressed_mb:.2f} MB")
print(f"  Compressed size: {zip_size_mb:.2f} MB")

# 4. Copy to Downloads folder as well for convenient user access
if os.path.exists(r"C:\Users\Admin\Downloads"):
    shutil.copy2(ZIP_DEST_SCRATCH, ZIP_DEST_DOWNLOADS)
    print(f"Copied zip to Downloads -> {ZIP_DEST_DOWNLOADS}")

print("Done!")
