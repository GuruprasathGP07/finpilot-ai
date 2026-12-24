"""Stage 4 RAG evaluation: stratified dev/test split, dev threshold tuning, single test run."""

import argparse
import json
from pathlib import Path
import random
import re
from typing import Any

from rag.answer import GeminiRagLLM, answer_from_chunks, validate_citations
from rag.embedder import HuggingFaceBgeEmbedder
from rag.retriever import RetrievedChunk, retrieve_top_k
from rag.store import load_rag_config, save_rag_config

REPO_ROOT = Path(__file__).resolve().parent.parent
QUESTIONS_PATH = REPO_ROOT / "data_gen" / "output" / "gst_eval_questions.json"
SPLIT_PATH = REPO_ROOT / "eval" / "rag_split.json"
RESULTS_PATH = REPO_ROOT / "eval" / "results" / "rag_eval.json"


def create_or_load_split(
    questions_path: Path = QUESTIONS_PATH,
    split_path: Path = SPLIT_PATH,
    seed: int = 42,
    dev_size: int = 20,
) -> dict[str, Any]:
    """Create a deterministic stratified 20-dev / 30-test split and save to eval/rag_split.json."""
    if split_path.exists():
        return json.loads(split_path.read_text(encoding="utf-8"))

    questions = json.loads(questions_path.read_text(encoding="utf-8"))
    ans = [q["question_id"] for q in questions if q["answerable"]]
    unans = [q["question_id"] for q in questions if not q["answerable"]]

    rng = random.Random(seed)
    rng.shuffle(ans)
    rng.shuffle(unans)

    # 40 answerable + 10 unanswerable -> proportional 20 dev (16 ans + 4 unans), 30 test (24 + 6)
    dev_unans_n = round(len(unans) * (dev_size / len(questions)))
    dev_ans_n = dev_size - dev_unans_n

    dev_ids = sorted(ans[:dev_ans_n] + unans[:dev_unans_n])
    test_ids = sorted(ans[dev_ans_n:] + unans[dev_unans_n:])

    split = {
        "seed": seed,
        "dev_ids": dev_ids,
        "test_ids": test_ids,
        "counts": {
            "dev_total": len(dev_ids),
            "dev_answerable": dev_ans_n,
            "dev_unanswerable": dev_unans_n,
            "test_total": len(test_ids),
            "test_answerable": len(ans) - dev_ans_n,
            "test_unanswerable": len(unans) - dev_unans_n,
        },
    }
    split_path.parent.mkdir(parents=True, exist_ok=True)
    split_path.write_text(json.dumps(split, indent=2) + "\n", encoding="utf-8")
    return split


def _chunk_matches_expected_source(chunk: RetrievedChunk, expected_source: str) -> bool:
    """Match frozen expected_source labels (e.g. CGST_Act_2017_Sec_16_2.md) to retrieved chunks."""
    doc_lower = chunk.document.lower()
    sec_lower = chunk.section.lower()
    txt_lower = chunk.text.lower()
    src = expected_source.replace(".md", "")

    m_cgst_act = re.match(r"^CGST_Act_2017_Sec_(\d+)", src)
    if m_cgst_act:
        sec_num = m_cgst_act.group(1)
        if "cgst_act" not in doc_lower:
            return False
        return (
            f"section {sec_num}" in sec_lower
            or re.search(rf"\b{sec_num}\.\s*[a-z]", txt_lower) is not None
            or f"section {sec_num}" in txt_lower
        )

    m_cgst_rule = re.match(r"^CGST_Rules_2017_Rule_(\d+)", src)
    if m_cgst_rule:
        rule_num = m_cgst_rule.group(1)
        if "cgst_rules" not in doc_lower:
            return False
        return (
            f"rule {rule_num}" in sec_lower
            or re.search(rf"\b{rule_num}\.\s*[a-z]", txt_lower) is not None
            or f"rule {rule_num}" in txt_lower
        )

    m_igst = re.match(r"^IGST_Act_2017_Sec_(\d+)", src)
    if m_igst:
        sec_num = m_igst.group(1)
        if "igst_act" not in doc_lower:
            return False
        return (
            f"section {sec_num}" in sec_lower
            or re.search(rf"\b{sec_num}\.\s*[a-z]", txt_lower) is not None
            or f"section {sec_num}" in txt_lower
        )

    if src == "GST_Council_Basics_Guide":
        return "gst_an_update" in doc_lower or "gst_council" in doc_lower

    # Exact stem match for standalone notifications/circulars/FAQs/checklists
    return src.lower() in doc_lower


def _has_retrieval_hit(chunks: list[RetrievedChunk], expected_sources: list[str]) -> bool:
    if not expected_sources:
        return False
    for ch in chunks:
        for exp in expected_sources:
            if _chunk_matches_expected_source(ch, exp):
                return True
    return False


def tune_threshold_on_dev(
    dev_records: list[dict[str, Any]],
) -> tuple[float, dict[str, Any]]:
    """Select cosine distance threshold on dev split ONLY to separate answerable vs unanswerable."""
    distances = sorted({round(r["best_distance"], 4) for r in dev_records if r["best_distance"] is not None})
    candidates: list[float] = []
    for i in range(len(distances) - 1):
        candidates.append(round((distances[i] + distances[i + 1]) / 2.0, 4))
    if distances:
        candidates.extend([round(distances[0] - 0.01, 4), round(distances[-1] + 0.01, 4)])
    if not candidates:
        candidates = [0.45]

    best_thr = 0.45
    best_score = (-1.0, -1.0, -1.0)
    best_stats: dict[str, Any] = {}

    for thr in candidates:
        tp_refuse = sum(
            1 for r in dev_records if (not r["answerable"]) and r["best_distance"] > thr
        )
        fn_refuse = sum(
            1 for r in dev_records if (not r["answerable"]) and r["best_distance"] <= thr
        )
        tn_answer = sum(
            1 for r in dev_records if r["answerable"] and r["best_distance"] <= thr
        )
        fp_refuse = sum(
            1 for r in dev_records if r["answerable"] and r["best_distance"] > thr
        )
        total_acc = (tp_refuse + tn_answer) / max(1, len(dev_records))
        unans_rec = tp_refuse / max(1, tp_refuse + fn_refuse)
        ans_rec = tn_answer / max(1, tn_answer + fp_refuse)
        balanced = (unans_rec + ans_rec) / 2.0
        score = (round(balanced, 6), round(total_acc, 6), round(unans_rec, 6))
        if score > best_score:
            best_score = score
            best_thr = thr
            best_stats = {
                "threshold": thr,
                "dev_balanced_accuracy": round(balanced, 4),
                "dev_accuracy": round(total_acc, 4),
                "dev_correct_refusals": tp_refuse,
                "dev_total_unanswerable": tp_refuse + fn_refuse,
                "dev_wrong_refusals": fp_refuse,
                "dev_total_answerable": tn_answer + fp_refuse,
            }

    return best_thr, best_stats


def run_evaluation(max_gemini_calls: int = 100) -> dict[str, Any]:
    """Tune threshold on dev split, persist to rag/config.json, and evaluate test split once."""
    cfg = load_rag_config()
    split = create_or_load_split()
    all_questions = json.loads(QUESTIONS_PATH.read_text(encoding="utf-8"))
    by_id = {q["question_id"]: q for q in all_questions}

    embedder = HuggingFaceBgeEmbedder(
        model_name=str(cfg.get("embedding_model", "BAAI/bge-small-en-v1.5"))
    )
    top_k = int(cfg.get("top_k", 4))

    # 1. Dev split retrieval only (0 Gemini calls) to select distance_threshold
    dev_records: list[dict[str, Any]] = []
    for qid in split["dev_ids"]:
        q = by_id[qid]
        chunks = retrieve_top_k(q["question"], embedder=embedder, k=top_k)
        dev_records.append(
            {
                "question_id": qid,
                "answerable": q["answerable"],
                "best_distance": chunks[0].distance if chunks else 1.0,
                "retrieval_hit": _has_retrieval_hit(chunks, q["expected_sources"]),
            }
        )

    chosen_threshold, dev_stats = tune_threshold_on_dev(dev_records)
    cfg["distance_threshold"] = chosen_threshold
    save_rag_config(cfg)

    # 2. Test split run ONCE (capped at max_gemini_calls)
    llm = GeminiRagLLM()
    gemini_calls = 0
    test_details: list[dict[str, Any]] = []
    misses: list[dict[str, Any]] = []

    ans_total = 0
    unans_total = 0
    retrieval_hits = 0
    correct_refusals = 0
    wrong_refusals = 0
    answered_count = 0
    valid_citations_count = 0

    for qid in split["test_ids"]:
        q = by_id[qid]
        chunks = retrieve_top_k(q["question"], embedder=embedder, k=top_k)
        hit = _has_retrieval_hit(chunks, q["expected_sources"]) if q["answerable"] else None

        if gemini_calls >= max_gemini_calls:
            raise RuntimeError(f"Exceeded max Gemini call budget ({max_gemini_calls}).")

        res = answer_from_chunks(
            question=q["question"],
            chunks=chunks,
            llm=llm,
            threshold=chosen_threshold,
        )
        if not res["from_cache"] and res["reason"] != "below_threshold":
            gemini_calls += 1

        citation_valid: bool | None = None
        if not res["refused"]:
            answered_count += 1
            ok_cite, _ = validate_citations(res["answer"], chunks)
            citation_valid = ok_cite and len(res["citations"]) > 0
            if citation_valid:
                valid_citations_count += 1

        if q["answerable"]:
            ans_total += 1
            if hit:
                retrieval_hits += 1
            if res["refused"]:
                wrong_refusals += 1
            if (not hit) or res["refused"]:
                misses.append(
                    {
                        "question_id": qid,
                        "question": q["question"],
                        "answerable": True,
                        "expected_sources": q["expected_sources"],
                        "retrieved_sources": [
                            f"{c.document} ({c.section}, p.{c.page}, d={c.distance:.4f})"
                            for c in chunks
                        ],
                        "retrieval_hit": hit,
                        "refused": res["refused"],
                        "reason": res["reason"],
                    }
                )
        else:
            unans_total += 1
            if res["refused"]:
                correct_refusals += 1
            else:
                misses.append(
                    {
                        "question_id": qid,
                        "question": q["question"],
                        "answerable": False,
                        "expected_sources": [],
                        "retrieved_sources": [
                            f"{c.document} ({c.section}, p.{c.page}, d={c.distance:.4f})"
                            for c in chunks
                        ],
                        "retrieval_hit": None,
                        "refused": False,
                        "reason": "missed_refusal_on_unanswerable",
                    }
                )

        test_details.append(
            {
                "question_id": qid,
                "answerable": q["answerable"],
                "best_distance": round(chunks[0].distance, 4) if chunks else None,
                "retrieval_hit": hit,
                "refused": res["refused"],
                "reason": res["reason"],
                "citation_valid": citation_valid,
                "citations_count": len(res["citations"]),
                "from_cache": res["from_cache"],
            }
        )

    report = {
        "embedding_model": embedder.model_name,
        "llm_model": llm.model_name,
        "chosen_threshold": chosen_threshold,
        "dev_tuning": dev_stats,
        "gemini_live_calls": gemini_calls,
        "test_metrics": {
            "test_total": len(split["test_ids"]),
            "answerable_total": ans_total,
            "unanswerable_total": unans_total,
            "retrieval_hits": retrieval_hits,
            "retrieval_hit_rate": round(retrieval_hits / max(1, ans_total), 4),
            "correct_refusals_on_unanswerable": correct_refusals,
            "correct_refusal_rate": round(correct_refusals / max(1, unans_total), 4),
            "wrong_refusals_on_answerable": wrong_refusals,
            "wrong_refusal_rate": round(wrong_refusals / max(1, ans_total), 4),
            "non_refused_answers": answered_count,
            "valid_citations": valid_citations_count,
            "citation_validity_rate": round(
                valid_citations_count / max(1, answered_count), 4
            ),
        },
        "misses": misses,
        "details": test_details,
    }

    RESULTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    RESULTS_PATH.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate Stage 4 RAG pipeline.")
    parser.add_argument("--max-gemini-calls", type=int, default=100)
    args = parser.parse_args()

    report = run_evaluation(max_gemini_calls=args.max_gemini_calls)
    tm = report["test_metrics"]
    print(f"Chosen threshold (dev only): {report['chosen_threshold']}")
    print(f"Dev tuning: {json.dumps(report['dev_tuning'])}")
    print(f"Gemini live calls used: {report['gemini_live_calls']}")
    print(
        f"Test retrieval hit rate: {tm['retrieval_hits']}/{tm['answerable_total']} "
        f"({tm['retrieval_hit_rate']*100:.1f}%)"
    )
    print(
        f"Correct refusals (unanswerable): {tm['correct_refusals_on_unanswerable']}/{tm['unanswerable_total']} "
        f"({tm['correct_refusal_rate']*100:.1f}%)"
    )
    print(
        f"Wrong refusals (answerable): {tm['wrong_refusals_on_answerable']}/{tm['answerable_total']} "
        f"({tm['wrong_refusal_rate']*100:.1f}%)"
    )
    print(
        f"Citation validity rate: {tm['valid_citations']}/{tm['non_refused_answers']} "
        f"({tm['citation_validity_rate']*100:.1f}%)"
    )
    print(f"Misses ({len(report['misses'])}):")
    for m in report["misses"]:
        print(
            f"  {m['question_id']} ans={m['answerable']} hit={m['retrieval_hit']} "
            f"refused={m['refused']} reason={m['reason']} expected={m['expected_sources']}"
        )


if __name__ == "__main__":
    main()
