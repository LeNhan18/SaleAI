import sys
from types import SimpleNamespace

from saleai.ai import embeddings


def test_encoder_lazy_local_cpu_and_safe_failure(monkeypatch):
    loaded = []
    monkeypatch.setattr(embeddings, "_model", None)
    monkeypatch.setattr(embeddings, "_failed", False)

    class FakeModel:
        def __init__(self, name, **kwargs):
            loaded.append(kwargs)

        def encode(self, texts, **kwargs):
            assert kwargs["device"] == "cpu" and not kwargs["show_progress_bar"]
            return [[1.0, 0.0] for _ in texts]

    monkeypatch.setitem(sys.modules, "sentence_transformers", SimpleNamespace(SentenceTransformer=FakeModel))
    assert embeddings.encode(["synthetic"]) == [[1.0, 0.0]]
    assert embeddings.encode(["other"]) == [[1.0, 0.0]]
    assert loaded == [{"device": "cpu", "local_files_only": True, "trust_remote_code": False}]
    monkeypatch.setattr(embeddings, "_model", None)

    def unavailable(*args, **kwargs):
        raise ImportError("missing optional model")

    monkeypatch.setitem(sys.modules, "sentence_transformers", SimpleNamespace(SentenceTransformer=unavailable))
    assert embeddings.encode(["synthetic"]) is None
    assert embeddings._failed
