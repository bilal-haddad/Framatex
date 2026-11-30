"""Freeze an external panel before selecting V3 model variants."""
import argparse
import json
from pathlib import Path

import pyarrow.parquet as pq

from corpus import digest, record
from external import EURO, cloud, euro_scan


def build(euro_parquet, cloud_root, historical):
    seen = {(r["source"], r["doc_id"]) for path in historical
            for line in path.read_text().splitlines() if (r := json.loads(line))}
    result = []
    for batch in pq.ParquetFile(euro_parquet).iter_batches(
        batch_size=64, columns=["id", "locale", "layout", "text", "pdf"]
    ):
        for row in batch.to_pylist():
            if not str(row["locale"]).lower().startswith("fr") or (EURO[0], row["id"]) in seen:
                continue
            item = record(EURO, "data/dev.parquet", row["id"], "invoice", "Facture", "fr", None,
                          row["layout"], row["text"] or "") | {"lot": "external"}
            result.extend([item, item | {"format": "ocr", "text": euro_scan(row["pdf"], row["id"]),
                                         "ocr_engine": "tesseract"}])
            if len(result) == 24:
                break
        if len(result) == 24:
            break
    if cloud_root:
        result.extend(row | {"ocr_engine": "tesseract"} for row in cloud(cloud_root, 8)
                      if (row["source"], row["doc_id"]) not in seen)
    for row in result:
        row["text_sha256"] = digest(row["text"])
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("euro_parquet", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--cloud", type=Path)
    parser.add_argument("--exclude", type=Path, nargs="+", required=True)
    args = parser.parse_args()
    panel = build(args.euro_parquet, args.cloud, args.exclude)
    args.out.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in panel))
    print(f"{len(panel)} readings, {len({(r['source'], r['doc_id']) for r in panel})} independent pieces")


if __name__ == "__main__":
    main()
