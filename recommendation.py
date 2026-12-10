"""
Recommendation Engine for Assistance in Elective Course Selection.
Implements a Hybrid Graph Attention Network (GAT) + Rule-Based recommendation architecture.

Architecture Overview:
1. Rule-Based Component:
   - Five-factor explainable weighted multi-criteria algorithm:
     - Interest Domain Match: 35%
     - Career Goal Match: 25%
     - Academic Readiness (CGPA + Prerequisite Mastery): 20%
     - Programming Skill Match: 10%
     - Workload Preference Fit: 10%
   - Mandatory prerequisite check and minimum CGPA threshold gate (cannot be overridden).

2. Graph Attention Network (GAT) Component:
   - Evaluates multi-hop topological affinities across student, elective, domain, skill, and career nodes.
   - Generates non-linear collaborative relevance scores.

3. Hybrid Scoring:
   - Combines GAT predictions with the 5-factor rule-based score while preserving original relative weights.
   - Fallback to pure rule-based recommendation if GAT is unavailable or untrained.

4. Two Distinct Recommendation Sections:
   - Section A: Top Recommended Electives (domain and career-aligned recommendations boosted by GAT).
   - Section B: Additional Suitable Alternatives (foundational theory and cross-domain electives).
   - CGPA-based fallback logic (CGPA <= 7.0 foundational pathway vs CGPA > 7.0 cross-domain pathway).
"""

import json
import sqlite3
import os
from database import get_db_connection

FOUNDATIONAL_COURSE_CODES = {
    'CS301': 'Data Structures',
    'CS302': 'Database Management Systems',
    'CS303': 'Operating Systems',
    'CS304': 'Computer Networks',
    'CS305': 'Linear Algebra',
    'CS306': 'Python Programming',
    'CS307': 'Design and Analysis of Algorithms (DAA)',
    'CS308': 'Discrete Mathematics'
}

def parse_list(data):
    """Safely parses JSON lists or comma-separated strings into clean lists of strings."""
    if not data:
        return []
    if isinstance(data, list):
        return [str(item).strip() for item in data if str(item).strip()]
    if isinstance(data, str):
        data = data.strip()
        if data.startswith('[') and data.endswith(']'):
            try:
                parsed = json.loads(data)
                return [str(x).strip() for x in parsed if str(x).strip()]
            except Exception:
                pass
        return [item.strip() for item in data.split(',') if item.strip()]
    return []

def calculate_course_recommendation(course, student_pref, student_info):
    """
    Calculates detailed recommendation metrics for a single course against student profile
    using the five-factor weighted scoring system.
    Returns a dictionary of scores, eligibility flag, reasons, and match category.
    """
    # 1. Extract and normalize student preferences
    interests = [i.lower() for i in parse_list(student_pref.get('interests', []))]
    career_goals = [c.lower() for c in parse_list(student_pref.get('career_goals', []))]
    skills = [s.lower() for s in parse_list(student_pref.get('programming_skills', []))]
    completed_prereqs = [p.lower() for p in parse_list(student_pref.get('completed_prerequisites', []))]
    pref_workload = (student_pref.get('workload_preference') or 'Moderate').strip().capitalize()
    student_cgpa = float(student_pref.get('cgpa') or student_info.get('cgpa') or 0.0)

    # 2. Extract course attributes
    course_id = course['id']
    course_code = course['code']
    course_name = course['name']
    course_domain = (course['domain'] or '').strip()
    course_prereqs = parse_list(course['prerequisites'])
    course_skills = parse_list(course['required_skills'])
    course_careers = parse_list(course['career_opportunities'])
    course_workload = (course['workload'] or 'Moderate').strip().capitalize()
    min_cgpa = float(course['min_cgpa'] or 6.0)

    reasons = []
    ineligibility_reasons = []
    is_eligible = True

    # 3. Mandatory Prerequisite & Academic Threshold Verification
    missing_prereqs = []
    for cp in course_prereqs:
        matched = any(cp.lower() in comp or comp in cp.lower() for comp in completed_prereqs)
        if not matched:
            missing_prereqs.append(cp)

    if missing_prereqs:
        is_eligible = False
        ineligibility_reasons.append(f"Missing mandatory prerequisite(s): {', '.join(missing_prereqs)}")

    if student_cgpa < min_cgpa:
        is_eligible = False
        ineligibility_reasons.append(f"CGPA ({student_cgpa:.2f}) does not meet the minimum eligibility threshold ({min_cgpa:.2f})")

    # 4. Interest Match (35 Points Max)
    interest_score = 0.0
    domain_lower = course_domain.lower()
    desc_lower = (course['description'] or '').lower()

    if any(i == domain_lower or i in domain_lower or domain_lower in i for i in interests):
        interest_score = 30.0
        reasons.append(f"Direct match with your chosen interest area in {course_domain}")
    else:
        # Check keyword presence in description or name
        keyword_hits = [i for i in interests if i in desc_lower or i in course_name.lower()]
        if keyword_hits:
            interest_score = min(22.0, 10.0 + len(keyword_hits) * 6.0)
            reasons.append(f"Covers topics aligned with your interests in {', '.join(keyword_hits).title()}")
        else:
            interest_score = 6.0

    # Extra bonus for multi-interest synergy
    secondary_hits = [i for i in interests if i != domain_lower and (i in desc_lower or i in course_name.lower())]
    if secondary_hits and interest_score < 35.0:
        interest_score = min(35.0, interest_score + len(secondary_hits) * 2.5)

    # 5. Career Goal Match (25 Points Max)
    career_score = 0.0
    matched_careers = []
    for cg in career_goals:
        for cc in course_careers:
            if cg in cc.lower() or cc.lower() in cg:
                matched_careers.append(cc)

    matched_careers = list(dict.fromkeys(matched_careers))

    if matched_careers:
        match_ratio = min(1.0, len(matched_careers) / max(1, len(course_careers)))
        career_score = min(25.0, 18.0 + (7.0 * match_ratio))
        reasons.append(f"Directly prepares you for career paths: {', '.join(matched_careers)}")
    else:
        career_score = 5.0

    # 6. Academic Readiness (20 Points Max: 10 CGPA + 10 Prerequisite Mastery)
    cgpa_component = 0.0
    if student_cgpa >= min_cgpa:
        cgpa_surplus = max(0.0, student_cgpa - min_cgpa)
        cgpa_component = min(10.0, 7.0 + (cgpa_surplus / 3.0) * 3.0)
    else:
        cgpa_component = max(0.0, (student_cgpa / min_cgpa) * 6.0)

    prereq_component = 0.0
    if not course_prereqs:
        prereq_component = 10.0
    else:
        completed_count = len(course_prereqs) - len(missing_prereqs)
        prereq_component = (completed_count / len(course_prereqs)) * 10.0

    academic_score = min(20.0, cgpa_component + prereq_component)
    if is_eligible:
        reasons.append(f"Strong academic readiness with CGPA {student_cgpa:.2f} (cutoff {min_cgpa:.2f}) and prerequisite clearance")
    else:
        reasons.append(f"Academic notice: {'; '.join(ineligibility_reasons)}")

    # 7. Programming Skill Match (10 Points Max)
    skill_score = 0.0
    matched_skills = []
    if not course_skills:
        skill_score = 10.0
    else:
        for cs in course_skills:
            if any(s in cs.lower() or cs.lower() in s for s in skills):
                matched_skills.append(cs)
        matched_skills = list(dict.fromkeys(matched_skills))
        skill_ratio = len(matched_skills) / len(course_skills)
        skill_score = min(10.0, skill_ratio * 10.0)

    if matched_skills:
        reasons.append(f"Utilizes your verified skills: {', '.join(matched_skills)}")
    elif not course_skills:
        reasons.append("General computing skills sufficient; no niche programming language mandated")
    else:
        reasons.append(f"Recommended to acquire/review: {', '.join(course_skills)}")

    # 8. Workload Preference Fit (10 Points Max)
    workload_levels = {'Easy': 1, 'Moderate': 2, 'Challenging': 3}
    student_level = workload_levels.get(pref_workload, 2)
    course_level = workload_levels.get(course_workload, 2)
    diff = abs(student_level - course_level)

    if diff == 0:
        workload_score = 10.0
        reasons.append(f"Course workload intensity ({course_workload}) perfectly matches your preference")
    elif diff == 1:
        workload_score = 6.5
        reasons.append(f"Course workload ({course_workload}) is reasonably aligned with your {pref_workload} preference")
    else:
        workload_score = 3.0
        reasons.append(f"Course workload ({course_workload}) differs significantly from your {pref_workload} preference")

    # 9. Total Score Calculation
    total_score = round(interest_score + career_score + academic_score + skill_score + workload_score, 1)
    total_score = max(0.0, min(100.0, total_score))

    if total_score >= 80.0:
        match_category = 'High Match'
    elif total_score >= 60.0:
        match_category = 'Moderate Match'
    else:
        match_category = 'Low Match'

    return {
        'course_id': course_id,
        'course_code': course_code,
        'course_name': course_name,
        'domain': course_domain,
        'credits': course['credits'],
        'workload': course_workload,
        'faculty_name': course['faculty_name'],
        'available_seats': course['available_seats'],
        'total_seats': course['total_seats'],
        'slot': course['slot'],
        'prerequisites': course['prerequisites'],
        'required_skills': course['required_skills'],
        'career_opportunities': course['career_opportunities'],
        'score': total_score,
        'interest_score': round(interest_score, 1),
        'career_score': round(career_score, 1),
        'academic_score': round(academic_score, 1),
        'skill_score': round(skill_score, 1),
        'workload_score': round(workload_score, 1),
        'is_eligible': is_eligible,
        'ineligibility_reason': '; '.join(ineligibility_reasons) if ineligibility_reasons else None,
        'match_category': match_category,
        'reasons': reasons
    }

def get_gat_system():
    """Safely retrieves the GAT system singleton, or None if unavailable."""
    try:
        from gat_model import GATSystem
        return GATSystem.get_instance()
    except Exception as e:
        print(f"[recommendation.py] Warning: GATSystem unavailable ({e}). Falling back to Rule-Based.")
        return None

def generate_recommendations_for_student(student_id):
    """
    Generates personalized recommendations using the Hybrid GAT + Rule-Based architecture.
    Partitions results into Section A (Top Recommended) and Section B (Additional Alternatives),
    enforcing CGPA-based fallback logic and persisting to SQLite.
    """
    conn = get_db_connection()
    cursor = conn.cursor()

    # Fetch student record
    cursor.execute("SELECT * FROM students WHERE id = ?", (student_id,))
    student_info = cursor.fetchone()
    if not student_info:
        conn.close()
        return []

    # Fetch student preferences
    cursor.execute("SELECT * FROM preferences WHERE student_id = ?", (student_id,))
    pref_row = cursor.fetchone()

    if pref_row:
        student_pref = dict(pref_row)
    else:
        student_pref = {
            'interests': json.dumps(['Artificial Intelligence', 'Data Science', 'Web Development']),
            'career_goals': json.dumps(['Software Developer', 'Data Scientist']),
            'programming_skills': json.dumps(['Python', 'Java']),
            'cgpa': student_info['cgpa'],
            'completed_prerequisites': json.dumps(['Data Structures & Algorithms', 'Programming in C', 'Database Management Systems']),
            'workload_preference': 'Moderate'
        }

    student_cgpa = float(student_pref.get('cgpa') or student_info.get('cgpa') or 0.0)
    interests_list = [i.lower() for i in parse_list(student_pref.get('interests', []))]

    # Fetch all courses
    cursor.execute("SELECT * FROM courses ORDER BY code ASC")
    courses = [dict(c) for c in cursor.fetchall()]

    # Fetch GAT System
    gat_sys = get_gat_system()

    raw_recommendations = []
    for c in courses:
        rec = calculate_course_recommendation(c, student_pref, dict(student_info))

        # Query GAT score
        gat_score = None
        if gat_sys is not None:
            gat_score = gat_sys.predict_relevance(student_id, c['id'])

        # Hybrid Score: 75% Rule-Based (preserving 5-factor ratio) + 25% GAT collaborative topology
        if gat_score is not None:
            hybrid_score = round(0.75 * rec['score'] + 0.25 * gat_score, 1)
            rec['gat_score'] = gat_score
            rec['hybrid_score'] = hybrid_score
        else:
            rec['gat_score'] = None
            rec['hybrid_score'] = rec['score']

        rec['student_id'] = student_id
        raw_recommendations.append(rec)

    # Separate eligible and ineligible
    eligible_recs = [r for r in raw_recommendations if r['is_eligible']]
    ineligible_recs = [r for r in raw_recommendations if not r['is_eligible']]

    # Sort eligible by hybrid score descending
    eligible_recs.sort(key=lambda x: x['hybrid_score'], reverse=True)

    # Partitioning into Section A and Section B:
    # Section A criteria:
    # 1. Course is eligible
    # 2. Directly matches student's interest domain OR has high score (>= 65.0)
    # 3. Not purely foundational theory unless student explicitly chose foundational theory
    section_a = []
    section_b_candidates = []

    for r in eligible_recs:
        c_domain = (r['domain'] or '').lower()
        is_direct_interest = any(i == c_domain or i in c_domain or c_domain in i for i in interests_list)
        is_foundational = r['course_code'] in FOUNDATIONAL_COURSE_CODES

        if (is_direct_interest or r['hybrid_score'] >= 65.0) and not is_foundational:
            r['section'] = 'A'
            r['alternative_reason'] = None
            section_a.append(r)
        else:
            section_b_candidates.append(r)

    # CGPA-Based Fallback Logic when Section A has fewer than 3 electives
    cgpa_fallback_applied = False
    fallback_type = None

    if len(section_a) < 3:
        cgpa_fallback_applied = True

        if student_cgpa <= 7.0:
            fallback_type = "Foundational Theory Pathway (CGPA <= 7.0)"
            def sort_key_low_cgpa(item):
                is_found = 1 if item['course_code'] in FOUNDATIONAL_COURSE_CODES else 0
                return (is_found, item['hybrid_score'])

            section_b_candidates.sort(key=sort_key_low_cgpa, reverse=True)

            for item in section_b_candidates:
                if item['course_code'] in FOUNDATIONAL_COURSE_CODES:
                    item['alternative_reason'] = (
                        f"Foundational Theory Alternative: University curriculum guidance recommends "
                        f"strengthening core computing foundations in {item['course_name']} "
                        f"(CGPA {student_cgpa:.2f} <= 7.0 academic readiness pathway)."
                    )
                else:
                    item['alternative_reason'] = (
                        f"Applied Alternative: Practical course in {item['domain']} aligned with accessible "
                        f"prerequisites and moderate workload (CGPA {student_cgpa:.2f} pathway)."
                    )
        else:
            fallback_type = "Cross-Domain Specialization Pathway (CGPA > 7.0)"
            def sort_key_high_cgpa(item):
                is_adv = 1 if item['course_code'] not in FOUNDATIONAL_COURSE_CODES else 0
                return (is_adv, item['hybrid_score'])

            section_b_candidates.sort(key=sort_key_high_cgpa, reverse=True)

            for item in section_b_candidates:
                if item['course_code'] not in FOUNDATIONAL_COURSE_CODES:
                    item['alternative_reason'] = (
                        f"Cross-Domain Alternative: Advanced complementary elective in {item['domain']} "
                        f"to broaden specialization beyond your primary interest (CGPA {student_cgpa:.2f} > 7.0 pathway)."
                    )
                else:
                    item['alternative_reason'] = (
                        f"Theoretical Foundation: Rigorous mathematical/systems foundation in {item['course_name']} "
                        f"to support advanced research and graduate applications."
                    )

    # Assign Section B label to remaining candidates
    for item in section_b_candidates:
        item['section'] = 'B'
        if not item.get('alternative_reason'):
            if item['course_code'] in FOUNDATIONAL_COURSE_CODES:
                item['alternative_reason'] = f"Foundational elective in {item['course_name']} providing core theory support."
            else:
                item['alternative_reason'] = f"Alternative career pathway elective in {item['domain']}."

    # Ineligible courses belong to neither section for selection, marked section 'Ineligible'
    for r in ineligible_recs:
        r['section'] = 'Ineligible'
        r['alternative_reason'] = r['ineligibility_reason']

    all_to_save = section_a + section_b_candidates + ineligible_recs

    # Persist to database
    for rec in all_to_save:
        cursor.execute('''
        INSERT INTO recommendations (
            student_id, course_id, score, interest_score, career_score,
            academic_score, skill_score, workload_score, is_eligible,
            ineligibility_reason, match_category, reasons, gat_score,
            hybrid_score, section, alternative_reason, computed_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        ON CONFLICT(student_id, course_id) DO UPDATE SET
            score = excluded.score,
            interest_score = excluded.interest_score,
            career_score = excluded.career_score,
            academic_score = excluded.academic_score,
            skill_score = excluded.skill_score,
            workload_score = excluded.workload_score,
            is_eligible = excluded.is_eligible,
            ineligibility_reason = excluded.ineligibility_reason,
            match_category = excluded.match_category,
            reasons = excluded.reasons,
            gat_score = excluded.gat_score,
            hybrid_score = excluded.hybrid_score,
            section = excluded.section,
            alternative_reason = excluded.alternative_reason,
            computed_at = CURRENT_TIMESTAMP
        ''', (
            student_id,
            rec['course_id'],
            rec['score'],
            rec['interest_score'],
            rec['career_score'],
            rec['academic_score'],
            rec['skill_score'],
            rec['workload_score'],
            1 if rec['is_eligible'] else 0,
            rec['ineligibility_reason'],
            rec['match_category'],
            json.dumps(rec['reasons']),
            rec.get('gat_score'),
            rec.get('hybrid_score'),
            rec.get('section', 'A'),
            rec.get('alternative_reason')
        ))

    conn.commit()
    conn.close()

    return {
        'section_a': section_a,
        'section_b': section_b_candidates,
        'ineligible': ineligible_recs,
        'all_recommendations': all_to_save,
        'cgpa_fallback_applied': cgpa_fallback_applied,
        'fallback_type': fallback_type,
        'student_cgpa': student_cgpa,
        'gat_active': gat_sys is not None
    }

def get_saved_recommendations(student_id):
    """Retrieves saved recommendations from the database for a student."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('''
    SELECT r.*, c.code AS course_code, c.name AS course_name, c.domain,
           c.credits, c.workload, c.faculty_name, c.available_seats,
           c.total_seats, c.slot, c.prerequisites, c.required_skills,
           c.career_opportunities, c.description, c.min_cgpa
    FROM recommendations r
    JOIN courses c ON r.course_id = c.id
    WHERE r.student_id = ?
    ORDER BY r.is_eligible DESC, COALESCE(r.hybrid_score, r.score) DESC
    ''', (student_id,))
    rows = cursor.fetchall()
    conn.close()

    results = []
    for r in rows:
        d = dict(r)
        d['reasons'] = parse_list(d['reasons'])
        results.append(d)
    return results

def get_structured_recommendations(student_id):
    """
    Returns structured recommendations organized by Section A, Section B, and Ineligible,
    along with GAT statistics and fallback flags.
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM courses")
    total_courses = cursor.fetchone()[0]
    cursor.execute("SELECT cgpa FROM students WHERE id = ?", (student_id,))
    st = cursor.fetchone()
    cgpa = float(st['cgpa'] if st and st['cgpa'] else 0.0)
    conn.close()

    recs = get_saved_recommendations(student_id)
    needs_refresh = (not recs) or (len(recs) < total_courses) or any(r.get('hybrid_score') is None for r in recs)

    if needs_refresh:
        gen_res = generate_recommendations_for_student(student_id)
        if isinstance(gen_res, dict):
            return gen_res
        recs = get_saved_recommendations(student_id)

    section_a = [r for r in recs if r['is_eligible'] and r.get('section') == 'A']
    section_b = [r for r in recs if r['is_eligible'] and r.get('section') == 'B']
    ineligible = [r for r in recs if not r['is_eligible']]

    cgpa_fallback_applied = len(section_a) < 3
    fallback_type = None
    if cgpa_fallback_applied:
        fallback_type = "Foundational Theory Pathway (CGPA <= 7.0)" if cgpa <= 7.0 else "Cross-Domain Specialization Pathway (CGPA > 7.0)"

    gat_sys = get_gat_system()

    return {
        'section_a': section_a,
        'section_b': section_b,
        'ineligible': ineligible,
        'all_recommendations': recs,
        'cgpa_fallback_applied': cgpa_fallback_applied,
        'fallback_type': fallback_type,
        'student_cgpa': cgpa,
        'gat_active': gat_sys is not None
    }
