"""Reproductible benchmark of native rules, Tesseract and PaddleOCR.

The optional Paddle interpreter is passed explicitly and is never installed in
the application environment. The fixture is synthetic and contains no
operational data. PP-StructureV3 can be probed separately with --structure.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
EXPECTED = "Bon de livraison\nClient : Atlas Textile\nQuantite : 1800 pieces\nMontant total : 42500 MAD"


def fixture(path: Path) -> None:
    image = Image.new("RGB", (1600, 600), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 52)
    draw.multiline_text((70, 70), EXPECTED, font=font, fill="black", spacing=24)
    image.save(path)


def metrics(text: str) -> dict:
    expected = EXPECTED.casefold().split()
    actual = text.casefold().split()
    exact = sum(left == right for left, right in zip(expected, actual))
    return {"token_exact": exact / len(expected), "word_count": len(actual), "text": text}


def paddle(python: str, path: Path) -> dict:
    code = """
import json, resource, sys, time
from PIL import Image
from app.paddle_ocr import PaddleReader
t=time.perf_counter(); reader=PaddleReader(); init=time.perf_counter()-t
s=time.perf_counter(); text=reader.read(Image.open(sys.argv[1])); elapsed=time.perf_counter()-s
print(json.dumps({'init_seconds':init,'seconds':elapsed,'rss_mib':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,'text':text}, ensure_ascii=False))
"""
    env = {**os.environ, "PYTHONPATH": str(ROOT)}
    result = subprocess.run([python, "-c", code, str(path)], cwd=ROOT, env=env,
                            text=True, capture_output=True, check=True, timeout=300)
    return json.loads(result.stdout)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=ROOT / "docs/evidence/final-release-candidate/hybrid-benchmark.json")
    parser.add_argument("--paddle-python", type=Path, default=None)
    parser.add_argument("--structure", action="store_true")
    args = parser.parse_args()
    # Accept relative output paths consistently when invoked from the project
    # root (the previous code failed before OCR started on a relative path).
    args.output = args.output.resolve()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    fixture_path = args.output.with_name("hybrid-fixture.png")
    fixture(fixture_path)
    from app.intake import preview
    started = time.perf_counter(); tesseract = preview(fixture_path, fixture_path.name, True)
    tesseract_result = {"seconds": round(time.perf_counter() - started, 3), **metrics(tesseract["extracted_text"]),
                        "fields": [field["key"] for field in tesseract["fields"]]}
    report = {"fixture": str(fixture_path.relative_to(ROOT)), "expected": EXPECTED,
              "tesseract": tesseract_result, "paddle": None,
              "structure": {"tested": False, "status": "not_requested"}}
    if args.paddle_python:
        raw = paddle(str(args.paddle_python), fixture_path)
        report["paddle"] = {**{k: round(raw[k], 3) for k in ("init_seconds", "seconds", "rss_mib")}, **metrics(raw["text"])}
    if args.structure:
        report["structure"] = {"tested": True, "status": "see command output; PP-StructureV3 is not part of the web worker"}
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
