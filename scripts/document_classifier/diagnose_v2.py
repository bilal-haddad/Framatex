"""Replay the frozen V2 model and identify the causes of abstention."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

import joblib
import numpy as np

from benchmark import REVIEW, report, rule


def load(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def diagnose(model, threshold, rows):
    vectorizers = model.steps[0][1].transformer_list
    texts = [row["text"] for row in rows]
    probabilities = model.predict_proba(texts)
    recognized = {
        name: vectorizer.transform(texts).getnnz(axis=1)
        for name, vectorizer in vectorizers
    }
    for i, (row, p) in enumerate(zip(rows, probabilities)):
        first, second = np.argsort(-p, kind="stable")[:2]
        best = str(model.classes_[first])
        score = float(p[first])
        final = best if score >= threshold else REVIEW
        reason = ("explicit_review" if best == REVIEW else
                  "below_threshold" if final == REVIEW else
                  "wrong_type" if final != row["label"] else "accepted")
        yield {
            "doc_id": row["doc_id"], "expected": row["label"], "rules": rule(row["text"]),
            "best": best, "best_score": score, "second": str(model.classes_[second]),
            "second_score": float(p[second]), "margin": score - float(p[second]),
            "final": final, "reason": reason, "has_text": bool(row["text"].strip()),
            "characters": len(row["text"]), "language": row["language"], "format": row["format"],
            "ocr_engine": row.get("ocr_engine", "tesseract" if row["format"] == "ocr" else None),
            "recognized_features": {name: int(count[i]) for name, count in recognized.items()},
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("v2", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    artifact = args.v2 / "pilot/tfidf-train400.joblib"
    model, threshold = joblib.load(artifact)
    if not np.isclose(threshold, .58):
        raise ValueError(f"Unexpected V2 threshold: {threshold}")
    caps = Counter()
    pilot = []
    for row in load(args.v2 / "pilot/corpus.jsonl"):
        key = row["label"], row["language"]
        if row["lot"] == "test" and caps[key] < 100:
            pilot.append(row)
            caps[key] += 1
    pair = load(args.v2 / "frama-euro-paired.jsonl")
    panels = {
        "pilot": pilot,
        "euro_native": load(args.v2 / "frama-euro-external.jsonl"),
        "euro_paired_native": [r for r in pair if r["format"] == "native_text"],
        "euro_paired_ocr": [r for r in pair if r["format"] == "ocr"],
        "cloud_ocr": load(args.v2 / "frama-cloud-prefix.jsonl"),
    }
    summary = {"model_sha256": hashlib.sha256(artifact.read_bytes()).hexdigest(),
               "threshold": float(threshold), "panels": {}}
    for name, rows in panels.items():
        details = list(diagnose(model, threshold, rows))
        with (args.output / f"{name}.jsonl").open("w") as output:
            for item in details:
                output.write(json.dumps(item, ensure_ascii=False) + "\n")
        results = {k: report(rows, [d[k] for d in details]) for k in ("rules", "best", "final")}
        summary["panels"][name] = {
            "results": results, "reasons": dict(Counter(d["reason"] for d in details)),
            "top_types": dict(Counter(d["best"] for d in details)),
            "invoice_proposed": sum(d["final"] == "Facture" for d in details),
            "median_score": float(np.median([d["best_score"] for d in details])),
            "median_features": {k: float(np.median([d["recognized_features"][k] for d in details]))
                                for k in details[0]["recognized_features"]},
        }
    reference = json.loads((args.v2 / "pilot/benchmark-tfidf-train400.json").read_text())
    actual = summary["panels"]["pilot"]["results"]["final"]
    expected = reference["models"]["tfidf"]["all"]
    if actual != expected:
        raise ValueError("Pilot replay differs from V2 benchmark")
    (args.output / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main()
