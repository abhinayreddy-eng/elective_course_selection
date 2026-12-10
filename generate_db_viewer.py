"""
Script to generate a self-contained, interactive HTML Database Viewer for elective.db
"""
import sqlite3
import os
import json

DB_PATH = os.path.join(os.path.dirname(__file__), 'database', 'elective.db')
OUTPUT_HTML = os.path.join(os.path.dirname(__file__), 'database_viewer.html')

def generate_viewer():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")
    tables = [r[0] for r in cursor.fetchall()]

    data = {}
    for table in tables:
        cursor.execute(f"PRAGMA table_info({table})")
        columns = [col['name'] for col in cursor.fetchall()]

        cursor.execute(f"SELECT * FROM {table}")
        rows = [dict(row) for row in cursor.fetchall()]

        data[table] = {
            'columns': columns,
            'count': len(rows),
            'rows': rows
        }

    conn.close()

    data_json = json.dumps(data)

    html_content = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>SQLite Database GUI Viewer - elective.db</title>
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap" rel="stylesheet">
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.1/css/all.min.css">
    <style>
        :root {{
            --navy-900: #0f172a;
            --navy-800: #1e293b;
            --primary: #6366f1;
            --primary-gradient: linear-gradient(135deg, #6366f1 0%, #8b5cf6 100%);
            --bg-main: #f8fafc;
            --bg-card: #ffffff;
            --border: #e2e8f0;
            --text-dark: #0f172a;
            --text-muted: #64748b;
        }}
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        body {{
            font-family: 'Inter', sans-serif;
            background-color: var(--bg-main);
            color: var(--text-dark);
            display: flex;
            height: 100vh;
            overflow: hidden;
        }}
        /* Left Sidebar with Tables */
        .sidebar {{
            width: 280px;
            background-color: var(--navy-900);
            color: white;
            display: flex;
            flex-direction: column;
            border-right: 1px solid rgba(255,255,255,0.08);
            flex-shrink: 0;
        }}
        .sidebar-header {{
            padding: 24px 20px;
            border-bottom: 1px solid rgba(255,255,255,0.08);
            display: flex;
            align-items: center;
            gap: 12px;
        }}
        .db-icon {{
            width: 42px; height: 42px;
            border-radius: 10px;
            background: var(--primary-gradient);
            display: flex; align-items: center; justify-content: center;
            font-size: 1.2rem;
        }}
        .table-list {{
            list-style: none;
            padding: 16px 12px;
            overflow-y: auto;
            flex-grow: 1;
        }}
        .table-item {{
            margin-bottom: 4px;
        }}
        .table-btn {{
            width: 100%;
            padding: 10px 14px;
            background: none;
            border: none;
            border-radius: 8px;
            color: #cbd5e1;
            font-size: 0.88rem;
            font-weight: 500;
            text-align: left;
            cursor: pointer;
            display: flex;
            align-items: center;
            justify-content: space-between;
            transition: all 0.2s;
        }}
        .table-btn:hover {{
            background-color: var(--navy-800);
            color: white;
        }}
        .table-btn.active {{
            background: var(--primary-gradient);
            color: white;
            font-weight: 600;
        }}
        .row-pill {{
            background: rgba(255,255,255,0.15);
            padding: 2px 8px;
            border-radius: 9999px;
            font-size: 0.72rem;
        }}
        /* Main Area */
        .main-content {{
            flex-grow: 1;
            display: flex;
            flex-direction: column;
            overflow: hidden;
            background-color: var(--bg-main);
        }}
        .top-bar {{
            height: 70px;
            background: white;
            border-bottom: 1px solid var(--border);
            padding: 0 32px;
            display: flex;
            align-items: center;
            justify-content: space-between;
            flex-shrink: 0;
        }}
        .search-box {{
            display: flex;
            align-items: center;
            gap: 10px;
            background: #f1f5f9;
            border: 1px solid var(--border);
            border-radius: 8px;
            padding: 8px 14px;
            width: 320px;
        }}
        .search-box input {{
            border: none;
            background: none;
            outline: none;
            font-size: 0.88rem;
            width: 100%;
        }}
        .table-container {{
            flex-grow: 1;
            padding: 28px 32px;
            overflow: auto;
        }}
        .grid-card {{
            background: white;
            border-radius: 12px;
            border: 1px solid var(--border);
            box-shadow: 0 4px 6px -1px rgba(0,0,0,0.05);
            overflow: hidden;
        }}
        table {{
            width: 100%;
            border-collapse: collapse;
            text-align: left;
            font-size: 0.85rem;
        }}
        th {{
            background-color: #f8fafc;
            color: #475569;
            font-weight: 600;
            padding: 12px 16px;
            border-bottom: 1px solid var(--border);
            white-space: nowrap;
            position: sticky;
            top: 0;
            z-index: 10;
        }}
        td {{
            padding: 12px 16px;
            border-bottom: 1px solid var(--border);
            color: var(--text-dark);
            max-width: 300px;
            overflow: hidden;
            text-overflow: ellipsis;
            white-space: nowrap;
        }}
        tr:hover td {{
            background-color: #f8fafc;
        }}
        .badge {{
            padding: 3px 8px;
            border-radius: 9999px;
            font-size: 0.72rem;
            font-weight: 600;
            display: inline-block;
        }}
        .badge-domain {{ background: #e0e7ff; color: #3730a3; }}
        .badge-success {{ background: #d1fae5; color: #065f46; }}
        .badge-amber {{ background: #fef3c7; color: #92400e; }}
    </style>
</head>
<body>

<aside class="sidebar">
    <div class="sidebar-header">
        <div class="db-icon">
            <i class="fas fa-database"></i>
        </div>
        <div>
            <h3 style="font-size: 1rem; font-weight: 700;">SQLite Database</h3>
            <span style="font-size: 0.75rem; color: #94a3b8;">elective.db (9 Tables)</span>
        </div>
    </div>

    <ul class="table-list" id="tableList"></ul>

    <div style="padding: 16px 20px; border-top: 1px solid rgba(255,255,255,0.08); font-size: 0.75rem; color: #94a3b8;">
        <i class="fas fa-check-circle" style="color: #10b981;"></i> Live Data Mode (Local)
    </div>
</aside>

<main class="main-content">
    <header class="top-bar">
        <div>
            <h2 id="currentTableName" style="font-size: 1.25rem; font-weight: 800; color: var(--navy-900);">courses</h2>
            <span id="currentTableStats" style="font-size: 0.8rem; color: var(--text-muted);">16 Records &bull; 17 Columns</span>
        </div>

        <div class="search-box">
            <i class="fas fa-search" style="color: #94a3b8;"></i>
            <input type="text" id="searchInput" placeholder="Search table rows..." oninput="filterTable()">
        </div>
    </header>

    <div class="table-container">
        <div class="grid-card">
            <table id="dataTable">
                <thead id="tableHead"></thead>
                <tbody id="tableBody"></tbody>
            </table>
        </div>
    </div>
</main>

<script>
    const dbData = {data_json};
    let currentTable = 'courses';

    function init() {{
        const list = document.getElementById('tableList');
        list.innerHTML = '';
        Object.keys(dbData).forEach(t => {{
            const li = document.createElement('li');
            li.className = 'table-item';
            li.innerHTML = `
                <button class="table-btn ${{t === currentTable ? 'active' : ''}}" onclick="selectTable('${{t}}')">
                    <span><i class="fas fa-table" style="margin-right: 8px; opacity: 0.7;"></i>${{t}}</span>
                    <span class="row-pill">${{dbData[t].count}}</span>
                </button>
            `;
            list.appendChild(li);
        }});
        renderTable();
    }}

    function selectTable(tableName) {{
        currentTable = tableName;
        document.querySelectorAll('.table-btn').forEach(btn => btn.classList.remove('active'));
        event.currentTarget.classList.add('active');
        document.getElementById('searchInput').value = '';
        renderTable();
    }}

    function renderTable() {{
        const tbl = dbData[currentTable];
        document.getElementById('currentTableName').textContent = currentTable;
        document.getElementById('currentTableStats').textContent = `${{tbl.count}} Total Records • ${{tbl.columns.length}} Columns`;

        // Render Head
        const thead = document.getElementById('tableHead');
        thead.innerHTML = '<tr>' + tbl.columns.map(c => `<th>${{c}}</th>`).join('') + '</tr>';

        // Render Rows
        renderRows(tbl.rows);
    }}

    function renderRows(rows) {{
        const tbody = document.getElementById('tableBody');
        const cols = dbData[currentTable].columns;
        if (!rows.length) {{
            tbody.innerHTML = `<tr><td colspan="${{cols.length}}" style="text-align: center; padding: 40px; color: #94a3b8;">No records found.</td></tr>`;
            return;
        }}
        tbody.innerHTML = rows.map(r => {{
            return '<tr>' + cols.map(c => {{
                let val = r[c];
                if (val === null || val === undefined) return '<td style="color: #cbd5e1;">NULL</td>';
                if (typeof val === 'string' && val.startsWith('scrypt:')) val = val.substring(0, 15) + '...';
                if (c === 'code' || c === 'domain') return `<td><span class="badge badge-domain">${{val}}</span></td>`;
                if (c === 'status' && val === 'Approved') return `<td><span class="badge badge-success">${{val}}</span></td>`;
                if (c === 'status' && val === 'Submitted') return `<td><span class="badge badge-amber">${{val}}</span></td>`;
                return `<td title="${{String(val)}}">${{val}}</td>`;
            }}).join('') + '</tr>';
        }}).join('');
    }}

    function filterTable() {{
        const term = document.getElementById('searchInput').value.toLowerCase();
        const allRows = dbData[currentTable].rows;
        if (!term) {{
            renderRows(allRows);
            return;
        }}
        const filtered = allRows.filter(r => {{
            return Object.values(r).some(v => String(v).toLowerCase().includes(term));
        }});
        renderRows(filtered);
    }}

    window.onload = init;
</script>

</body>
</html>
"""

    with open(OUTPUT_HTML, 'w', encoding='utf-8') as f:
        f.write(html_content)

    print(f"Self-contained GUI database viewer generated at: {OUTPUT_HTML}")

if __name__ == '__main__':
    generate_viewer()
