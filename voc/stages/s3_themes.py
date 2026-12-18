"""Stage 3 — Theme clustering (BERTopic) + theme naming (local LLM).

Clustering is done by code, not the LLM: each pain point's normalized English
`issue` is embedded with multilingual-e5-small and grouped by BERTopic
(UMAP -> HDBSCAN). HDBSCAN outliers are then reassigned to their nearest theme
by embedding similarity, so every pain point lands in exactly one theme and
stage 4's counts cover all of them.

The LLM only NAMES each cluster from its most central members, returning the
ThemeName contract. It never sees counts and is told not to produce any (I1).
It sees only stage-2 `issue` strings, which were written from redacted text,
so the summary is safe to send to the cloud stages (I4).

Model lifecycle (I6): the orchestrator loads the embedder for this stage; after
clustering we swap to the Ollama LLM for naming, which unloads the embedder.
"""
from __future__ import annotations

import os
import sqlite3
from collections import Counter

from .. import config, db, domains, llm, models
from ..schemas import SameProblem, ThemeName

STAGE = "s3_themes"
DEPS = ["s2_extract"]
NEEDS_MODEL = models.EMBEDDER

# Clustering parameters. All are part of the cache key: change one → re-run.
MIN_CLUSTER_SIZE = int(os.environ.get("VOC_S3_MIN_CLUSTER", "5"))
UMAP_NEIGHBORS = 10
UMAP_COMPONENTS = 5
SEED = 42
N_REPRESENTATIVES = 8   # members shown to the LLM per theme
N_KEYWORDS = 6
# Two-level themes (D-102): first group pain points by their failure mode
# (stage-2 feature_area = the case study's failure modes + additions), then
# cluster WITHIN each failure mode. Every theme then belongs to exactly one
# failure mode. A failure mode with fewer than MIN_GROUP_TO_SPLIT pain points
# stays one theme (UMAP/HDBSCAN are unreliable on tiny groups).
BY_AREA = os.environ.get("VOC_S3_BY_AREA", "1") == "1"
MIN_GROUP_TO_SPLIT = int(os.environ.get("VOC_S3_MIN_SPLIT", "15"))
SELECTION = os.environ.get("VOC_S3_SELECTION", "leaf")  # HDBSCAN selection; leaf: no giant blob (D-115)
# Merge same-problem themes (D-109): HDBSCAN can split one problem into several
# clusters that get near-identical names ("Section 75 claim declined" /
# "Section 75 claim rejections"). After naming, the local LLM groups theme
# NAMES within one failure mode that describe the same problem; code validates
# the groups, merges the members and names the merged theme again. The LLM
# never sees or produces counts (I1). If the call fails, nothing is merged.
MERGE = os.environ.get("VOC_S3_MERGE", "1") == "1"
MERGE_METHOD = "pairwise-complete+same-name-v1"   # bump when the merge logic changes (I5)

_PARAMS = (MIN_CLUSTER_SIZE, UMAP_NEIGHBORS, UMAP_COMPONENTS, SEED, N_REPRESENTATIVES,
           BY_AREA, MIN_GROUP_TO_SPLIT, MERGE, MERGE_METHOD, SELECTION)


def _prompt() -> tuple[str, str]:
    template = domains.prompt(domains.active(), "s3_name.md")
    return template, db.content_hash(template, _merge_prompt() or "")[:12]


def _merge_prompt() -> str | None:
    """The pack's s3_merge.md, or None (packs without it never merge)."""
    try:
        return domains.prompt(domains.active(), "s3_merge.md")
    except FileNotFoundError:
        return None


def _rows(conn: sqlite3.Connection):
    return conn.execute(
        "SELECT id, issue, feature_area FROM pain_points ORDER BY id"
    ).fetchall()


def input_hash(conn: sqlite3.Connection) -> str:
    body = db.digest_rows((r["id"], r["issue"]) for r in _rows(conn))
    return db.content_hash(body, _prompt()[1], config.EMBED_MODEL,
                           llm.LOCAL_MODEL, *_PARAMS)


def run(conn: sqlite3.Connection) -> dict:
    rows = _rows(conn)
    template, _ = _prompt()
    # Stage 4's tables reference themes, so clear them with them.
    conn.execute("DELETE FROM theme_evidence")
    conn.execute("DELETE FROM theme_breakdown")
    db.invalidate(conn, "s4_evidence")
    conn.execute("DELETE FROM theme_members")
    conn.execute("DELETE FROM themes")
    if not rows:
        conn.commit()
        return {"pain_points": 0, "themes": 0}

    ids = [r["id"] for r in rows]
    issues = [r["issue"] for r in rows]
    areas = [r["feature_area"] for r in rows]

    # --- 1. embed (embedder is resident: the orchestrator ensured it) --------
    embedder = models.ensure(models.EMBEDDER)
    # e5 models expect a task prefix; "query: " is the one for symmetric tasks.
    emb = embedder.encode([f"query: {t}" for t in issues], batch_size=32,
                          normalize_embeddings=True, show_progress_bar=False)

    # --- 2. cluster (within each failure mode when BY_AREA) -------------------
    topics, keywords, n_outliers = cluster_by_area(issues, emb, areas)

    # --- 3. name each cluster (swap embedder -> LLM, I6) ---------------------
    models.ensure(llm.LOCAL_MODEL)
    by_topic: dict[tuple, list[int]] = {}
    for i, t in enumerate(topics):
        by_topic.setdefault(t, []).append(i)

    def name(idx: list[int], kw: list[str]) -> tuple[str, str | None, bool]:
        """(label, summary, ok) for a group of pain points."""
        reps = _representatives(idx, emb, issues)
        area_counts = Counter(areas[i] for i in idx)
        prompt = (template
                  .replace("{areas}", ", ".join(a for a, _ in area_counts.most_common()))
                  .replace("{keywords}", ", ".join(kw) or "(none)")
                  .replace("{issues}", "\n".join(f"- {r}" for r in reps)))
        try:
            n = llm.complete(prompt, ThemeName, route="local")
            return n.label.strip(), n.summary.strip(), True
        except llm.LLMError as exc:
            # Per-item failure: keep the theme (its members are real), fall back
            # to a keyword label, and dead-letter the naming call for review.
            db.dead_letter(conn, stage=STAGE, item_id="th_" + db.content_hash(
                *sorted(ids[i] for i in idx))[:10], payload="\n".join(reps)[:500],
                error=str(exc))
            return (" / ".join(kw[:3]) or reps[0])[:60], None, False

    n_name_fail = n_named = 0
    themes: list[dict] = []
    # Largest first so theme order in the DB is meaningful when browsing.
    for topic, idx in sorted(by_topic.items(), key=lambda kv: (-len(kv[1]), str(kv[0]))):
        kw = keywords.get(topic, [])[:N_KEYWORDS]
        label, summary, ok = name(idx, kw)
        n_named += 1
        n_name_fail += not ok
        themes.append({"area": topic[0], "idx": idx, "kw": kw,
                       "label": label, "summary": summary})

    # --- 4. merge same-problem themes within each failure mode (D-109) -------
    n_merged = n_merge_fail = 0
    merge_tpl = _merge_prompt() if MERGE else None
    if merge_tpl:
        out: list[dict] = []
        for area in sorted({t["area"] for t in themes}, key=str):
            group = [t for t in themes if t["area"] == area]
            if len(group) < 2:
                out += group
                continue
            # Pairwise yes/no (easier for a small model than grouping a list);
            # a merge needs a "same" for EVERY pair in the group (complete linkage).
            same: set[tuple[int, int]] = set()
            for a in range(1, len(group) + 1):
                for b in range(a + 1, len(group) + 1):
                    ta, tb = group[a - 1], group[b - 1]
                    if _label_key(ta["label"]) == _label_key(tb["label"]):
                        same.add((a, b))      # identical names: no model call
                        continue
                    prompt = (merge_tpl.replace("{area}", str(area))
                              .replace("{label_a}", ta["label"]).replace("{label_b}", tb["label"])
                              .replace("{issues_a}", "\n".join(f"- {r}" for r in
                                       _representatives(ta["idx"], emb, issues)[:4]))
                              .replace("{issues_b}", "\n".join(f"- {r}" for r in
                                       _representatives(tb["idx"], emb, issues)[:4])))
                    try:
                        if llm.complete(prompt, SameProblem, route="local").same:
                            same.add((a, b))
                    except llm.LLMError as exc:
                        n_merge_fail += 1     # unanswered pair = not merged
                        db.dead_letter(conn, stage=STAGE, item_id=f"merge:{area}:{a}-{b}",
                                       payload=f"{ta['label']} | {tb['label']}", error=str(exc))
            merge_sets = _complete_groups(same, len(group))
            used = {k for g in merge_sets for k in g}
            out += [t for k, t in enumerate(group, 1) if k not in used]
            for g in merge_sets:
                parts = [group[k - 1] for k in g]
                idx = sorted(i for t in parts for i in t["idx"])
                kw = list(dict.fromkeys(w for t in parts for w in t["kw"]))[:N_KEYWORDS]
                label, summary, ok = name(idx, kw)
                n_named += 1
                n_name_fail += not ok
                n_merged += len(g) - 1
                out.append({"area": area, "idx": idx, "kw": kw,
                            "label": label, "summary": summary})
        themes = sorted(out, key=lambda t: (-len(t["idx"]), str(t["area"])))

    for t in themes:
        member_ids = sorted(ids[i] for i in t["idx"])
        theme_id = "th_" + db.content_hash(*member_ids)[:10]
        conn.execute("INSERT INTO themes (id, label, summary) VALUES (?,?,?)",
                     (theme_id, t["label"], t["summary"]))
        conn.executemany(
            "INSERT INTO theme_members (theme_id, pain_point_id) VALUES (?,?)",
            [(theme_id, pid) for pid in member_ids],
        )

    conn.commit()
    return {
        "attempted": n_named,             # naming calls (for the failure rate)
        "failed": n_name_fail,            # these got a keyword label instead
        "pain_points": len(rows),
        "clusters": len(by_topic),
        "themes": len(themes),
        "merged_away": n_merged,          # clusters folded into another (D-109)
        "merge_failed": n_merge_fail,     # pair checks that failed (left unmerged)
        "outliers_reassigned": n_outliers,
    }


def cluster_by_area(docs: list[str], emb, areas: list[str] | None):
    """Level 1 = failure mode, level 2 = BERTopic within it. Returns topics as
    (area, n) keys, keywords per key, and the number of reassigned outliers.
    With BY_AREA off (or no areas), clusters everything together."""
    if not BY_AREA or areas is None:
        topics, kw, n_out = _cluster(docs, emb)
        return ([("all", int(t)) for t in topics],
                {("all", int(t)): v for t, v in kw.items()}, n_out)
    topics: list = [None] * len(docs)
    keywords: dict = {}
    n_out = 0
    for area in sorted(set(areas)):
        idx = [i for i, a in enumerate(areas) if a == area]
        if len(idx) < MIN_GROUP_TO_SPLIT:
            for i in idx:
                topics[i] = (area, 0)
            keywords[(area, 0)] = []
            continue
        sub, kw, n = _cluster([docs[i] for i in idx], emb[idx])
        n_out += n
        for i, t in zip(idx, sub):
            topics[i] = (area, int(t))     # numpy ints -> int, so keys compare as text too
        keywords.update({(area, int(t)): v for t, v in kw.items()})
    return topics, keywords, n_out


def _cluster(docs: list[str], emb):
    """BERTopic over precomputed embeddings. Returns (topic per doc,
    {topic: keywords}, number of HDBSCAN outliers that were reassigned)."""
    from bertopic import BERTopic
    from hdbscan import HDBSCAN
    from umap import UMAP

    umap_model = UMAP(n_neighbors=UMAP_NEIGHBORS, n_components=UMAP_COMPONENTS,
                      min_dist=0.0, metric="cosine", random_state=SEED)
    hdbscan_model = HDBSCAN(min_cluster_size=MIN_CLUSTER_SIZE, metric="euclidean",
                            cluster_selection_method=SELECTION, prediction_data=True)
    topic_model = BERTopic(umap_model=umap_model, hdbscan_model=hdbscan_model,
                           calculate_probabilities=False, verbose=False)
    topics, _ = topic_model.fit_transform(docs, embeddings=emb)

    n_outliers = sum(1 for t in topics if t == -1)
    if n_outliers and n_outliers < len(topics):
        topics = topic_model.reduce_outliers(docs, topics, strategy="embeddings",
                                             embeddings=emb)
        topic_model.update_topics(docs, topics=topics)
    elif n_outliers == len(topics):
        # Too little data for HDBSCAN to find any cluster: one catch-all theme.
        topics = [0] * len(docs)
        n_outliers = 0

    keywords = {}
    for t in set(topics):
        words = topic_model.get_topic(t) or []
        keywords[t] = [w for w, _ in words if w]
    return list(topics), keywords, n_outliers


def _representatives(idx: list[int], emb, issues: list[str]) -> list[str]:
    """The members closest to the cluster centroid, deduplicated by text."""
    import numpy as np

    vecs = emb[idx]
    centroid = vecs.mean(axis=0)
    order = np.argsort(-(vecs @ centroid))
    reps: list[str] = []
    seen: set[str] = set()
    for j in order:
        text = issues[idx[j]]
        key = text.casefold()
        if key not in seen:
            seen.add(key)
            reps.append(text)
        if len(reps) == N_REPRESENTATIVES:
            break
    return reps


def _complete_groups(same: set[tuple[int, int]], n: int) -> list[list[int]]:
    """Groups (1-based, >= 2 members) in which EVERY pair was judged the same.
    Greedy: grow each group from the lowest free number; chains are never
    followed (A~B and B~C do not merge A with C unless A~C too)."""
    def ok(x: int, y: int) -> bool:
        return (min(x, y), max(x, y)) in same
    used: set[int] = set()
    out = []
    for a in range(1, n + 1):
        if a in used:
            continue
        g = [a]
        for b in range(a + 1, n + 1):
            if b not in used and all(ok(b, m) for m in g):
                g.append(b)
        if len(g) >= 2:
            used.update(g)
            out.append(g)
    return out


def _label_key(label: str) -> tuple[str, ...]:
    """A theme name reduced for equality: case, punctuation and plural -s ignored."""
    import re
    words = re.findall(r"[a-z0-9]+", label.casefold())
    return tuple(w[:-1] if len(w) > 3 and w.endswith("s") else w for w in words)
