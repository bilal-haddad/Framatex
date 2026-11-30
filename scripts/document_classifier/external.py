"""Build an external French test panel from pinned public data and real OCR."""
import argparse
from collections import Counter
import csv
import gzip
import hashlib
from io import BytesIO
import json
from pathlib import Path
import tarfile
from tempfile import TemporaryDirectory

from app.intake import read_document
from corpus import REVIEW, record, rows

CLOUD = ("CloudRaker/cloudraker-synthdocs", "bf3f4a0b298c27561366a4136542699858b898de", "CC-BY-4.0")
EURO = ("sinceaihq/eurodocbench", "d4f23f5c9c73d779d218d85ec40d240862c1e9c0", "CC-BY-4.0")
CLOUD_TAR_SHA = "13c3268f40dbd0beebf88cff54d7853f74b5159bf4b06872a70d264da0e07a5f"
CLOUD_TYPES = {"bill_of_lading": "Document transport", "delivery_receipt": REVIEW,
               "proof_of_delivery": REVIEW, "freight_invoice": REVIEW, "packing_list": REVIEW}


def ocr(image, filename):
    from PIL import Image
    with TemporaryDirectory() as folder:
        path = Path(folder) / "piece.png"
        Image.open(image).convert("RGB").save(path)
        return read_document(path, filename + ".png")["text"]


def cloud(root, limit):
    archive = root / "synthdocs-core-logistics.tar"
    with archive.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != CLOUD_TAR_SHA:
            raise ValueError("CloudRaker archive checksum mismatch")
    counts, selected = Counter(), {}
    with gzip.open(root / "manifest/pages.csv.gz", "rt", encoding="utf-8") as manifest:
        for row in csv.DictReader(manifest):
            kind = row["doctype"]
            if (row["shard"] == archive.name and row["split"] == "val" and row["lang"] == "fr"
                    and kind in CLOUD_TYPES and counts[kind] < limit):
                selected[row["path"] + ".webp"] = row
                counts[kind] += 1
    if not selected:
        raise ValueError("No French logistics pages matched the CloudRaker validation manifest")
    with tarfile.open(archive) as tar:
        for member in tar:
            if row := selected.pop(member.name, None):
                with tar.extractfile(member) as image:
                    body = ocr(image, row["id"])
                kind = row["doctype"]
                yield record(CLOUD, archive.name, row["id"], kind, CLOUD_TYPES[kind], "fr", None,
                             row["preset"], body) | {"format": "ocr", "lot": "external"}
            if not selected:
                break
        if selected:
            raise ValueError("Missing expected pages in CloudRaker archive")


def euro_scan(pdf, identifier):
    import pypdfium2
    from eurodocbench.degrade import scan

    document = pypdfium2.PdfDocument(pdf)
    try:
        page = document[0].render(scale=150 / 72).to_pil()
        return ocr(BytesIO(scan(page, f"2026:{identifier}")), identifier)
    finally:
        document.close()


def euro(limit, scans):
    path = "data/test.parquet"
    selected = 0
    columns = ["id", "locale", "language", "layout", "seller_name", "text"]
    if scans:
        columns.append("pdf")
    for row in rows(EURO, path, columns):
        if not str(row["locale"]).lower().startswith("fr"):
            continue
        native = record(EURO, path, row["id"], "invoice", "Facture", "fr", row.get("seller_name"),
                        row["layout"], row["text"] or "") | {"lot": "external"}
        yield native
        if selected < scans:
            yield native | {"format": "ocr", "text": euro_scan(row["pdf"], row["id"])}
        selected += 1
        if selected >= limit:
            break


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--cloud", type=Path)
    parser.add_argument("--euro-limit", type=int, default=100)
    parser.add_argument("--euro-scans", type=int, default=0)
    parser.add_argument("--cloud-limit", type=int, default=10)
    args = parser.parse_args()
    output = list(euro(args.euro_limit, args.euro_scans))
    if args.cloud:
        output.extend(cloud(args.cloud, args.cloud_limit))
    for row in output:
        row["text_sha256"] = hashlib.sha256(row["text"].encode()).hexdigest()
    with args.output.open("w", encoding="utf-8") as stream:
        for row in output:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(Counter((r["source_type"], r["format"], bool(r["text"])) for r in output))


if __name__ == "__main__":
    main()
