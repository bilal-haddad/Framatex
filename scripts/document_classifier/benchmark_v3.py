"""Compare V3 variants on fixed panels, using calibration labels for choices."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

import joblib
import numpy as np

from augmentation import training_examples
from benchmark import FOLDERS, REVIEW, calibrate, folder_metrics, predictions, preview, report, rule, tfidf
from diagnose_v2 import load


def cap(rows, limit):
    counts = Counter()
    for row in rows:
        key = row["label"], row["language"], row["source"]
        if counts[key] < limit:
            counts[key] += 1
            yield row


def classify(model, texts, threshold, thresholds=None):
    probabilities = model.predict_proba(texts)
    if thresholds is None:
        return predictions(model.classes_, probabilities, threshold)
    best = model.classes_[probabilities.argmax(axis=1)]
    return [label if score >= thresholds.get(label, threshold) else REVIEW
            for label, score in zip(best, probabilities.max(axis=1))]


def per_type_thresholds(model, probabilities, gold, global_threshold):
    best = model.classes_[probabilities.argmax(axis=1)]
    thresholds = {}
    for label in FOLDERS:
        mask = np.flatnonzero(best == label)
        if len(mask) < 30 or gold.count(label) < 30:
            continue
        options = []
        for threshold in np.linspace(.35, .99, 65):
            accepted = [i for i in mask if probabilities[i].max() >= threshold]
            actual = [gold[i] for i in accepted]
            metrics = folder_metrics(actual, [label] * len(actual))
            if len(accepted) >= 30 and (metrics["alert_precision"] or 0) >= .95:
                options.append((metrics["justified"], -metrics["false_alert"], float(threshold)))
        thresholds[label] = max(options)[2] if options else global_threshold
    return thresholds


def combine(predicted, rules, fallback):
    outcomes = []
    for learned, heuristic in zip(predicted, rules):
        pf, rf = FOLDERS.get(learned), FOLDERS.get(heuristic)
        if pf and rf and pf != rf:
            outcomes.append(REVIEW)
        elif learned == REVIEW and heuristic in fallback:
            outcomes.append(heuristic)
        else:
            outcomes.append(learned)
    return outcomes


def validate_panel(rows):
    for field in ("group", "text_sha256"):
        lots = {}
        for row in rows:
            if lots.setdefault(row[field], row["lot"]) != row["lot"]:
                raise ValueError(f"Cross-lot overlap: {field}")


def fit(args):
    rows = load(args.corpus / "corpus.jsonl")
    validate_panel(rows)
    panels = {lot: list(cap([r for r in rows if r["lot"] == lot], args.eval_cap))
              for lot in ("calibration", "test")}
    if args.external:
        panels["external"] = [r for path in args.external for r in load(path)]
    train = [r for r in rows if r["lot"] == "train"]
    cal = panels["calibration"]
    labels = [r["label"] for r in cal]
    args.output.mkdir(parents=True, exist_ok=True)
    results = {"counts": {"train": len(train), **{k: len(v) for k, v in panels.items()}}, "models": {}}
    texts = {lot: [r["text"] for r in values] for lot, values in panels.items()}
    # Save the evaluation identity before fitting. The calibration lot alone selects thresholds.
    results["panel_sha256"] = {
        lot: hashlib.sha256(json.dumps([(r["source"], r["doc_id"], r["format"], r["text_sha256"]) for r in values])
                            .encode()).hexdigest() for lot, values in panels.items()
    }
    rules = {lot: [rule(body) for body in values] for lot, values in texts.items()}
    decisions = {"rules": rules}
    v2, old_threshold = joblib.load(args.v2 / "pilot/tfidf-train400.joblib")
    decisions["v2"] = {lot: classify(v2, values, old_threshold) for lot, values in texts.items()}
    for variant in ("expanded", "balanced", "augmented"):
        records = train + list(training_examples(20)) if variant == "augmented" else train
        model = tfidf()
        gold = [r["label"] for r in records]
        weights = {}
        if variant != "expanded":
            counts = Counter((r["label"], r["language"]) for r in records)
            average = len(records) / len(counts)
            weights["logisticregression__sample_weight"] = [
                min(4, max(.25, average / counts[r["label"], r["language"]])) for r in records
            ]
        model.fit([r["text"] for r in records], gold, **weights)
        print(f"Fitted {variant} with {len(records)} rows", flush=True)
        probabilities = model.predict_proba(texts["calibration"])
        threshold = calibrate(labels, model.classes_, probabilities)
        variants = {"": (.58, None), "-global": (threshold, None)}
        if variant == "balanced":
            variants["-class"] = (threshold, per_type_thresholds(model, probabilities, labels, threshold))
        for suffix, (global_threshold, thresholds) in variants.items():
            name = variant + suffix
            decisions[name] = {lot: classify(model, values, global_threshold, thresholds) for lot, values in texts.items()}
            results["models"][name] = {"threshold": global_threshold, "class_thresholds": thresholds}
        if variant == "balanced":
            calibrated = decisions["balanced-global"]
            fallback = []
            for label in sorted(FOLDERS):
                gold_subset = [gold_label for gold_label, pred, heur in zip(labels, calibrated["calibration"],
                                                                           rules["calibration"])
                               if pred == REVIEW and heur == label]
                if len(gold_subset) >= 30 and (folder_metrics(gold_subset, [label] * len(gold_subset))["alert_precision"] or 0) >= .95:
                    fallback.append(label)
            decisions["balanced-rules"] = {lot: combine(calibrated[lot], rules[lot], fallback) for lot in panels}
            results["models"]["balanced-rules"] = {
                "fallback": fallback,
                "destination_disagreements": {
                    lot: sum(a in FOLDERS and b in FOLDERS and FOLDERS[a] != FOLDERS[b]
                             for a, b in zip(calibrated[lot], rules[lot])) for lot in panels
                },
            }
        joblib.dump((model, threshold), args.output / f"{variant}.joblib")

    with (args.output / "decisions.jsonl").open("w") as output:
        for lot, panel in panels.items():
            for i, row in enumerate(panel):
                actual = FOLDERS.get(row["label"])
                predictions_by_model = {}
                for name, decision in decisions.items():
                    prediction = str(decision[lot][i])
                    proposal = FOLDERS.get(prediction)
                    predictions_by_model[name] = {"type": prediction, "folder": proposal, "exact": prediction == row["label"],
                                                 "correct_folder": actual is not None and actual == proposal,
                                                 "abstention": prediction == REVIEW}
                output.write(json.dumps({"lot": lot, "source": row["source"], "doc_id": row["doc_id"],
                                         "format": row["format"], "language": row["language"], "expected": row["label"],
                                         "decisions": predictions_by_model}, ensure_ascii=False) + "\n")
    for name, decisions_by_lot in decisions.items():
        summary = results["models"].setdefault(name, {})
        for lot, panel in panels.items():
            preds = decisions_by_lot[lot]
            summary[lot] = report(panel, preds)
            summary[lot]["independent_pieces"] = len({(r["source"], r["doc_id"]) for r in panel})
            strata = {}
            for i, row in enumerate(panel):
                strata.setdefault((row["language"], row["format"]), []).append(i)
            summary[lot]["strata"] = {
                "/".join(key): report([panel[i] for i in indexes], [preds[i] for i in indexes])
                for key, indexes in strata.items()
            }
    (args.output / "summary.json").write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n")


def evaluate_external(args):
    if not args.external:
        raise ValueError("--evaluate-external requires --external")
    panel = [r for path in args.external for r in load(path)]
    train_sources = {r["source"] for r in load(args.corpus / "manifest.jsonl")}
    if train_sources.intersection(r["source"] for r in panel):
        raise ValueError("External sources overlap with the experiment corpus")
    historical = {(r["source"], r["doc_id"]) for path in args.v2.glob("frama-*.jsonl") for r in load(path)}
    if any((r["source"], r["doc_id"]) in historical for r in panel):
        raise ValueError("External panel overlaps with V2 diagnostic documents")
    texts = [r["text"] for r in panel]
    trained, threshold = joblib.load(args.output / "balanced.joblib")
    v2, old_threshold = joblib.load(args.v2 / "pilot/tfidf-train400.joblib")
    models = {"rules": [rule(body) for body in texts],
              "v2": classify(v2, texts, old_threshold),
              "v3": classify(trained, texts, threshold)}
    metrics = {"threshold": float(threshold), "readings": len(panel),
               "independent_pieces": len({(r["source"], r["doc_id"]) for r in panel}), "panels": {}}
    groups = {"all": list(range(len(panel)))}
    for index, row in enumerate(panel):
        groups.setdefault(f"{row['source']}/{row['language']}/{row['format']}", []).append(index)
    for key, indexes in groups.items():
        metrics["panels"][key] = {
            name: report([panel[i] for i in indexes], [preds[i] for i in indexes])
            for name, preds in models.items()
        }
    records = []
    for i, row in enumerate(panel):
        actual = FOLDERS.get(row["label"])
        predictions_by_model = {}
        for name, preds in models.items():
            predicted = str(preds[i])
            folder = FOLDERS.get(predicted)
            predictions_by_model[name] = {
                "type": predicted, "folder": folder, "exact": predicted == row["label"],
                "correct_folder": actual is not None and actual == folder,
                "abstention": predicted == REVIEW,
            }
        records.append({k: row[k] for k in ("source", "doc_id", "label", "format", "language", "text_sha256")}
                       | {"decisions": predictions_by_model})
    (args.output / "external-decisions.jsonl").write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in records))
    (args.output / "external-summary.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("corpus", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--v2", type=Path, default=Path.home() / ".local/share/framatex-classifier-v2")
    parser.add_argument("--external", type=Path, nargs="+")
    parser.add_argument("--evaluate-external", action="store_true")
    parser.add_argument("--eval-cap", type=int, default=100)
    parser.add_argument("--predict", type=Path)
    parser.add_argument("--model", choices=["expanded", "balanced", "augmented"], default="balanced")
    args = parser.parse_args()
    if args.predict:
        model, threshold = joblib.load(args.output / f"{args.model}.joblib")
        text = preview(args.predict, args.predict.name)["extracted_text"]
        prediction = classify(model, [text], threshold)[0] if text.strip() else REVIEW
        print(json.dumps({"type": prediction, "folder": FOLDERS.get(prediction)}, ensure_ascii=False))
    elif args.evaluate_external:
        evaluate_external(args)
    else:
        fit(args)


if __name__ == "__main__":
    main()
