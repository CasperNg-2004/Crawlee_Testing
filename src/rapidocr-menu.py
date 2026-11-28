"""RapidOCR (ONNX Runtime) menu-photo OCR worker.

Runs the same PP-OCRv6 detection and recognition models as the PaddleOCR
runner, but on ONNX Runtime, which is several times faster on CPU. Results use
the same shape as src/paddleocr-menu.py and reuse its text, line-order, and
price helpers, so the menu parser and matcher treat both engines identically.

Unlike PaddleOCR, RapidOCR has no whole-page orientation step. This runner adds
one: if most text boxes are taller than wide (a sideways page), or the mean line
confidence is low, it also reads the page at 90/180/270 degrees and keeps the
rotation with the most confident lines, minus lines the text-line classifier had
to flip (a sign the page is upside down). Boxes are reported in the coordinates
of the rotated page, and `pageRotation` records the clockwise rotation applied.

Usage:
  python src/rapidocr-menu.py <image>      # print one result as JSON
  python src/rapidocr-menu.py --worker      # JSON-line worker used by Node.js
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
import time
from pathlib import Path
from typing import Any

SRC_DIRECTORY = Path(__file__).resolve().parent
if str(SRC_DIRECTORY) not in sys.path:
    sys.path.insert(0, str(SRC_DIRECTORY))
_spec = importlib.util.spec_from_file_location(
    "paddleocr_menu", SRC_DIRECTORY / "paddleocr-menu.py"
)
paddle_menu = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(paddle_menu)

MODEL_SIZES = ("tiny", "small", "medium")
CONFIDENT_LINE = 0.85
# Benchmarked on 349 menu photos (Running#1 and Running#2): retrying below this
# mean confidence recovered sideways pages without changing upright ones.
ROTATE_BELOW_CONFIDENCE = 0.93
SIDEWAYS_BOX_SHARE = 0.5


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    args = parse_args()
    reader = MenuReader(args)
    if args.worker:
        return run_worker(reader, args)
    result = reader.read(Path(args.input).resolve())
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["status"] != "failed" else 1


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run RapidOCR on a menu photo.")
    parser.add_argument("input", nargs="?", help="Image file to read.")
    parser.add_argument("--model-size", choices=MODEL_SIZES, default="small")
    parser.add_argument("--cpu-threads", type=paddle_menu.positive_integer, default=4)
    parser.add_argument("--max-side", type=paddle_menu.positive_integer, default=1800)
    parser.add_argument("--text-score", type=paddle_menu.confidence, default=0.35)
    parser.add_argument("--no-orientation", action="store_true")
    parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if not args.worker and not args.input:
        parser.error("input is required unless --worker is used")
    return args


class MenuReader:
    def __init__(self, args: argparse.Namespace) -> None:
        try:
            import cv2
            from rapidocr import ModelType, RapidOCR
        except ImportError as error:
            raise SystemExit(
                "RapidOCR is not installed. Run `npm run setup:paddleocr` first."
            ) from error
        self.cv2 = cv2
        self.orientation = not args.no_orientation
        self.engine = RapidOCR(
            params={
                "Global.text_score": args.text_score,
                "Global.log_level": "warning",
                "Det.limit_side_len": args.max_side,
                "Det.limit_type": "max",
                "Det.model_type": ModelType(args.model_size),
                "Rec.model_type": ModelType(args.model_size),
                "EngineConfig.onnxruntime.intra_op_num_threads": args.cpu_threads,
            }
        )
        # Record the text-line classifier's per-line flips for the last read.
        self._line_flips = 0
        original_cls = self.engine.cls_and_rotate

        def recording_cls(images: Any) -> Any:
            images_out, cls_result = original_cls(images)
            labels = cls_result.cls_res or []
            self._line_flips = sum(1 for label, _ in labels if label == "180")
            return images_out, cls_result

        self.engine.cls_and_rotate = recording_cls

    def read(self, image_path: Path) -> dict[str, Any]:
        started = time.perf_counter()
        try:
            image = self.cv2.imread(str(image_path))
            if image is None:
                raise ValueError("The image could not be decoded.")
            rotation, raw = self._read_best_rotation(image)
            elapsed = round(time.perf_counter() - started, 3)
            return normalize(image_path, raw, rotation, elapsed)
        except Exception as error:  # Keep the worker alive after one bad image.
            return {
                "inputPath": str(image_path),
                "fileName": image_path.name,
                "status": "failed",
                "elapsedSeconds": round(time.perf_counter() - started, 3),
                "pageRotation": None,
                "lineCount": 0,
                "meanConfidence": None,
                "text": None,
                "lines": [],
                "priceCandidates": [],
                "error": paddle_menu.concise_error(error),
            }

    def _run(self, image: Any) -> tuple[list[tuple[Any, str, float]], int]:
        output = self.engine(image)
        if output.boxes is None or output.txts is None:
            return [], 0
        return list(zip(output.boxes, output.txts, output.scores)), self._line_flips

    def _read_best_rotation(self, image: Any) -> tuple[int, list[tuple[Any, str, float]]]:
        best, flips = self._run(image)
        if not self.orientation:
            return 0, best
        scores = [score for _, _, score in best]
        sideways = sum(1 for points, _, _ in best if is_tall(points)) / len(best) if best else 0
        mean = sum(scores) / len(scores) if scores else 0
        if scores and sideways <= SIDEWAYS_BOX_SHARE and mean >= ROTATE_BELOW_CONFIDENCE:
            return 0, best

        best_rotation, best_score = 0, read_score(best, flips)
        rotations = {
            90: self.cv2.ROTATE_90_CLOCKWISE,
            180: self.cv2.ROTATE_180,
            270: self.cv2.ROTATE_90_COUNTERCLOCKWISE,
        }
        for degrees, code in rotations.items():
            candidate, candidate_flips = self._run(self.cv2.rotate(image, code))
            score = read_score(candidate, candidate_flips)
            if score > best_score:
                best, best_rotation, best_score = candidate, degrees, score
        return best_rotation, best


def is_tall(points: Any) -> bool:
    xs = [point[0] for point in points]
    ys = [point[1] for point in points]
    return (max(ys) - min(ys)) > 1.5 * (max(xs) - min(xs))


def read_score(result: list[tuple[Any, str, float]], flips: int) -> int:
    return sum(1 for _, _, score in result if score >= CONFIDENT_LINE) - flips


def normalize(
    image_path: Path, raw: list[tuple[Any, str, float]], rotation: int, elapsed: float
) -> dict[str, Any]:
    lines: list[dict[str, Any]] = []
    for points, text, score in raw:
        cleaned = paddle_menu.clean_text(text)
        if not cleaned:
            continue
        xs = [float(point[0]) for point in points]
        ys = [float(point[1]) for point in points]
        lines.append(
            {
                "text": cleaned,
                "confidence": paddle_menu.number_or_none(score),
                "box": [int(min(xs)), int(min(ys)), int(max(xs)), int(max(ys))],
                "polygon": [[int(x), int(y)] for x, y in zip(xs, ys)],
            }
        )
    lines.sort(key=paddle_menu.line_sort_key)
    price_candidates: list[dict[str, Any]] = []
    for line_index, line in enumerate(lines):
        for candidate in paddle_menu.price_candidates_from_line(line["text"]):
            price_candidates.append(
                {
                    **candidate,
                    "lineIndex": line_index,
                    "lineText": line["text"],
                    "confidence": line["confidence"],
                    "box": line["box"],
                }
            )
    confidences = [line["confidence"] for line in lines if line["confidence"] is not None]
    return {
        "inputPath": str(image_path),
        "fileName": image_path.name,
        "status": "success" if lines else "none",
        "elapsedSeconds": elapsed,
        "pageRotation": rotation,
        "lineCount": len(lines),
        "meanConfidence": (
            round(sum(confidences) / len(confidences), 6) if confidences else None
        ),
        "text": "\n".join(line["text"] for line in lines) or None,
        "lines": lines,
        "priceCandidates": price_candidates,
        "error": None,
    }


def run_worker(reader: MenuReader, args: argparse.Namespace) -> int:
    """Keep one RapidOCR engine alive for JSON-line requests from Node.js."""
    print(
        "RAPIDOCR_WORKER_READY "
        + json.dumps(
            {
                "modelSize": args.model_size,
                "rapidOcrVersion": paddle_menu.package_version("rapidocr"),
                "onnxRuntimeVersion": paddle_menu.package_version("onnxruntime"),
            }
        ),
        flush=True,
    )
    for raw_line in sys.stdin:
        request_id: Any = None
        try:
            request = json.loads(raw_line)
            request_id = request.get("id")
            if request.get("action") == "shutdown":
                break
            if request.get("action") != "recognize":
                raise ValueError("Unsupported RapidOCR worker action.")
            result = reader.read(Path(request["inputPath"]).resolve())
        except Exception as error:
            result = {
                "status": "failed",
                "elapsedSeconds": None,
                "pageRotation": None,
                "lineCount": 0,
                "meanConfidence": None,
                "text": None,
                "lines": [],
                "priceCandidates": [],
                "error": paddle_menu.concise_error(error),
            }
        print(
            "RAPIDOCR_WORKER_RESULT "
            + json.dumps({"id": request_id, "result": result}, ensure_ascii=False),
            flush=True,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
