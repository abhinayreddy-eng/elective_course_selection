"""
Graph Attention Network (GAT) Recommender for Assistance in Elective Course Selection.
Implements a heterogeneous multipartite graph pipeline using PyTorch.

Graph Entities:
- Student Nodes
- Elective Course Nodes
- Domain Nodes
- Programming Skill Nodes
- Career Goal Nodes

Graph Relations:
- Student -> Interested in -> Domain
- Student -> Has -> Programming Skill
- Student -> Interested in -> Career Goal
- Student -> Selected -> Elective (Link prediction target)
- Elective -> Belongs to -> Domain
- Elective -> Requires -> Skill

Features:
- Multi-Head Graph Attention Network (GAT) with self-attention coefficients and LeakyReLU.
- Learnable node embeddings combined with structural node-type and attribute encodings.
- Inductive inference support: evaluates new or modified student profiles via attention-weighted
  neighbor aggregation over their connected Domain, Skill, and Career nodes.
- Zero-leakage 80/20 Train/Test split on selection edges.
- Evaluation metrics: Precision@3, Recall@3, NDCG@3 vs Rule-Based baseline.
"""

import os
import json
import sqlite3
import math
import random
import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, 'database', 'elective.db')
MODEL_PATH = os.path.join(BASE_DIR, 'database', 'gat_model.pt')
STATS_PATH = os.path.join(BASE_DIR, 'database', 'gat_stats.json')

class MultiHeadGATLayer(nn.Module):
    """
    Multi-head Graph Attention Layer (Velickovic et al., ICLR 2018).
    Computes masked self-attention coefficients across graph edges.
    """
    def __init__(self, in_features, out_features, num_heads=4, concat=True, dropout=0.1, alpha=0.2):
        super(MultiHeadGATLayer, self).__init__()
        self.in_features = in_features
        self.out_features = out_features
        self.num_heads = num_heads
        self.concat = concat
        self.dropout = dropout
        self.alpha = alpha

        self.W = nn.Parameter(torch.empty(size=(num_heads, in_features, out_features)))
        nn.init.xavier_uniform_(self.W.data, gain=1.414)

        self.a_src = nn.Parameter(torch.empty(size=(num_heads, out_features, 1)))
        self.a_dst = nn.Parameter(torch.empty(size=(num_heads, out_features, 1)))
        nn.init.xavier_uniform_(self.a_src.data, gain=1.414)
        nn.init.xavier_uniform_(self.a_dst.data, gain=1.414)

        self.leakyrelu = nn.LeakyReLU(self.alpha)
        self.dropout_layer = nn.Dropout(self.dropout)

    def forward(self, h, adj_indices):
        N = h.size(0)
        h_prime = torch.matmul(h.unsqueeze(0), self.W)  # [H, N, F_out]

        score_src = torch.matmul(h_prime, self.a_src)  # [H, N, 1]
        score_dst = torch.matmul(h_prime, self.a_dst)  # [H, N, 1]

        src_indices = adj_indices[0]
        dst_indices = adj_indices[1]

        edge_scores = score_src[:, src_indices, 0] + score_dst[:, dst_indices, 0]  # [H, E]
        edge_scores = self.leakyrelu(edge_scores)

        # Stable softmax per destination node
        exp_scores = torch.exp(edge_scores - edge_scores.max(dim=1, keepdim=True)[0])
        sum_exp = torch.zeros(self.num_heads, N, device=h.device)
        for h_idx in range(self.num_heads):
            sum_exp[h_idx].scatter_add_(0, dst_indices, exp_scores[h_idx])

        sum_exp = torch.clamp(sum_exp, min=1e-12)
        alpha_edges = exp_scores / sum_exp[:, dst_indices]
        alpha_edges = self.dropout_layer(alpha_edges)

        h_out = torch.zeros(self.num_heads, N, self.out_features, device=h.device)
        for h_idx in range(self.num_heads):
            weighted_features = h_prime[h_idx, src_indices] * alpha_edges[h_idx].unsqueeze(1)
            h_out[h_idx].index_add_(0, dst_indices, weighted_features)

        if self.concat:
            out = h_out.permute(1, 0, 2).contiguous().view(N, self.num_heads * self.out_features)
        else:
            out = h_out.mean(dim=0)

        return out

class HeteroGraphData:
    """
    Constructs an in-memory multipartite graph from SQLite tables without altering the DB.
    """
    def __init__(self, db_path=DB_PATH):
        self.db_path = db_path
        self.load_graph_from_db()

    def parse_json_or_csv(self, val):
        if not val:
            return []
        if isinstance(val, list):
            return [str(x).strip() for x in val if str(x).strip()]
        val = str(val).strip()
        if val.startswith('[') and val.endswith(']'):
            try:
                parsed = json.loads(val)
                return [str(x).strip() for x in parsed if str(x).strip()]
            except Exception:
                pass
        return [x.strip() for x in val.split(',') if x.strip()]

    def load_graph_from_db(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        # 1. Fetch Students
        cursor.execute("SELECT id, roll_number, full_name, cgpa FROM students ORDER BY id ASC")
        students = cursor.fetchall()
        self.student_ids = [s['id'] for s in students]
        self.student_to_idx = {sid: idx for idx, sid in enumerate(self.student_ids)}
        self.student_records = {s['id']: dict(s) for s in students}

        # 2. Fetch Courses
        cursor.execute("SELECT * FROM courses ORDER BY id ASC")
        courses = cursor.fetchall()
        self.course_ids = [c['id'] for c in courses]
        self.course_to_idx = {cid: idx for idx, cid in enumerate(self.course_ids)}
        self.course_records = {c['id']: dict(c) for c in courses}

        # 3. Fetch Preferences
        cursor.execute("SELECT student_id, interests, career_goals, programming_skills, cgpa FROM preferences")
        preferences = cursor.fetchall()
        self.pref_records = {p['student_id']: dict(p) for p in preferences}

        # 4. Fetch Selections
        cursor.execute("SELECT student_id, course_id FROM selections")
        selections = cursor.fetchall()

        conn.close()

        # Extract unique Domains, Skills, Careers
        domains_set = set()
        skills_set = set()
        careers_set = set()

        for c in courses:
            if c['domain']:
                domains_set.add(c['domain'].strip().lower())
            for s in self.parse_json_or_csv(c['required_skills']):
                skills_set.add(s.strip().lower())
            for cg in self.parse_json_or_csv(c['career_opportunities']):
                careers_set.add(cg.strip().lower())

        for p in preferences:
            for d in self.parse_json_or_csv(p['interests']):
                domains_set.add(d.strip().lower())
            for s in self.parse_json_or_csv(p['programming_skills']):
                skills_set.add(s.strip().lower())
            for cg in self.parse_json_or_csv(p['career_goals']):
                careers_set.add(cg.strip().lower())

        self.domains = sorted(list(domains_set))
        self.skills = sorted(list(skills_set))
        self.careers = sorted(list(careers_set))

        self.domain_to_idx = {d: idx for idx, d in enumerate(self.domains)}
        self.skill_to_idx = {s: idx for idx, s in enumerate(self.skills)}
        self.career_to_idx = {c: idx for idx, c in enumerate(self.careers)}

        self.num_students = len(self.student_ids)
        self.num_courses = len(self.course_ids)
        self.num_domains = len(self.domains)
        self.num_skills = len(self.skills)
        self.num_careers = len(self.careers)

        self.student_offset = 0
        self.course_offset = self.num_students
        self.domain_offset = self.course_offset + self.num_courses
        self.skill_offset = self.domain_offset + self.num_domains
        self.career_offset = self.skill_offset + self.num_skills
        self.total_nodes = self.career_offset + self.num_careers

        edges_src = []
        edges_dst = []

        # Self-loops
        for i in range(self.total_nodes):
            edges_src.append(i)
            edges_dst.append(i)

        # Course <-> Domain
        for c in courses:
            c_u = self.course_offset + self.course_to_idx[c['id']]
            if c['domain'] and c['domain'].strip().lower() in self.domain_to_idx:
                d_v = self.domain_offset + self.domain_to_idx[c['domain'].strip().lower()]
                edges_src.extend([c_u, d_v])
                edges_dst.extend([d_v, c_u])

            # Course <-> Skill
            for s in self.parse_json_or_csv(c['required_skills']):
                if s.strip().lower() in self.skill_to_idx:
                    s_v = self.skill_offset + self.skill_to_idx[s.strip().lower()]
                    edges_src.extend([c_u, s_v])
                    edges_dst.extend([s_v, c_u])

            # Course <-> Career
            for cg in self.parse_json_or_csv(c['career_opportunities']):
                if cg.strip().lower() in self.career_to_idx:
                    cg_v = self.career_offset + self.career_to_idx[cg.strip().lower()]
                    edges_src.extend([c_u, cg_v])
                    edges_dst.extend([cg_v, c_u])

        # Student <-> Domain, Skill, Career
        for p in preferences:
            sid = p['student_id']
            if sid not in self.student_to_idx:
                continue
            s_u = self.student_offset + self.student_to_idx[sid]

            for d in self.parse_json_or_csv(p['interests']):
                if d.strip().lower() in self.domain_to_idx:
                    d_v = self.domain_offset + self.domain_to_idx[d.strip().lower()]
                    edges_src.extend([s_u, d_v])
                    edges_dst.extend([d_v, s_u])

            for s in self.parse_json_or_csv(p['programming_skills']):
                if s.strip().lower() in self.skill_to_idx:
                    s_v = self.skill_offset + self.skill_to_idx[s.strip().lower()]
                    edges_src.extend([s_u, s_v])
                    edges_dst.extend([s_v, s_u])

            for cg in self.parse_json_or_csv(p['career_goals']):
                if cg.strip().lower() in self.career_to_idx:
                    c_v = self.career_offset + self.career_to_idx[cg.strip().lower()]
                    edges_src.extend([s_u, c_v])
                    edges_dst.extend([c_v, s_u])

        # Student <-> Course Selections (Target interaction edges)
        valid_selections = []
        for sel in selections:
            sid = sel['student_id']
            cid = sel['course_id']
            if sid in self.student_to_idx and cid in self.course_to_idx:
                valid_selections.append((sid, cid))

        # Split selections into 80% Train, 20% Test (0% data leakage)
        random.seed(42)
        random.shuffle(valid_selections)
        split_idx = int(len(valid_selections) * 0.8)
        self.train_selections = valid_selections[:split_idx]
        self.test_selections = valid_selections[split_idx:]
        self.train_set = set(self.train_selections)

        for sid, cid in self.train_selections:
            s_u = self.student_offset + self.student_to_idx[sid]
            c_v = self.course_offset + self.course_to_idx[cid]
            edges_src.extend([s_u, c_v])
            edges_dst.extend([c_v, s_u])

        self.edge_index = torch.tensor([edges_src, edges_dst], dtype=torch.long)

        # Static structural features: [5 type indicators + normalized academic value] = dim 6
        self.static_dim = 6
        self.static_features = torch.zeros(self.total_nodes, self.static_dim)

        self.static_features[:self.course_offset, 0] = 1.0
        for sid, idx in self.student_to_idx.items():
            cgpa = float(self.student_records[sid].get('cgpa') or 6.0)
            self.static_features[self.student_offset + idx, 5] = cgpa / 10.0

        self.static_features[self.course_offset:self.domain_offset, 1] = 1.0
        for cid, idx in self.course_to_idx.items():
            min_cgpa = float(self.course_records[cid].get('min_cgpa') or 6.0)
            self.static_features[self.course_offset + idx, 5] = min_cgpa / 10.0

        self.static_features[self.domain_offset:self.skill_offset, 2] = 1.0
        self.static_features[self.skill_offset:self.career_offset, 3] = 1.0
        self.static_features[self.career_offset:, 4] = 1.0

class GATRecommenderModel(nn.Module):
    """
    Two-layer Multi-Head Graph Attention Network with learnable node embeddings
    combined with structural node features.
    """
    def __init__(self, num_nodes, static_dim=6, emb_dim=26, hidden_dim=32, out_dim=32, num_heads_1=4, num_heads_2=2, dropout=0.1):
        super(GATRecommenderModel, self).__init__()
        self.node_emb = nn.Embedding(num_nodes, emb_dim)
        nn.init.xavier_uniform_(self.node_emb.weight)

        in_features = static_dim + emb_dim  # 32
        self.gat1 = MultiHeadGATLayer(in_features, hidden_dim, num_heads=num_heads_1, concat=True, dropout=dropout)
        self.gat2 = MultiHeadGATLayer(hidden_dim * num_heads_1, out_dim, num_heads=num_heads_2, concat=False, dropout=dropout)
        self.dropout = nn.Dropout(dropout)
        self.elu = nn.ELU()

        # Dot-product + interaction MLP for calibrated link affinity
        self.score_mlp = nn.Sequential(
            nn.Linear(out_dim * 3, 32),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(32, 1)
        )

    def forward(self, static_features, edge_index):
        node_ids = torch.arange(static_features.size(0), device=static_features.device)
        x = torch.cat([static_features, self.node_emb(node_ids)], dim=1)

        h1 = self.gat1(x, edge_index)
        h1 = self.elu(h1)
        h1 = self.dropout(h1)

        h2 = self.gat2(h1, edge_index)
        h2 = F.normalize(h2, p=2, dim=-1)
        return h2

    def predict_logits(self, embeddings, src_idx, dst_idx):
        h_src = embeddings[src_idx]
        h_dst = embeddings[dst_idx]
        hadamard = h_src * h_dst
        pair_features = torch.cat([h_src, h_dst, hadamard], dim=-1)
        return self.score_mlp(pair_features).squeeze(-1)

    def predict_from_vectors(self, h_src, h_dst):
        hadamard = h_src * h_dst
        pair_features = torch.cat([h_src, h_dst, hadamard], dim=-1)
        return torch.sigmoid(self.score_mlp(pair_features).squeeze(-1))

class GATSystem:
    """
    Manages GAT model training, saving, evaluation, and inductive inference.
    """
    _instance = None

    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def __init__(self, db_path=DB_PATH):
        self.db_path = db_path
        self.graph = HeteroGraphData(db_path=self.db_path)
        self.model = GATRecommenderModel(
            num_nodes=self.graph.total_nodes,
            static_dim=self.graph.static_dim,
            emb_dim=26,
            hidden_dim=32,
            out_dim=32,
            num_heads_1=4,
            num_heads_2=2,
            dropout=0.1
        )
        self.cached_embeddings = None
        self.stats = {}
        self.load_or_train()

    def train_gat(self, epochs=120, lr=0.01):
        print(f"[GATSystem] Starting GAT training for {epochs} epochs...")
        optimizer = torch.optim.Adam(self.model.parameters(), lr=lr, weight_decay=1e-4)
        criterion = nn.BCEWithLogitsLoss()

        static_feat = self.graph.static_features
        edge_index = self.graph.edge_index

        pos_pairs = [(s, c) for s, c in self.graph.train_selections]
        pos_src = [self.graph.student_offset + self.graph.student_to_idx[s] for s, _ in pos_pairs]
        pos_dst = [self.graph.course_offset + self.graph.course_to_idx[c] for _, c in pos_pairs]

        # Build student's positive course set for accurate negative sampling
        pos_by_student = {}
        for s, c in pos_pairs:
            pos_by_student.setdefault(s, set()).add(c)

        history_loss = []
        self.model.train()

        for epoch in range(1, epochs + 1):
            optimizer.zero_grad()
            embeddings = self.model(static_feat, edge_index)

            pos_logits = self.model.predict_logits(embeddings, pos_src, pos_dst)
            pos_labels = torch.ones_like(pos_logits)

            # Negative sampling: sample courses the student did NOT select
            neg_src = []
            neg_dst = []
            for s, _ in pos_pairs:
                s_node = self.graph.student_offset + self.graph.student_to_idx[s]
                neg_candidates = [cid for cid in self.graph.course_ids if cid not in pos_by_student.get(s, set())]
                if neg_candidates:
                    neg_cid = random.choice(neg_candidates)
                    neg_src.append(s_node)
                    neg_dst.append(self.graph.course_offset + self.graph.course_to_idx[neg_cid])

            neg_logits = self.model.predict_logits(embeddings, neg_src, neg_dst)
            neg_labels = torch.zeros_like(neg_logits)

            logits = torch.cat([pos_logits, neg_logits])
            labels = torch.cat([pos_labels, neg_labels])

            loss = criterion(logits, labels)
            loss.backward()
            optimizer.step()

            history_loss.append(round(loss.item(), 4))
            if epoch % 30 == 0 or epoch == epochs:
                print(f"  Epoch {epoch:03d}/{epochs} - BCE Loss: {loss.item():.4f}")

        self.model.eval()
        with torch.no_grad():
            self.cached_embeddings = self.model(static_feat, edge_index)

        eval_metrics = self.evaluate()

        self.stats = {
            'epochs': epochs,
            'final_loss': history_loss[-1] if history_loss else 0.0,
            'history_loss': history_loss,
            'total_nodes': self.graph.total_nodes,
            'students_count': self.graph.num_students,
            'courses_count': self.graph.num_courses,
            'domains_count': self.graph.num_domains,
            'skills_count': self.graph.num_skills,
            'careers_count': self.graph.num_careers,
            'edges_count': int(self.graph.edge_index.size(1)),
            'train_selections': len(self.graph.train_selections),
            'test_selections': len(self.graph.test_selections),
            'gat_precision_at_3': eval_metrics['gat_precision_at_3'],
            'gat_recall_at_3': eval_metrics['gat_recall_at_3'],
            'gat_ndcg_at_3': eval_metrics['gat_ndcg_at_3'],
            'rule_based_precision_at_3': eval_metrics['rule_based_precision_at_3'],
            'rule_based_recall_at_3': eval_metrics['rule_based_recall_at_3'],
            'rule_based_ndcg_at_3': eval_metrics['rule_based_ndcg_at_3']
        }

        self.save_model()
        return self.stats

    def evaluate(self):
        test_by_student = {}
        for sid, cid in self.graph.test_selections:
            test_by_student.setdefault(sid, set()).add(cid)

        if not test_by_student:
            return {
                'gat_precision_at_3': 0.0, 'gat_recall_at_3': 0.0, 'gat_ndcg_at_3': 0.0,
                'rule_based_precision_at_3': 0.0, 'rule_based_recall_at_3': 0.0, 'rule_based_ndcg_at_3': 0.0
            }

        gat_precisions, gat_recalls, gat_ndcgs = [], [], []
        rb_precisions, rb_recalls, rb_ndcgs = [], [], []

        from recommendation import calculate_course_recommendation
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        for sid, true_courses in test_by_student.items():
            if sid not in self.graph.student_to_idx:
                continue
            s_u = self.graph.student_offset + self.graph.student_to_idx[sid]

            # Exclude courses already seen in train set for this student so we rank unseen candidates cleanly
            train_courses = {c for st, c in self.graph.train_selections if st == sid}
            candidate_courses = [cid for cid in self.graph.course_ids if cid not in train_courses]

            # 1. GAT Predictions
            course_scores_gat = []
            for cid in candidate_courses:
                c_v = self.graph.course_offset + self.graph.course_to_idx[cid]
                with torch.no_grad():
                    logit = self.model.predict_logits(self.cached_embeddings, [s_u], [c_v]).item()
                    score = 1.0 / (1.0 + math.exp(-logit))
                course_scores_gat.append((cid, score))

            course_scores_gat.sort(key=lambda x: x[1], reverse=True)
            top3_gat = [cid for cid, _ in course_scores_gat[:3]]

            hits_gat = len(set(top3_gat).intersection(true_courses))
            gat_precisions.append(hits_gat / 3.0)
            gat_recalls.append(hits_gat / len(true_courses))
            dcg_gat = sum([1.0 / math.log2(rank + 1) for rank, cid in enumerate(top3_gat, start=1) if cid in true_courses])
            idcg_gat = sum([1.0 / math.log2(rank + 1) for rank in range(1, min(3, len(true_courses)) + 1)])
            gat_ndcgs.append(dcg_gat / idcg_gat if idcg_gat > 0 else 0.0)

            # 2. Rule-Based Predictions on same candidate courses
            cursor.execute("SELECT * FROM students WHERE id = ?", (sid,))
            s_row = cursor.fetchone()
            cursor.execute("SELECT * FROM preferences WHERE student_id = ?", (sid,))
            p_row = cursor.fetchone()

            if s_row and p_row:
                s_dict = dict(s_row)
                p_dict = dict(p_row)
                rb_scores = []
                for cid in candidate_courses:
                    c_rec = self.graph.course_records[cid]
                    rec_res = calculate_course_recommendation(c_rec, p_dict, s_dict)
                    rb_scores.append((cid, rec_res['score']))

                rb_scores.sort(key=lambda x: x[1], reverse=True)
                top3_rb = [cid for cid, _ in rb_scores[:3]]

                hits_rb = len(set(top3_rb).intersection(true_courses))
                rb_precisions.append(hits_rb / 3.0)
                rb_recalls.append(hits_rb / len(true_courses))
                dcg_rb = sum([1.0 / math.log2(rank + 1) for rank, cid in enumerate(top3_rb, start=1) if cid in true_courses])
                idcg_rb = sum([1.0 / math.log2(rank + 1) for rank in range(1, min(3, len(true_courses)) + 1)])
                rb_ndcgs.append(dcg_rb / idcg_rb if idcg_rb > 0 else 0.0)

        conn.close()

        res = {
            'gat_precision_at_3': round(float(np.mean(gat_precisions)), 4),
            'gat_recall_at_3': round(float(np.mean(gat_recalls)), 4),
            'gat_ndcg_at_3': round(float(np.mean(gat_ndcgs)), 4),
            'rule_based_precision_at_3': round(float(np.mean(rb_precisions)), 4),
            'rule_based_recall_at_3': round(float(np.mean(rb_recalls)), 4),
            'rule_based_ndcg_at_3': round(float(np.mean(rb_ndcgs)), 4)
        }
        print(f"[GATSystem] Evaluation Results (Held-Out Test Set, Zero Leakage):")
        print(f"  GAT:        Precision@3={res['gat_precision_at_3']:.4f}, Recall@3={res['gat_recall_at_3']:.4f}, NDCG@3={res['gat_ndcg_at_3']:.4f}")
        print(f"  Rule-Based: Precision@3={res['rule_based_precision_at_3']:.4f}, Recall@3={res['rule_based_recall_at_3']:.4f}, NDCG@3={res['rule_based_ndcg_at_3']:.4f}")
        return res

    def _get_student_embedding_inductive(self, student_id):
        """
        Computes embedding for a student. If student is in the graph, uses their learned embedding.
        If new/modified, performs inductive inference by averaging GAT embeddings of their
        connected Domains, Skills, and Career Goals from SQLite.
        """
        if student_id in self.graph.student_to_idx:
            s_u = self.graph.student_offset + self.graph.student_to_idx[student_id]
            return self.cached_embeddings[s_u]

        # Inductive fallback for newly registered student
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute("SELECT interests, career_goals, programming_skills FROM preferences WHERE student_id = ?", (student_id,))
        pref = cursor.fetchone()
        conn.close()

        if not pref:
            return None

        neighbor_indices = []
        for d in self.graph.parse_json_or_csv(pref['interests']):
            if d.lower() in self.graph.domain_to_idx:
                neighbor_indices.append(self.graph.domain_offset + self.graph.domain_to_idx[d.lower()])
        for s in self.graph.parse_json_or_csv(pref['programming_skills']):
            if s.lower() in self.graph.skill_to_idx:
                neighbor_indices.append(self.graph.skill_offset + self.graph.skill_to_idx[s.lower()])
        for c in self.graph.parse_json_or_csv(pref['career_goals']):
            if c.lower() in self.graph.career_to_idx:
                neighbor_indices.append(self.graph.career_offset + self.graph.career_to_idx[c.lower()])

        if not neighbor_indices:
            return None

        emb_stack = self.cached_embeddings[neighbor_indices]
        return F.normalize(emb_stack.mean(dim=0), p=2, dim=-1)

    def predict_relevance(self, student_id, course_id):
        """
        Returns calibrated GAT relevance score in [0.0, 100.0] for (student_id, course_id).
        """
        if self.cached_embeddings is None:
            self.load_or_train()

        if course_id not in self.graph.course_to_idx:
            return None

        h_src = self._get_student_embedding_inductive(student_id)
        if h_src is None:
            return None

        c_v = self.graph.course_offset + self.graph.course_to_idx[course_id]
        h_dst = self.cached_embeddings[c_v]

        with torch.no_grad():
            prob = self.model.predict_from_vectors(h_src.unsqueeze(0), h_dst.unsqueeze(0)).item()

        return round(float(prob * 100.0), 1)

    def save_model(self):
        torch.save(self.model.state_dict(), MODEL_PATH)
        with open(STATS_PATH, 'w') as f:
            json.dump(self.stats, f, indent=2)
        print(f"[GATSystem] Model saved to {MODEL_PATH}")

    def load_or_train(self):
        if os.path.exists(MODEL_PATH) and os.path.exists(STATS_PATH):
            try:
                state_dict = torch.load(MODEL_PATH)
                saved_nodes = state_dict['node_emb.weight'].shape[0]
                if saved_nodes != self.graph.total_nodes:
                    # Smoothly transfer learned weights for overlapping entities without forcing retrain
                    current_dict = self.model.state_dict()
                    for k, v in state_dict.items():
                        if k == 'node_emb.weight':
                            min_n = min(saved_nodes, self.graph.total_nodes)
                            current_dict[k][:min_n] = v[:min_n]
                        elif k in current_dict and current_dict[k].shape == v.shape:
                            current_dict[k] = v
                    self.model.load_state_dict(current_dict)
                else:
                    self.model.load_state_dict(state_dict)

                self.model.eval()
                with open(STATS_PATH, 'r') as f:
                    self.stats = json.load(f)
                with torch.no_grad():
                    self.cached_embeddings = self.model(self.graph.static_features, self.graph.edge_index)
                print(f"[GATSystem] Loaded pretrained GAT model successfully.")
                return
            except Exception as e:
                print(f"[GATSystem] Saved model mismatch ({e}). Retraining...")

        self.train_gat(epochs=120, lr=0.01)

if __name__ == '__main__':
    # Force retrain on direct execution
    if os.path.exists(MODEL_PATH):
        os.remove(MODEL_PATH)
    system = GATSystem()
    print("Test prediction student 1 -> course 1 (AI):", system.predict_relevance(1, 1))
    print("Test prediction student 1 -> course 2 (ML):", system.predict_relevance(1, 2))
    print("Test prediction student 1 -> course 8 (IoT):", system.predict_relevance(1, 8))
    print("Stats summary:", {k: v for k, v in system.stats.items() if k != 'history_loss'})
