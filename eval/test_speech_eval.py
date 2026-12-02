"""Regression offline: WAV tổng hợp trong RAM và Speech Lab HTTP giả lập."""

from __future__ import annotations

import hashlib
import json
import unittest
import wave
from contextlib import redirect_stdout
from io import BytesIO, StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import httpx

from eval import run_speech_eval as speech

CLIENT = httpx.Client


def wav_bytes(frames: int = 160, channels: int = 1, width: int = 2, rate: int = 16000) -> bytes:
    output = BytesIO()
    with wave.open(output, "wb") as audio:
        audio.setnchannels(channels)
        audio.setsampwidth(width)
        audio.setframerate(rate)
        audio.writeframes(b"\0" * frames * channels * width)
    return output.getvalue()


def events(text: str = "năm trăm nghìn") -> list[dict]:
    return [
        {"kind": "result", "model": model, "text": text, "compute_ms": 1}
        for model in sorted(speech.MODELS)
    ]


def transport_for(payload: bytes, requests: list | None = None) -> httpx.MockTransport:
    def handle(request: httpx.Request) -> httpx.Response:
        if requests is not None:
            requests.append(request)
        return httpx.Response(200, content=payload, headers={"Content-Type": "application/x-ndjson"})

    return httpx.MockTransport(handle)


def ndjson(values: list) -> bytes:
    return "\n".join(json.dumps(value) for value in values).encode()


class SpeechEvalTests(unittest.TestCase):
    def test_grouped_number_normalization_is_symmetric(self):
        values = ["500 nghìn", "năm trăm nghìn", "500000", "500.000", "500,000"]
        for reference in values:
            for actual in values:
                with self.subTest(reference=reference, actual=actual):
                    self.assertEqual(speech.distance(speech.normalize(reference), speech.normalize(actual)), 0)

    def test_decimal_or_invalid_grouping_is_not_joined(self):
        for value in ["500.00", "500,00", "50.00.00", "500.000,5", "500,000.5"]:
            with self.subTest(value=value):
                self.assertNotEqual(speech.normalize(value), speech.normalize("500000"))
        self.assertNotEqual(speech.normalize("1.5"), speech.normalize("15"))
        self.assertNotEqual(speech.normalize("1,5"), speech.normalize("15"))

    def test_normalization_preserves_accents_and_canonical_unicode(self):
        self.assertEqual(speech.normalize("  NĂM, TRĂM! NGHÌN.  "), speech.normalize("năm trăm nghìn"))
        self.assertNotEqual(speech.normalize("năm"), speech.normalize("nam"))

    def test_compare_validates_both_models_over_mock_http(self):
        calls = []
        payload = ndjson([{"kind": "start", "model": "zipformer"}, *events()])
        with CLIENT(base_url="http://speech.invalid", transport=transport_for(payload, calls)) as client:
            result = speech.compare(client, b"synthetic")
        self.assertEqual(set(result), speech.MODELS)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0].url.path, "/compare/fast")
        self.assertEqual(calls[0].headers["Content-Type"], "audio/wav")
        self.assertEqual(calls[0].content, b"synthetic")

    def test_compare_rejects_malformed_events_and_text(self):
        invalid = [
            b"not-json", ndjson([[]]), ndjson([None]),
            ndjson([{**events()[0], "text": None}]), ndjson([{**events()[0], "text": 123}]),
            ndjson([{**events()[0], "compute_ms": True}]),
            ndjson([{**events()[0], "compute_ms": -1}]),
            ndjson([{**events()[0], "model": []}]),
            ndjson([events()[0], events()[0]]), ndjson(events()[:1]),
            ndjson([{"kind": "error", "model": "whisper"}]),
        ]
        for payload in invalid:
            with self.subTest(payload=payload), CLIENT(
                base_url="http://speech.invalid", transport=transport_for(payload),
            ) as client, self.assertRaises((ValueError, TypeError)):
                speech.compare(client, b"synthetic")

    def run_in_memory(self, raw: bytes, cases: list | None = None):
        manifest = json.dumps(cases if cases is not None else [{"wav": "fake.wav", "text": "500 nghìn"}]).encode()
        calls = []

        def mocked_client(**kwargs):
            return CLIENT(**kwargs, transport=transport_for(ndjson(events("500.000")), calls))

        capture = StringIO()
        with TemporaryDirectory(prefix="saleai-eval-test-") as folder, \
                patch.object(Path, "read_bytes", return_value=manifest), \
                patch.object(Path, "open", side_effect=lambda *args, **kwargs: BytesIO(raw)), \
                patch.object(speech.httpx, "Client", side_effect=mocked_client), redirect_stdout(capture):
            result = speech.run(Path(folder) / "manifest.json", "http://speech.invalid", 1)
        return result, calls, capture.getvalue(), manifest

    def test_valid_fake_wav_metrics_digest_and_private_output(self):
        raw = wav_bytes()
        report, calls, stdout, manifest = self.run_in_memory(raw)
        self.assertEqual(report["status"], "pass")
        self.assertEqual(report["manifest_sha256"], hashlib.sha256(manifest).hexdigest())
        expected_audio_hash = hashlib.sha256(len(raw).to_bytes(8, "big") + raw).hexdigest()
        self.assertEqual(report["audio_sha256"], expected_audio_hash)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0].content, raw)
        for value in report["models"].values():
            self.assertEqual(value["cases"], 1)
            self.assertEqual(value["errors"], 0)
            self.assertEqual(value["units"], 3)
            self.assertEqual(value["syer_percent"], 0)
            self.assertEqual(value["processing_ratio"], 0.1)
        lines = [json.loads(line) for line in stdout.splitlines()]
        self.assertEqual(len(lines), 2)
        self.assertTrue(all(set(line) == {"sample", "model", "edits", "reference_units", "compute_ms"}
                            for line in lines))

    def test_audio_hash_changes_when_wav_bytes_change(self):
        first, _, _, manifest_first = self.run_in_memory(wav_bytes(160))
        second, _, _, manifest_second = self.run_in_memory(wav_bytes(320))
        self.assertEqual(manifest_first, manifest_second)
        self.assertNotEqual(first["audio_sha256"], second["audio_sha256"])

    def test_fake_wav_exact_duration_limit_is_accepted(self):
        result, calls, _, _ = self.run_in_memory(wav_bytes(30 * 16000))
        self.assertEqual(result["models"]["whisper"]["audio_seconds"], 30)
        self.assertEqual(len(calls), 1)

    def test_invalid_fake_wav_is_rejected_before_http(self):
        invalid = [
            wav_bytes()[:-2], wav_bytes(0), wav_bytes(30 * 16000 + 1),
            wav_bytes(channels=2), wav_bytes(width=1), wav_bytes(rate=8000),
            b"\0" * (30 * 16000 * 2 + 1025), b"not-a-wav",
        ]
        for raw in invalid:
            with self.subTest(size=len(raw)), patch.object(speech, "compare") as compare:
                with self.assertRaises((ValueError, wave.Error, EOFError)):
                    self.run_in_memory(raw)
                compare.assert_not_called()

    def test_invalid_case_shapes_and_empty_reference_are_rejected(self):
        for cases in [[None], ["wrong"], [{"wav": 1, "text": "text"}],
                      [{"wav": "fake.wav", "text": None}], [{"wav": "fake.wav", "text": "..."}]]:
            with self.subTest(cases=cases), self.assertRaises((ValueError, TypeError)):
                self.run_in_memory(wav_bytes(), cases)

    def test_cli_rejects_nonpositive_and_nonfinite_timeouts_without_running(self):
        for timeout in ["0", "-1", "nan", "inf"]:
            with self.subTest(timeout=timeout), patch.object(
                speech.sys, "argv", ["speech-eval", "--manifest", "unused.json", "--timeout", timeout],
            ), patch.object(speech, "run") as run, redirect_stdout(StringIO()) as output:
                self.assertEqual(speech.main(), 1)
                run.assert_not_called()
                self.assertEqual(json.loads(output.getvalue())["status"], "fail")


if __name__ == "__main__":
    unittest.main()
