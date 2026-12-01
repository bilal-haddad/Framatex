"""Calibrate on a group-disjoint lot and evaluate classification and folder alerts."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import resource
from time import perf_counter

import joblib
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report
from sklearn.pipeline import FeatureUnion, make_pipeline

from app.intake import KINDS, classify_document, preview
from corpus import COMPANY_TYPES, REVIEW
from augmentation import training_examples

TYPES = (set(COMPANY_TYPES.values()) | {"Bon de livraison", "Document transport"}) - {REVIEW}
FOLDERS = {label: folder for label, folder, _ in KINDS if label in TYPES}
E5 = "intfloat/multilingual-e5-small"
E5_REVISION = "614241f622f53c4eeff9890bdc4f31cfecc418b3"


def rule(body, filename="piece.pdf"):
    result = classify_document(filename, body)
    if not result["decisive"]:
        return REVIEW
    return result["suggestions"][0]["doc_type"]


def folder_metrics(gold, predicted):
    counts = Counter(dict(justified=0, false_alert=0, missed=0, wrong_destination=0, review_alert=0))
    for actual, prediction in zip(gold, predicted):
        truth, proposal = FOLDERS.get(actual), FOLDERS.get(prediction)
        for chosen in sorted(set(FOLDERS.values())):
            wrong = truth is not None and chosen != truth
            alert = proposal is not None and chosen != proposal
            if alert and wrong and proposal == truth:
                counts["justified"] += 1
            elif alert:
                counts["false_alert"] += 1
                if truth is None:
                    counts["review_alert"] += 1
                elif wrong:
                    counts["wrong_destination"] += 1
            if wrong and (not alert or proposal != truth):
                counts["missed"] += 1
    alerts = counts["justified"] + counts["false_alert"]
    return dict(counts) | {"alert_precision": counts["justified"] / alerts if alerts else None}


def predictions(classes, probabilities, threshold):
    return [classes[row.argmax()] if row.max() >= threshold else REVIEW for row in probabilities]


def calibrate(gold, classes, probabilities):
    candidates = []
    for threshold in np.linspace(.35, .99, 65):
        pred = predictions(classes, probabilities, threshold)
        metrics = folder_metrics(gold, pred)
        if (metrics["alert_precision"] or 0) >= .95:
            candidates.append((metrics["justified"], -metrics["false_alert"], float(threshold)))
    return max(candidates)[2] if candidates else 1.0


def report(rows, pred):
    gold = [row["label"] for row in rows]
    return {
        "n": len(rows), "correct": sum(a == b for a, b in zip(gold, pred)),
        "covered": sum(p in TYPES for p in pred),
        "abstentions": sum(p == REVIEW for p in pred),
        "alerts": folder_metrics(gold, pred),
        "types": classification_report(gold, pred, labels=sorted(TYPES | {REVIEW}), zero_division=0, output_dict=True),
        "confusions": [[a, b, n] for (a, b), n in Counter(zip(gold, pred)).most_common() if a != b],
    }


def encode(rows, cache, model_path, *, measure=False):
    import torch
    from transformers import AutoModel, AutoTokenizer

    cache_key = hashlib.sha256(json.dumps(
        [E5_REVISION, 192, [r["text_sha256"] for r in rows]], separators=(",", ":")
    ).encode()).hexdigest()
    path = cache / f"e5-{cache_key}.npy"
    if path.exists() and not measure:
        return np.load(path, allow_pickle=False)
    torch.set_num_threads(4)
    tokenizer = AutoTokenizer.from_pretrained(model_path, revision=E5_REVISION)
    model = AutoModel.from_pretrained(model_path, revision=E5_REVISION).eval().cpu()
    batches = []
    started = perf_counter()
    with torch.inference_mode():
        for i in range(0, len(rows), 32):
            inputs = tokenizer(["passage: " + row["text"] for row in rows[i:i + 32]], max_length=192,
                               truncation=True, padding=True, return_tensors="pt")
            hidden = model(**inputs).last_hidden_state
            mask = inputs["attention_mask"].unsqueeze(-1)
            pooled = (hidden * mask).sum(1) / mask.sum(1)
            batches.append(torch.nn.functional.normalize(pooled).numpy())
            if i % 512 == 0:
                print(f"E5 {i}/{len(rows)}", flush=True)
    values = np.concatenate(batches)
    if measure:
        return values, (perf_counter() - started) * 1000 / len(rows)
    np.save(path, values)
    return values


def tfidf():
    return make_pipeline(FeatureUnion([
        ("words", TfidfVectorizer(ngram_range=(1, 2), min_df=2, max_features=45000, sublinear_tf=True)),
        ("chars", TfidfVectorizer(analyzer="char", ngram_range=(3, 5), min_df=3, max_features=60000,
                                 sublinear_tf=True)),
    ]), LogisticRegression(max_iter=400, C=4))


def train(args):
    rows = [json.loads(line) for line in (args.directory / "corpus.jsonl").open()]
    selected = []
    counts = Counter()
    for row in rows:
        key = (row["lot"], row["label"], row["language"])
        limit = (args.train_limit or args.limit) if row["lot"] == "train" else args.limit
        if counts[key] < limit:
            selected.append(row)
            counts[key] += 1
    if args.augment:
        generated = list(training_examples(args.augment))
        selected.extend(generated)
        (args.directory / "augmentation-manifest.jsonl").write_text("\n".join(
            json.dumps({key: value for key, value in row.items() if key != "text"}, ensure_ascii=False)
            for row in generated
        ) + "\n")
    artifact = args.method + ("-augmented" if args.augment else "")
    if args.train_limit:
        artifact += f"-train{args.train_limit}"
    indexes = {lot: [i for i, row in enumerate(selected) if row["lot"] == lot]
               for lot in ("train", "calibration", "test")}
    cal, test = ([selected[i] for i in indexes[lot]] for lot in ("calibration", "test"))
    bodies = [r["text"] for r in selected]
    labels = np.array([r["label"] for r in selected])
    start = perf_counter()
    rules = [rule(row["text"]) for row in test]
    outputs = {"rules": (rules, (perf_counter() - start) * 1000 / len(test))}
    features = encode(selected, args.directory, args.model_path) if args.method == "e5" else bodies
    model = LogisticRegression(max_iter=400, C=4) if args.method == "e5" else tfidf()

    def inputs(lot):
        return [features[i] for i in indexes[lot]]

    model.fit(inputs("train"), labels[indexes["train"]])
    threshold = calibrate(labels[indexes["calibration"]], model.classes_, model.predict_proba(inputs("calibration")))
    start = perf_counter()
    tested = predictions(model.classes_, model.predict_proba(inputs("test")), threshold)
    outputs[args.method] = (tested, (perf_counter() - start) * 1000 / len(test))
    combination = [REVIEW if FOLDERS.get(r) and FOLDERS.get(p) != FOLDERS[r] else p for r, p in zip(rules, tested)]
    outputs["agreement"] = (combination, None)
    result = {"threshold": threshold, "lot_sizes": {k: len(v) for k, v in indexes.items()},
              "peak_rss_mib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, "models": {}}
    for name, (pred, latency) in outputs.items():
        sections = {"all": report(test, pred)}
        for language in ("fr", "en"):
            mask = [i for i, row in enumerate(test) if row["language"] == language]
            sections[language] = report([test[i] for i in mask], [pred[i] for i in mask])
        result["models"][name] = {"batch_ms_per_doc": latency, **sections}
    example = ("BON DE LIVRAISON\nDate de livraison : 14/11/2026\nRéférence facture : FAC-2026-444\n"
               "Destinataire : Atelier du Parc\nRéférence expédition : EXP-994\n2 colis, 120 pièces livrées.")
    if args.external:
        external = [json.loads(line) for line in args.external.open()]
        for format_name in sorted({row["format"] for row in external}):
            panel = [row for row in external if row["format"] == format_name]
            external_rules = [rule(row["text"]) for row in panel]
            X = encode(panel, args.directory, args.model_path) if args.method == "e5" else [row["text"] for row in panel]
            predictions_external = predictions(model.classes_, model.predict_proba(X), threshold)
            predictions_external = [pred if row["text"].strip() else REVIEW for pred, row in zip(predictions_external, panel)]
            result.setdefault("external", {})[format_name] = {
                "rules": report(panel, external_rules), args.method: report(panel, predictions_external),
            }
    result["example"] = {"rules_neutral": rule(example), "rules_filename": rule(example, "facture_du_lot.pdf")}
    if args.method == "tfidf":
        result["example"]["tfidf"] = predictions(model.classes_, model.predict_proba([example]), threshold)[0]
    else:
        example_row = {"text": example, "text_sha256": hashlib.sha256(example.encode()).hexdigest()}
        sample, encoding_latency = encode([example_row], args.directory, args.model_path, measure=True)
        result["example"]["e5"] = predictions(model.classes_, model.predict_proba(sample), threshold)[0]
        result["models"]["e5"]["single_example_encoding_ms"] = encoding_latency
    result["peak_rss_mib"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    (args.directory / f"benchmark-{artifact}.json").write_text(json.dumps(result, ensure_ascii=False, indent=2))
    joblib.dump((model, threshold), args.directory / f"{artifact}.joblib")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--method", choices=["tfidf", "e5"], default="tfidf")
    parser.add_argument("--model-path", default=E5)
    parser.add_argument("--limit", type=int, default=500)
    parser.add_argument("--train-limit", type=int, help="Change only the training cap, keeping calibration and test fixed")
    parser.add_argument("--predict", type=Path)
    parser.add_argument("--external", type=Path)
    parser.add_argument("--augment", type=int, default=0, help="French training examples per authored template")
    args = parser.parse_args()
    if args.predict:
        artifact = args.method + ("-augmented" if args.augment else "")
        if args.train_limit:
            artifact += f"-train{args.train_limit}"
        model, threshold = joblib.load(args.directory / f"{artifact}.joblib")
        text = preview(args.predict, args.predict.name)["extracted_text"]
        pred = REVIEW
        if text.strip():
            inputs = [text]
            if args.method == "e5":
                inputs = encode([{"text": text, "text_sha256": hashlib.sha256(text.encode()).hexdigest()}],
                                args.directory, args.model_path)
            pred = predictions(model.classes_, model.predict_proba(inputs), threshold)[0]
        print(json.dumps({"type": pred, "destination": FOLDERS.get(pred)}, ensure_ascii=False))
    else:
        train(args)


if __name__ == "__main__":
    main()
