"""Measures the agents on labelled FICTIONAL requests. Compares the first answer with the reviewed one.
Run: python evaluate.py 5     (each request uses 4 or 5 model calls)"""
import json
import sys
from pathlib import Path

import llm
import workflow


def score(found, expected):
    correct = len(set(found) & set(expected))
    return correct / len(expected), correct / len(found) if found else 0


if __name__ == "__main__":
    if not llm.has_key():
        sys.exit("Set GEMINI_API_KEY or OPENROUTER_API_KEY first.")
    cases = json.loads(Path("cases.json").read_text(encoding="utf-8"))[:int(sys.argv[1]) if len(sys.argv) > 1 else 5]
    first, final = [], []
    for request, expected in cases:
        result = workflow.analyze(request)
        if result["status"] != "waiting_approval":
            print("Skipped:", request, "-", result["message"])
            continue
        first.append(score(result["first_pass"], expected))
        final.append(score(list(result["impacts"]), expected))
    for name, scores in [("Before review", first), ("After review", final)]:
        if scores:
            recall, precision = (sum(column) / len(scores) for column in zip(*scores))
            print(f"{name:14} recall {recall:.0%}  precision {precision:.0%}  ({len(scores)} requests)")
