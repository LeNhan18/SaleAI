"""Đo sai khác âm tiết theo dấu cách qua Speech Lab; chỉ xuất thống kê."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
import unicodedata
import wave
from io import BytesIO
from pathlib import Path
from time import sleep

import httpx

MODELS = {"zipformer", "whisper"}
NUMBERS = {
    "500": "năm trăm", "350": "ba trăm năm mươi", "700": "bảy trăm", "650": "sáu trăm năm mươi",
    "500000": "năm trăm nghìn", "350000": "ba trăm năm mươi nghìn", "700000": "bảy trăm nghìn",
    "650000": "sáu trăm năm mươi nghìn", "1": "một", "2": "hai", "3": "ba",
}


def normalize(text: str) -> list[str]:
    text = unicodedata.normalize("NFC", text).casefold()
    # Valid integer thousands groups only; keep decimal notation distinct.
    text = re.sub(r"(?<![\w.,])\d{1,3}(?:\.\d{3})+(?![\d.,])", lambda m: m[0].replace(".", ""), text)
    text = re.sub(r"(?<![\w.,])\d{1,3}(?:,\d{3})+(?![\d.,])", lambda m: m[0].replace(",", ""), text)
    text = re.sub(r"(?<!\d)\d+(?!\d)", lambda match: NUMBERS.get(match[0], match[0]), text)
    return re.sub(r"[^\w\s]", " ", text).split()


def distance(reference: list[str], actual: list[str]) -> int:
    previous = list(range(len(actual) + 1))
    for index, left in enumerate(reference, 1):
        current = [index]
        for offset, right in enumerate(actual, 1):
            current.append(min(current[-1] + 1, previous[offset] + 1, previous[offset - 1] + (left != right)))
        previous = current
    return previous[-1]


def compare(client: httpx.Client, audio: bytes) -> dict:
    for _ in range(30):
        with client.stream("POST", "/compare/fast", content=audio, headers={"Content-Type": "audio/wav"}) as response:
            if response.status_code == 409:
                response.read()
            else:
                response.raise_for_status()
                results = {}
                for line in response.iter_lines():
                    event = json.loads(line)
                    if not isinstance(event, dict):
                        raise TypeError("Expected event object.")
                    if event.get("kind") == "error":
                        raise ValueError("Model chưa hoàn tất.")
                    if event.get("kind") != "result":
                        continue
                    model = event["model"]
                    if not isinstance(model, str) or model not in MODELS or model in results:
                        raise ValueError("Kết quả model chưa hợp lệ.")
                    if type(event["compute_ms"]) is not int or event["compute_ms"] < 0:
                        raise ValueError("Thời gian xử lý chưa hợp lệ.")
                    if not isinstance(event.get("text"), str):
                        raise TypeError("Expected recognized text.")
                    results[model] = event
                if set(results) != MODELS:
                    raise ValueError("Chưa có đủ kết quả của hai model.")
                return results
        sleep(1)
    raise ValueError("Speech Lab vẫn đang bận.")


def run(manifest: Path, base_url: str, timeout: float) -> dict:
    data = manifest.read_bytes()
    cases = json.loads(data)
    if not isinstance(cases, list) or not cases:
        raise ValueError("Cần manifest có câu mẫu.")
    totals = {
        name: {"errors": 0, "units": 0, "compute_ms": 0, "audio_seconds": 0.0, "cases": 0}
        for name in sorted(MODELS)
    }
    audio_hash = hashlib.sha256()
    with httpx.Client(base_url=base_url.rstrip("/"), timeout=timeout, follow_redirects=False) as client:
        for index, case in enumerate(cases):
            if not isinstance(case, dict) or not all(isinstance(case.get(key), str) for key in ("wav", "text")):
                raise ValueError("Expected case with wav and text strings.")
            path = (manifest.parent / case["wav"]).resolve()
            if not path.is_relative_to(manifest.parent.resolve()):
                raise ValueError("Mẫu cần nằm trong thư mục manifest.")
            with path.open("rb") as source:
                raw = source.read(30 * 16000 * 2 + 1025)
            if len(raw) > 30 * 16000 * 2 + 1024:
                raise ValueError("Audio exceeds demo limit.")
            with wave.open(BytesIO(raw), "rb") as audio:
                audio_format = audio.getnchannels(), audio.getsampwidth(), audio.getframerate(), audio.getcomptype()
                if audio_format != (1, 2, 16000, "NONE"):
                    raise ValueError("Expected PCM mono 16-bit 16kHz WAV.")
                duration = audio.getnframes() / audio.getframerate()
                if not 0 < duration <= 30 or len(audio.readframes(audio.getnframes())) != audio.getnframes() * 2:
                    raise ValueError("Invalid audio duration or truncated data.")
            audio_hash.update(len(raw).to_bytes(8, "big"))
            audio_hash.update(raw)
            reference = normalize(case["text"])
            if not reference or duration <= 0:
                raise ValueError("Mẫu cần có nội dung và câu gốc.")
            for model, result in compare(client, raw).items():
                edits = distance(reference, normalize(result["text"]))
                value = totals[model]
                value["errors"] += edits
                value["units"] += len(reference)
                value["compute_ms"] += result["compute_ms"]
                value["audio_seconds"] += duration
                value["cases"] += 1
                sample = {"sample": index, "model": model, "edits": edits,
                          "reference_units": len(reference), "compute_ms": result["compute_ms"]}
                sys.stdout.write(json.dumps(sample) + "\n")
                sys.stdout.flush()
    for value in totals.values():
        value["syer_percent"] = round(value["errors"] / value["units"] * 100, 2)
        value["processing_ratio"] = round(value["compute_ms"] / 1000 / value["audio_seconds"], 3)
    return {"status": "pass", "status_meaning": "measurement completed, no quality threshold",
            "manifest_sha256": hashlib.sha256(data).hexdigest(), "audio_sha256": audio_hash.hexdigest(),
            "models": totals,
            "normalization": ("NFC, casefold, valid dot/comma thousands groups joined, "
                              "fixed demo integers expanded, punctuation removed"),
            "metric": ("micro normalized whitespace-unit edit rate; "
                       "Vietnamese syllable proxy, not word WER or semantic accuracy"),
            "timing": "model compute only; see Speech Lab settings for beam and threads"}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--base-url", default="http://127.0.0.1:8012")
    parser.add_argument("--timeout", type=float, default=90)
    args = parser.parse_args()
    try:
        if not math.isfinite(args.timeout) or args.timeout <= 0:
            raise ValueError("Timeout cần lớn hơn 0.")
        report = run(args.manifest, args.base_url, args.timeout)
    except (OSError, ValueError, KeyError, TypeError, httpx.HTTPError, wave.Error) as error:
        sys.stdout.write(json.dumps({"status": "fail", "error_type": type(error).__name__}) + "\n")
        return 1
    sys.stdout.write(json.dumps(report, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
