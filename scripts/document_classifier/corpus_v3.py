"""Build a laboratory corpus from cached, validated Parquet files."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re

import pyarrow.parquet as pq

from corpus import (COMPANY, COMPANY_TYPES, DELIVERY, FREIGHT_INVOICE, REVIEW, SINABIS,
                    TRANSPORT, digest, record)

LAYOUT_LOT = {"classic": "train", "modern": "train", "letterhead": "calibration", "sidebar": "test"}
COMPANY_COLUMNS = ["doc_id", "document_type", "locale", "company", "source", "variant", "layout", "file_content"]
SINABIS_COLUMNS = ["idx", "theme", "lang", "issuer_id", "scanned", "text"]


def company_row(path, row):
    kind = row["document_type"]
    if kind not in COMPANY_TYPES or row["locale"] not in {"fr", "en"} or not row["file_content"]:
        return None
    if not row["company"] or row["layout"] not in LAYOUT_LOT:
        return None
    issuer = re.sub(r"-(?:co-ltd|corp|inc|sa|llc|ltd|gmbh)$", "", row["company"])
    item = record(COMPANY, path, row["doc_id"], kind, COMPANY_TYPES[kind], row["locale"], row["company"],
                  row["layout"], row["file_content"])
    return item | {"group": digest(COMPANY[0] + "/" + issuer), "lot": LAYOUT_LOT[row["layout"]],
                   "source_variant": row["variant"], "source_subset": row["source"],
                   "label_evidence": "publisher_label"}


def logistics_row(path, row):
    kind, body = row["theme"], row["text"]
    if row["scanned"] or not body or row["lang"] not in {"en", "fr"} or not row["issuer_id"]:
        return None
    if kind == "delivery_note" and DELIVERY.search(body):
        label, evidence = "Bon de livraison", "heading_filter"
    elif kind == "freight_bill" and TRANSPORT.search(body) and not FREIGHT_INVOICE.search(body):
        label, evidence = "Document transport", "heading_filter"
    elif kind in {"packing_list", "receipt", "order_confirmation"}:
        label, evidence = REVIEW, "publisher_label"
    else:
        return None
    group = digest(SINABIS[0] + "/" + row["issuer_id"])
    # Sinabis does not publish layout IDs. Its internal split is issuer-disjoint only.
    bucket = int(group[:8], 16) % 100
    lot = "train" if bucket < 70 else "calibration" if bucket < 85 else "test"
    item = record(SINABIS, path, row["idx"], kind, label, row["lang"], row["issuer_id"], None, body)
    return item | {"group": group, "lot": lot, "label_evidence": evidence}


def build(cache, output, cap):
    entries = [json.loads(line) for line in (cache / "files.jsonl").read_text().splitlines()]
    candidates, excluded, sources = [], Counter(), []
    for entry in entries:
        status = entry["status"]
        summary = {k: entry[k] for k in ("repo", "revision", "path", "size")}
        if status != "validated":
            sources.append(summary | {"status": status})
            continue
        company = entry["repo"] == COMPANY[0]
        columns, parse = (COMPANY_COLUMNS, company_row) if company else (SINABIS_COLUMNS, logistics_row)
        shard = []
        try:
            for batch in pq.ParquetFile(entry["local"]).iter_batches(batch_size=512, columns=columns):
                for row in batch.to_pylist():
                    if item := parse(entry["path"], row):
                        shard.append(item)
                    else:
                        excluded[entry["repo"]] += 1
        except (OSError, ValueError, KeyError):
            sources.append(summary | {"status": "rejected"})
            continue
        candidates.extend(shard)
        sources.append(summary | {"status": "read", "eligible": len(shard)})

    # If layouts for an issuer cross lots, keep only the lot with the most rows.
    groups = {}
    for row in candidates:
        if row["source"] == COMPANY[0]:
            groups.setdefault(row["group"], Counter())[row["lot"]] += 1
    issuer_lot = {group: max(counts, key=lambda lot: (counts[lot], lot)) for group, counts in groups.items()}
    output.mkdir(parents=True, exist_ok=True)
    counts, issuers, seen, identities = Counter(), Counter(), set(), set()
    with (output / "corpus.jsonl").open("w") as corpus, (output / "manifest.jsonl").open("w") as manifest:
        for row in sorted(candidates, key=lambda r: digest(r["source"] + "/" + r["doc_id"])):
            if row["source"] == COMPANY[0] and issuer_lot[row["group"]] != row["lot"]:
                excluded["issuer_layout_conflict"] += 1
                continue
            fingerprint = digest(" ".join(row["text"].casefold().split()))
            identity = row["source"], row["doc_id"]
            if fingerprint in seen or identity in identities:
                excluded["duplicates"] += 1
                continue
            key = row["lot"], row["label"], row["language"]
            group_key = (*key, row["group"])
            if counts[key] >= cap or issuers[group_key] >= max(30, cap // 5):
                excluded["sampling_cap"] += 1
                continue
            seen.add(fingerprint)
            identities.add(identity)
            counts[key] += 1
            issuers[group_key] += 1
            row["text_sha256"] = fingerprint
            corpus.write(json.dumps(row, ensure_ascii=False) + "\n")
            manifest.write(json.dumps({k: v for k, v in row.items() if k != "text"}, ensure_ascii=False) + "\n")
    audit = {"partial": any(r["status"] != "read" for r in sources), "files": sources,
             "excluded": dict(excluded), "counts": [[*k, v] for k, v in sorted(counts.items())]}
    (output / "audit.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--cap", type=int, default=1000)
    args = parser.parse_args()
    build(args.cache, args.output, args.cap)


if __name__ == "__main__":
    main()
