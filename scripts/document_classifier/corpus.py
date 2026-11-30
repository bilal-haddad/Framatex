"""Stream only text and provenance columns from pinned public Parquet files."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import re

import fsspec
import pyarrow.parquet as pq
import requests

COMPANY = ("AyoubChLin/Company-document-dataset-v2", "0e9f5198e7e09f858834e544f96ec12436fdbb5e", "Apache-2.0")
SINABIS = ("sinabis-group/sinabis-1m-synthetic-pdf", "92c46bb9a008cfb77cbfc9382fbf2ecfd434ded8", "CC-BY-4.0")
REVIEW = "Type à vérifier"
COMPANY_TYPES = {
    "invoice": "Facture",
    "credit_note": "Avoir / correction de facture",
    "purchase_order": "Commande client",
    "goods_received_note": REVIEW,
}
PILOT_FILES = {
    "invoice": "train-00007", "credit_note": "train-00007",
    "purchase_order": "validation-00001", "goods_received_note": "validation-00000",
}
TRANSPORT = re.compile(r"^\s*(?:waybill|air waybill|bill of lading|lettre de voiture|connaissement)\s*$", re.I | re.M)
FREIGHT_INVOICE = re.compile(r"^\s*(?:freight invoice|transport invoice|facture de transport|invoice|facture)\s*$", re.I | re.M)
DELIVERY = re.compile(r"^\s*(?:delivery note|delivery docket|bon de livraison)\b", re.I | re.M)


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def files(source, folder):
    repo, revision, _ = source
    response = requests.get(f"https://huggingface.co/api/datasets/{repo}/tree/{revision}/{folder}", timeout=30)
    response.raise_for_status()
    return sorted(entry["path"] for entry in response.json() if entry["path"].endswith(".parquet"))


def rows(source, path, columns):
    repo, revision, _ = source
    url = f"https://huggingface.co/datasets/{repo}/resolve/{revision}/{path}"
    with fsspec.open(url, block_size=1024**2) as file:
        for batch in pq.ParquetFile(file).iter_batches(batch_size=512, columns=columns):
            yield from batch.to_pylist()


def record(source, path, identifier, kind, label, language, issuer, template, text):
    repo, revision, license_name = source
    return dict(source=repo, revision=revision, license=license_name, parquet=path, doc_id=str(identifier),
                source_type=kind, label=label, language=language, issuer=issuer, template=template,
                format="native_text", synthetic=True, text=text)


def company(kind, limit, shard_budget=0, pilot=False):
    result = []
    columns = ["doc_id", "document_type", "locale", "company", "source", "variant", "layout", "file_content"]
    paths = ([f"data/{kind}/{PILOT_FILES[kind]}.parquet"] if pilot else files(COMPANY, f"data/{kind}"))
    if shard_budget:
        paths = [path for split in ("train", "validation", "test")
                 for path in [p for p in paths if f"/{split}-" in p][:shard_budget]]
    for path in paths:
        selected = 0
        for row in rows(COMPANY, path, columns):
            if row["document_type"] != kind or row["locale"] not in {"fr", "en"} or not row["file_content"]:
                continue
            result.append(record(COMPANY, path, row["doc_id"], kind, COMPANY_TYPES[kind], row["locale"],
                                 row["company"], "/".join(str(row[k]) for k in ("source", "variant", "layout")),
                                 row["file_content"]))
            selected += 1
            if limit and selected >= limit:
                break
    return result


def logistics(path):
    result, counts, freight = [], Counter(), Counter()
    for row in rows(SINABIS, path, ["idx", "theme", "lang", "issuer_id", "scanned", "text"]):
        kind, lang, body = row["theme"], row["lang"], row["text"]
        if kind in {"delivery_note", "freight_bill"}:
            counts[kind, lang, bool(row["scanned"])] += 1
        if not body or row["scanned"] or lang not in {"fr", "en"}:
            continue
        if kind == "delivery_note" and DELIVERY.search(body):
            label = "Bon de livraison"
        elif kind == "freight_bill":
            label = "Document transport" if TRANSPORT.search(body) and not FREIGHT_INVOICE.search(body) else REVIEW
            freight[label] += 1
        elif kind in {"packing_list", "receipt", "order_confirmation"}:
            label = REVIEW
        else:
            continue
        result.append(record(SINABIS, path, row["idx"], kind, label, lang, row["issuer_id"], None, body))
    return result, counts, freight


def write(output, candidates, limit):
    output.mkdir(parents=True, exist_ok=True)
    seen, counts, lots = set(), Counter(), Counter()
    with (output / "corpus.jsonl").open("w") as corpus, (output / "manifest.jsonl").open("w") as manifest:
        for row in sorted(candidates, key=lambda r: digest(r["source"] + "/" + r["doc_id"])):
            fingerprint = digest(" ".join(row["text"].casefold().split()))
            if fingerprint in seen:
                continue
            seen.add(fingerprint)
            issuer = row["issuer"] or row["template"] or row["doc_id"]
            if row["source"] == COMPANY[0]:
                issuer = re.sub(r"-(?:co-ltd|corp|inc|sa|llc|ltd|gmbh)$", "", issuer)
            group = digest(row["source"] + "/" + issuer)
            bucket = int(group[:8], 16) % 100
            lot = "train" if bucket < 70 else "calibration" if bucket < 85 else "test"
            key = (row["source_type"], row["label"], row["language"], lot)
            if lots[key] >= limit and not (row["source"] == SINABIS[0] and row["language"] == "fr"):
                continue
            lots[key] += 1
            counts[row["label"], row["language"], lot] += 1
            metadata = {k: v for k, v in row.items() if k != "text"}
            metadata.update(group=group, lot=lot, text_sha256=fingerprint)
            manifest.write(json.dumps(metadata, ensure_ascii=False) + "\n")
            corpus.write(json.dumps(metadata | {"text": row["text"]}, ensure_ascii=False) + "\n")
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--company-per-shard", type=int, default=450)
    parser.add_argument("--company-shards", type=int, default=0, help="Limit shards per original split; zero means all.")
    parser.add_argument("--pilot", action="store_true", help="Use the fixed small validation panel.")
    parser.add_argument("--limit", type=int, default=1600)
    args = parser.parse_args()
    with ThreadPoolExecutor(max_workers=6 if args.pilot else 4) as executor:
        company_tasks = executor.map(lambda kind: company(kind, 0 if args.pilot else args.company_per_shard,
                                                          args.company_shards, args.pilot), COMPANY_TYPES)
        logistics_paths = ["data/train-00010-of-00011.parquet"] if args.pilot else files(SINABIS, "data")
        logistics_tasks = executor.map(logistics, logistics_paths)
        candidates = [row for subset in company_tasks for row in subset]
        counts, freight = Counter(), Counter()
        for subset, inventory, audit in logistics_tasks:
            candidates.extend(subset)
            counts.update(inventory)
            freight.update(audit)
    selected = write(args.output, candidates, 400 if args.pilot else args.limit)
    audit = {
        "pilot": args.pilot,
        "sinabis_inventory": [[*key, value] for key, value in sorted(counts.items())],
        "freight_filter": dict(freight),
        "selected": [[*key, value] for key, value in sorted(selected.items())],
    }
    (args.output / "audit.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(audit, ensure_ascii=False))


if __name__ == "__main__":
    main()
