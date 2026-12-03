"""Local HTTP regression tests. Run in the separate Speech Lab environment."""

import json
import unittest
from http.client import HTTPConnection
from threading import Event, Lock, Thread
from unittest.mock import Mock, patch

import numpy as np

from speech_demo import server as speech_server
from speech_demo.server import MAX_SAMPLES, RATE, DemoServer


class LiveTest(unittest.TestCase):
    def setUp(self):
        self.models = Mock(lock=Lock())
        self.stream = self.models.open_zipformer.return_value
        self.stream.accept.return_value = {"text": "mẫu", "audio_seconds": 0.1}
        self.stream.finish.return_value = {"text": "mẫu xong"}
        self.models.faster_whisper.side_effect = lambda audio, emit, paced: emit("result", "whisper", text="mẫu xong")
        self.server = DemoServer(0, self.models, None)
        thread = Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01})
        thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(self.server.shutdown)

    def post(self, path, *, body=b"", token="", offset=0, media="application/octet-stream", **headers):
        conn = HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        try:
            conn.request("POST", path, body, headers={"Content-Type": media, "X-Speech-Session": token,
                         "X-Sample-Offset": str(offset), **headers})
            res = conn.getresponse()
            self.assertEqual(res.headers["Cache-Control"], "no-store")
            data = res.read()
            if "ndjson" in res.headers["Content-Type"]:
                return res.status, [json.loads(line) for line in data.splitlines()]
            return res.status, json.loads(data)
        finally:
            conn.close()

    def start(self):
        status, data = self.post("/live/start")
        self.assertEqual(status, 200)
        return data["session"]

    def test_partials_then_both_models_receive_the_same_samples(self):
        token = self.start()
        self.assertEqual(self.post("/live/start")[0], 409)
        self.assertEqual(self.post("/compare/fast", media="audio/wav", body=b"test")[0], 409)
        self.assertEqual(self.post("/live/chunk", token="another", body=b"\0\0")[0], 410)
        for offset, packet in [(0, b"\0\x80"), (1, b"\xff\x7f\0\0")]:
            status, partial = self.post("/live/chunk", token=token, offset=offset, body=packet)
            self.assertEqual((status, partial["text"]), (200, "mẫu"))
            self.models.faster_whisper.assert_not_called()
        self.assertEqual(self.post("/live/chunk", token=token, offset=0, body=b"\0\0")[0], 409)
        self.assertEqual(self.post("/live/finish", token=token, offset=2)[0], 409)
        status, events = self.post("/live/finish", token=token, offset=3)
        self.assertEqual(status, 200)
        self.assertEqual([(e["kind"], e["model"]) for e in events],
                         [("result", "zipformer"), ("start", "whisper"), ("result", "whisper")])
        expected = [-1.0, 32767.0 / 32768, 0.0]
        np.testing.assert_equal(self.models.faster_whisper.call_args.args[0], expected)
        np.testing.assert_equal(np.concatenate([c.args[0] for c in self.stream.accept.call_args_list]), expected)
        self.assertIsNone(self.server.live)

    def test_cancel_timeout_and_model_error_release_session(self):
        token = self.start()
        self.assertEqual(self.post("/live/cancel", token=token)[0], 200)
        self.assertEqual(self.post("/live/finish", token=token)[0], 410)
        token = self.start()
        self.server.live.last_chunk -= 11
        self.server.service_actions()
        self.assertIsNone(self.server.live)
        self.assertEqual(self.post("/live/chunk", token=token, body=b"\0\0")[0], 410)
        token = self.start()
        self.stream.accept.side_effect = RuntimeError("decoder failed")
        status, data = self.post("/live/chunk", token=token, body=b"\0\0")
        self.assertEqual(status, 503)
        self.assertNotIn("decoder failed", data["error"])
        self.assertIsNone(self.server.live)

    def test_loopback_media_limits_and_duration_cap(self):
        self.assertEqual(self.post("/live/start", Origin="http://example.com")[0], 403)
        self.assertEqual(self.post("/live/start", Host="example.com")[0], 403)
        self.assertEqual(self.post("/live/start", media="text/plain")[0], 415)
        token = self.start()
        self.assertEqual(self.post("/live/chunk", token=token, body=b"1")[0], 422)
        self.assertEqual(self.post("/live/chunk", token=token, body=bytes(2 * RATE + 2))[0], 422)
        self.assertEqual(self.post("/live/finish", token=token)[0], 422)
        token = self.start()
        for offset in range(0, MAX_SAMPLES, RATE):
            self.assertEqual(self.post("/live/chunk", body=bytes(2 * RATE), token=token, offset=offset)[0], 200)
        self.assertEqual(self.post("/live/chunk", token=token, offset=MAX_SAMPLES, body=b"\0\0")[0], 413)
        self.assertIsNone(self.server.live)

    def test_stalled_upload_expires_and_releases_model_lock(self):
        with patch.object(speech_server, "UPLOAD_TIMEOUT", 0.05):
            conn = HTTPConnection("127.0.0.1", self.server.server_port, timeout=1)
            try:
                conn.putrequest("POST", "/compare/fast")
                conn.putheader("Content-Type", "audio/wav")
                conn.putheader("Content-Length", "100")
                conn.endheaders(b"x")
                response = conn.getresponse()
                self.assertEqual(response.status, 408)
                response.read()
            finally:
                conn.close()
        self.assertTrue(self.models.lock.acquire(timeout=1))
        self.models.lock.release()
        self.assertEqual(self.post("/live/cancel", token=self.start())[0], 200)

    def test_deadline_expires_even_when_upload_keeps_sending_bytes(self):
        stop = Event()
        with patch.object(speech_server, "UPLOAD_TIMEOUT", 0.1):
            conn = HTTPConnection("127.0.0.1", self.server.server_port, timeout=1)
            conn.putrequest("POST", "/compare/fast")
            conn.putheader("Content-Type", "audio/wav")
            conn.putheader("Content-Length", "1000")
            conn.endheaders(b"x")
            wire = conn.sock

            def drip():
                while not stop.wait(0.01):
                    try:
                        wire.sendall(b"x")
                    except OSError:
                        return

            sender = Thread(target=drip)
            sender.start()
            try:
                response = conn.getresponse()
                self.assertEqual(response.status, 408)
                response.read()
            finally:
                stop.set()
                sender.join(timeout=1)
                conn.close()
        self.models.zipformer.assert_not_called()
        self.models.faster_whisper.assert_not_called()
        self.assertTrue(self.models.lock.acquire(timeout=1))
        self.models.lock.release()

    def test_live_upload_timeout_does_not_cancel_another_session(self):
        token = self.start()
        with patch.object(speech_server, "UPLOAD_TIMEOUT", 0.05):
            conn = HTTPConnection("127.0.0.1", self.server.server_port, timeout=1)
            try:
                conn.putrequest("POST", "/live/chunk")
                conn.putheader("Content-Type", "application/octet-stream")
                conn.putheader("Content-Length", "2")
                conn.putheader("X-Speech-Session", "another")
                conn.endheaders(b"x")
                response = conn.getresponse()
                self.assertEqual(response.status, 408)
                response.read()
            finally:
                conn.close()
        self.assertEqual(self.server.live.token, token)
        self.stream.accept.assert_not_called()
        self.assertEqual(self.post("/live/cancel", token=token)[0], 200)
