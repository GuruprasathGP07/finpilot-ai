"""Evaluate Stage 6 LangGraph router accuracy and confusion matrix (max 40 Gemini calls)."""

import argparse
import json
from pathlib import Path
from typing import Any

from agents.nodes import GeminiAgentLLM

REPO_ROOT = Path(__file__).resolve().parent.parent
QUESTIONS_PATH = REPO_ROOT / "eval" / "routing_questions.json"
RESULTS_PATH = REPO_ROOT / "eval" / "results" / "routing_eval.json"
ROUTES = ("data", "problems", "gst", "unclear")


def run_routing_eval(
    questions_path: Path = QUESTIONS_PATH,
    results_path: Path = RESULTS_PATH,
    max_gemini_calls: int = 40,
) -> dict[str, Any]:
    """Run router evaluation over 20 hand-labelled questions and save accuracy + confusion table."""
    questions = json.loads(questions_path.read_text(encoding="utf-8"))
    if len(questions) > max_gemini_calls:
        raise RuntimeError(
            f"Question count ({len(questions)}) exceeds max Gemini call budget ({max_gemini_calls})."
        )

    llm = GeminiAgentLLM()
    confusion: dict[str, dict[str, int]] = {
        exp: {pred: 0 for pred in ROUTES} for exp in ROUTES
    }
    details: list[dict[str, Any]] = []
    correct = 0

    for item in questions:
        decision = llm.route_question(item["question"])
        exp = item["expected_route"]
        pred = decision.route
        confusion[exp][pred] += 1
        is_ok = exp == pred
        if is_ok:
            correct += 1
        details.append(
            {
                "id": item["id"],
                "question": item["question"],
                "expected_route": exp,
                "predicted_route": pred,
                "supplier_name": decision.supplier_name,
                "correct": is_ok,
            }
        )

    total = len(questions)
    accuracy = round(correct / max(1, total), 4)
    report: dict[str, Any] = {
        "model": llm.model_name,
        "total": total,
        "correct": correct,
        "accuracy": accuracy,
        "routes": list(ROUTES),
        "confusion_matrix": confusion,
        "details": details,
    }
    results_path.parent.mkdir(parents=True, exist_ok=True)
    results_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate Stage 6 router accuracy.")
    parser.add_argument("--max-gemini-calls", type=int, default=40)
    args = parser.parse_args()

    report = run_routing_eval(max_gemini_calls=args.max_gemini_calls)
    print(f"Router accuracy: {report['correct']}/{report['total']} ({report['accuracy']*100:.1f}%)")
    print("\nConfusion Matrix (rows=expected, cols=predicted):")
    label = "expected/pred"
    header = f"{label:<14}" + "".join(f"{r:>10}" for r in ROUTES)
    print(header)
    print("-" * len(header))
    for exp in ROUTES:
        row = f"{exp:<14}" + "".join(f"{report['confusion_matrix'][exp][p]:>10d}" for p in ROUTES)
        print(row)


if __name__ == "__main__":
    main()
