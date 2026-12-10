# Assistance in Elective Course Selection (Hybrid GAT + Rule-Based Edition)

> **B.Tech Computer Science & Engineering Project**  
> A full-stack university elective advisory portal combining an **explainable 5-factor Rule-Based scoring engine** with an **in-memory PyTorch Multi-Head Graph Attention Network (GAT)** over relational SQLite data.

---

## 1. Table of Contents
1. [Project Overview](#2-project-overview)
2. [Technology Stack](#3-technology-stack)
3. [Core Modules & Hybrid Enhancement Features](#4-core-modules--hybrid-enhancement-features)
4. [Hybrid GAT + Rule-Based Recommendation Architecture](#5-hybrid-gat--rule-based-recommendation-architecture)
5. [Database Architecture, Backup & Seeding](#6-database-architecture-backup--seeding)
6. [Project Directory Structure](#7-project-directory-structure)
7. [Installation & Execution Guide](#8-installation--execution-guide)
8. [Demonstration Accounts & Credentials](#9-demonstration-accounts--credentials)
9. [Automated Testing & Verification](#10-automated-testing--verification)
10. [Honest Evaluation & Limitations](#11-honest-evaluation--limitations)
11. [Application Screenshots](#12-application-screenshots)

---

## 2. Project Overview
Undergraduate university students often face difficult trade-offs when choosing technical electives: missing prerequisite knowledge, CGPA eligibility cutoffs, overlapping lecture slots, and mismatch with target career paths.

**"Assistance in Elective Course Selection"** addresses this with a **Hybrid Recommendation Architecture**:
- Preserves the **transparent 5-factor Rule-Based scoring system** (35% Interest, 25% Career, 20% Academic Readiness, 10% Programming Skills, 10% Workload Fit) and hard academic gatekeeping (CGPA threshold & prerequisite completion cannot be bypassed).
- Adds a **Graph Attention Network (GAT)** component built dynamically in memory from existing SQLite tables (without replacing SQLite with a graph database) to learn collaborative multi-hop signals across Students, Electives, Domains, Skills, and Career Goals.
- Separates student recommendations into **Section A (Top Recommended Electives)** and **Section B (Additional Suitable Alternatives)** with **CGPA-based pathway routing** ($\le 7.0$ Foundational Theory vs. $> 7.0$ Cross-Domain Specialization) and minimum-3-elective academic guidance.

---

## 3. Technology Stack

| Layer | Technologies Used | Description |
|---|---|---|
| **Frontend** | HTML5, CSS3, JavaScript (ES6+) | Dark Navy sidebar SaaS theme, violet gradient actions, dual Section A / Section B cards, responsive grids. |
| **Backend** | Python Flask 3.1, Jinja2, Werkzeug | RESTful routing, role decorators (`@student_required`, `@admin_required`), scrypt/pbkdf2 session auth. |
| **Database** | SQLite3 | Normalized 9-table relational schema with foreign-key cascades (`elective.db`) + automatic backup (`elective_backup.db`). |
| **Graph AI Engine** | PyTorch 2.x (`gat_model.py`), NumPy | 2-layer Multi-Head GAT (`4` heads -> `2` heads) built in-memory from SQLite relations, plus inductive inference for new students. |
| **Rule Engine** | Pure Python (`recommendation.py`) | Explainable 5-criteria scoring model, strict prerequisite/CGPA gates, hybrid blending, Section A/B partitioning. |
| **Data & Analytics** | Pandas, Chart.js 4.4 | 6-chart Admin Analytics (`popular`, `domains`, `interests`, `demand`, `cgpa`, `gat`) and Pandas CSV exports. |
| **Icons & UI** | Font Awesome 6.5, Google Fonts (Inter) | Academic SaaS typography and status badges. |

---

## 4. Core Modules & Hybrid Enhancement Features

### 4.1. Public & Authentication Modules
- **Landing, Catalogue & System Guide:** Educational overview, live catalogue with search/domain/workload/credit sorting across 23+ courses (15 domain electives + 8 foundational CS theory electives `CS301`–`CS308`), and mathematical model explanation.
- **Role-Based Auth:** Secure student registration, login, 1-click demo credential autofill, and separate admin access.

### 4.2. Student Portal (Enhanced)
- **Dual Recommendation Sections (`Section A` & `Section B`):**
  - **Section A — Top Recommended Electives:** Primary preference/domain matches ranked by `hybrid_score`, showing both the preserved **Rule-Based Score**, **GAT Relevance Score**, and 5-factor breakdown.
  - **Section B — Additional Suitable Alternatives:** Triggered automatically with an Academic Pathway Advisory when `< 3` primary Section A courses match, and always browsable for full selection. Uses **CGPA-based fallback routing**:
    - **CGPA $\le 7.0$:** Prioritizes foundational CS theory electives (`CS301` Data Structures, `CS302` DBMS, `CS303` OS, `CS304` Computer Networks, `CS305` Linear Algebra, `CS306` Python Programming, `CS307` DAA, `CS308` Discrete Mathematics).
    - **CGPA $> 7.0$:** Prioritizes complementary cross-domain technical electives alongside theory options.
- **Elective Selection & Safeguards:**
  - Enforces **6–12 credit limits** and **timetable slot conflict detection** (no duplicate slots).
  - Verifies **seat availability** and **academic eligibility** on course add.
  - Displays a **Minimum 3 Electives university advisory** with an explicit confirmation override when $\ge 3$ eligible options exist, and automatically exempts students when fewer than 3 eligible electives are available.

### 4.3. Administrator Portal (Enhanced)
- **GAT Model Intelligence Panel:** Displays graph entity counts (`207` nodes, `2,693` directed/self-loop edges), 80/20 split stats, final BCE loss (`0.3416`), and held-out Precision@3 & NDCG@3 comparison against the Rule-Based baseline.
- **CGPA & Domain Distribution Cards:** Tracks institutional student breakdown (`< 7.0`, `= 7.0`, `> 7.0`) and domain selection share.
- **6-Chart Visual Analytics (`/admin/reports`):** Includes **Student CGPA Distribution** and **GAT vs Rule-Based Benchmark** charts alongside popular electives, domains, interests, and demand-vs-capacity.
- **Interactive Database Viewer (`/admin/database-viewer`):** Self-contained SQLite browser (`database_viewer.html`).

---

## 5. Hybrid GAT + Rule-Based Recommendation Architecture

### 5.1. Preserved 5-Factor Rule-Based Score
For every course $C_i$, the normalized score $S(C_i) \in [0, 100]$ preserves exact weights:
1. **Interest Domain Match (35 pts):** Exact domain match (`30` pts) + keyword synergy bonus (`+5` max).
2. **Career Goal Match (25 pts):** Matched target career roles (`18` + scaled overlap up to `25`).
3. **Academic Readiness (20 pts):** CGPA surplus (`10` pts) + Prerequisite completion ratio (`10` pts).
4. **Programming Skill Match (10 pts):** Ratio of student verified languages to course requirements.
5. **Workload Preference Fit (10 pts):** Exact match (`10`), 1-tier gap (`6.5`), 2-tier gap (`3.0`).

Missing mandatory prerequisites or CGPA `< min_cgpa` strictly mark `is_eligible = False` and bar selection regardless of Rule-Based or GAT score.

### 5.2. In-Memory Multipartite Graph & PyTorch GAT (`gat_model.py`)
SQLite remains the sole persistent relational store. `HeteroGraphData` constructs an in-memory graph over:
- **5 Node Types (`207` nodes on seeded DB):** Students (`118`), Elective Courses (`24`), Domains (`12`), Programming Skills (`7`), Career Goals (`46`). Each node combines a 6D static structural feature vector (5-type indicator + normalized CGPA / `min_cgpa`) with a learnable 26D embedding (`32` total input dim).
- **6 Bidirectional Edge Types (`2,693` directed edges including self-loops):**
  - `Student <-> Domain` (Interested in)
  - `Student <-> Skill` (Has programming skill)
  - `Student <-> Career` (Aspires to career)
  - `Course <-> Domain` (Belongs to)
  - `Course <-> Skill` (Requires)
  - `Course <-> Career` (Leads to)
  - `Student <-> Course` (Selected — target link prediction relation, split 80% Train / 20% Test with **0% test-edge leakage** into message passing)
- **Model Architecture (`GATRecommenderModel`):**
  - Layer 1: `MultiHeadGATLayer(in=32, out=32, heads=4, concat=True)` -> ELU -> Dropout (`0.1`) -> `128`D
  - Layer 2: `MultiHeadGATLayer(in=128, out=32, heads=2, concat=False)` -> L2 Normalize -> `32`D
  - Scorer: `MLP([h_s || h_c || (h_s * h_c)])` (`96 -> 32 -> 1`) trained for `120` epochs (`Adam`, `lr=0.01`, `BCEWithLogitsLoss`, per-student negative sampling).
  - **Inductive Fallback:** New students registered after training obtain representations by averaging normalized L2 GAT embeddings of their connected Domain, Skill, and Career Goal neighbor nodes.

### 5.3. Hybrid Score Fusion & Safe Fallback
$$\text{HybridScore}(C_i) = 0.75 \cdot S_{\text{rule}}(C_i) + 0.25 \cdot S_{\text{GAT}}(C_i)$$
If PyTorch or `gat_model.pt` is unavailable or returns `None`, `recommendation.py` falls back seamlessly to $100\%$ Rule-Based scoring without interrupting portal workflows.

---

## 6. Database Architecture, Backup & Seeding

- **Database File:** `database/elective.db` (Pre-enhancement snapshot preserved at `database/elective_backup.db`).
- **9 Tables:** `users`, `students`, `courses`, `prerequisites`, `preferences`, `recommendations` (extended with `gat_score`, `hybrid_score`, `section`, `alternative_reason`), `selections`, `selection_submissions`, `system_settings`.
- **Demonstration Data Scripts:**
  - `backup_db.py`: Verifies integrity and copies `elective.db` to `elective_backup.db`.
  - `seed_foundational_courses.py`: Inserts `CS301`–`CS308` foundational electives (also integrated into `database.py` for fresh setups).
  - `seed_100_students.py`: Inserts `110` synthetic demonstration students (`CS2023101`–`CS2023210`, labeled `[Demo ...]` / `demo.university.edu`) spanning CGPA `< 7.0`, `= 7.0`, and `> 7.0`.
  - `migrate_recommendations_table.py`: Non-destructive schema migration adding GAT/Section columns to existing databases.

---

## 7. Project Directory Structure

```
elective-course-selection/
├── app.py                              # Flask routes, auth decorators, CSV exports, analytics API
├── database.py                         # SQLite schema initialization, 23 courses & sample accounts
├── recommendation.py                   # Hybrid GAT + Rule-Based engine & Section A/B router
├── gat_model.py                        # PyTorch Multi-Head GAT, graph builder & 80/20 evaluation
├── seed_foundational_courses.py        # Non-destructive CS301-CS308 foundational course seeder
├── seed_100_students.py                # 110 labeled demo student profiles + selections generator
├── migrate_recommendations_table.py    # Non-destructive migration for GAT recommendation columns
├── backup_db.py                        # Verified SQLite backup utility
├── generate_db_viewer.py               # Standalone interactive database browser generator
├── test_app.py                         # 7-suite end-to-end portal & CRUD regression tests
├── test_gat_scenarios.py               # 10 targeted CGPA, Section A/B, credit & clash tests
├── requirements.txt                    # Python package specifications (Flask, Pandas, PyTorch...)
├── database/
│   ├── elective.db                     # Live SQLite database
│   ├── elective_backup.db              # Pre-enhancement backup snapshot
│   ├── gat_model.pt                    # Saved PyTorch GAT checkpoint
│   └── gat_stats.json                  # Training curve & Precision@3/Recall@3/NDCG@3 metrics
├── templates/                          # Jinja2 HTML views (student, admin, recommendations, reports)
├── static/                             # CSS styles & Chart.js client scripts
└── screenshots/                        # High-resolution portal UI captures
```

---

## 8. Installation & Execution Guide

### 8.1. Prerequisites
- Python 3.10–3.13 (CPU PyTorch 2.5+ supported; no GPU required).

### 8.2. Setup & Running Locally
```bash
cd elective-course-selection

# Create & activate virtual environment (Windows PowerShell)
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# Install dependencies (including PyTorch CPU)
pip install -r requirements.txt

# (Optional on a fresh setup) Initialize DB, seed 110 demo students, and train GAT
python database.py
python seed_100_students.py
python gat_model.py

# Start Flask server
python app.py
```
Open **[http://localhost:5000](http://localhost:5000)** in your browser.

---

## 9. Demonstration Accounts & Credentials

| Role | Name / Description | Email / Username | Password | Notes |
|---|---|---|---|---|
| **Administrator** | Dean of Academics | `admin@university.edu` / `admin` | `admin123` | Accesses GAT intelligence, CGPA stats, CRUD & analytics. |
| **Student (Active)** | John Doe (AI & DS) | `john@university.edu` / `john_doe` | `password123` | Section A (>= 3 matches) + saved selections. |
| **Student (Approved)** | Sarah Connor (Web/Cloud) | `sarah@university.edu` / `sarah_connor` | `password123` | Approved 9-credit submission. |
| **Student (Demo Cohort)** | `demo101` .. `demo210` | `demo101@demo.university.edu` | `Password@123` | Clearly marked `[Demo ...]` synthetic cohort records. |

---

## 10. Automated Testing & Verification

Run both verification suites after setup:

```bash
# 10 targeted CGPA, Section A/B fallback, prerequisite, credit & clash scenarios
python test_gat_scenarios.py

# 7 end-to-end portal, auth, hybrid recommendation, admin CRUD & analytics regression suites
python test_app.py
```

### Summary of Verified GAT Scenarios (`test_gat_scenarios.py`)
1. **CGPA 6.0:** Blocks high-cutoff `CS402` (`min_cgpa=7.5`), allows foundational `CS301` (`min_cgpa=5.0`).
2. **CGPA 7.0 Boundary:** Permits `CS401` (`7.0` cutoff), blocks `CS412` (`8.0` cutoff).
3. **CGPA 8.5:** Clears `CS412` (`8.0` cutoff).
4. **Exactly 1 Section A Match:** Triggers Section B **Foundational Theory Pathway** fallback (`CGPA <= 7.0`).
5. **Exactly 2 Section A Matches:** Triggers Section B **Cross-Domain Specialization Pathway** fallback (`CGPA > 7.0`).
6. **$\ge 3$ Section A Matches:** Student 1 receives primary Section A matches directly.
7. **Unmatched Domain Preference:** Produces graceful baseline scoring without crashing.
8. **Missing Prerequisites (`CGPA 9.2`):** Strictly locks `CS401` (`is_eligible = False`).
9. **Credit Limit (`16 > 12`):** Submission rejected cleanly.
10. **Timetable Clash (`Slot A + Slot A`):** Conflicting slot submission blocked cleanly.

---

## 11. Honest Evaluation & Limitations

- **Held-Out 80/20 Selection Split Metrics (`database/gat_stats.json`, 180 Train / 46 Test interactions):**
  - **GAT Model:** `Precision@3 = 0.1491` (`14.9%`), `Recall@3 = 0.3684` (`36.8%`), `NDCG@3 = 0.2745`
  - **Rule-Based Baseline (unseen candidate ranking):** `Precision@3 = 0.1140` (`11.4%`), `Recall@3 = 0.2632` (`26.3%`), `NDCG@3 = 0.2289`
- **Important Caveats:**
  - The 110 cohort student profiles (`[Demo 101..210]`) are **synthetically generated demonstration records**, not real historical university transcripts; these numbers demonstrate working end-to-end training and held-out link prediction mechanics rather than real-world academic generalization.
  - Because selection sparsity is still small (~2 selections per synthetic student across 24 courses), a full retraining pass should be triggered periodically (`python gat_model.py`) if significant real student enrollment history is accumulated.

---

## 12. Application Screenshots
High-resolution screenshots captured across key workflows are stored under [`screenshots/`](screenshots/):
- Landing & Catalogue: `01_homepage.png`, `02_courses_catalogue.png`
- Auth & Portal: `03_login_page.png`, `04_registration_page.png`, `05_student_dashboard.png`
- Preferences, Recommendations, Comparison & Selection: `06_student_preferences.png`, `07_recommendations.png`, `08_course_comparison.png`, `09_elective_selection.png`
- Administration & Reports: `10_admin_dashboard.png`, `11_admin_courses.png`, `12_analytics_and_reports.png`
