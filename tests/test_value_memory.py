from copy import deepcopy

import pytest

from scripts.value.decisions import archived, controls, evaluate, public
from scripts.value.memory import corpus, lookup, verify, word_match


class FakeMemory:
    def __init__(self):
        self.db = {}

    def add(self, scope, text):
        self.db.setdefault(scope, []).append(text)

    def search(self, scope, task):
        return self.db[scope][0]


def test_archive_and_retrieval_checks_are_independent_of_answer_labels():
    cases = public()
    memory = FakeMemory()
    records = lookup(cases, memory)
    assert len(memory.db) == 13 and len(memory.db["shared"]) == 12
    assert set(memory.db["shared"]) == set(corpus(cases).values())
    result = verify(cases, records)
    assert result["single"]["hit"] == 48
    assert result["joint"]["hit"] == 4
    assert word_match("冷藏物品", {"a": "申请修改发票", "b": "冷藏运输"}) == "b"
    assert word_match("X", {"a": "无关"}) is None
    edited = deepcopy(records)
    edited["rows"][0]["id"] = "unexpected"
    with pytest.raises(ValueError):
        verify(cases, edited)
    with pytest.raises(ValueError):
        verify(cases, {**records, "rows": records["rows"][:-1]})


@pytest.mark.parametrize("model, true_pairs", [("qwen", 20), ("gemma", 12)])
def test_recover_old_public_decisions_and_reject_changed_letter(model, true_pairs):
    raw = archived(model)
    cases = public()
    old = controls(cases, raw)
    assert evaluate(cases, old["E"])["both"] == true_pairs
    raw["trace"][0]["answers"]["012"]["S"]["prompt_sha256"] = "0" * 64
    with pytest.raises(ValueError):
        controls(cases, raw)


def test_mem0_uses_the_authenticated_encoder_and_local_qdrant(monkeypatch, tmp_path):
    import secrets
    from types import SimpleNamespace

    import httpx

    from scripts.value import memory

    config = {}
    chosen = secrets.token_urlsafe(32)

    def encode(request):
        assert request.url.path == "/v1/embeddings"
        assert request.headers.get("authorization") == "Bearer " + chosen
        return httpx.Response(200, json={"data": [{"embedding": [0, 1]}]})

    def module(name):
        assert name == "mem0"
        return SimpleNamespace(Memory=SimpleNamespace(from_config=config.update))

    monkeypatch.setattr(memory, "import_module", module)
    for key in ("MEM0_TELEMETRY", "MEM0_DIR", "NO_PROXY"):
        monkeypatch.setenv(key, "")
    local = "http://127.0.0.1:54049"
    headers = {"Authorization": "Bearer " + chosen}
    with httpx.Client(base_url=local, transport=httpx.MockTransport(encode),
                      headers=headers) as client:
        memory.AuthenticatedMemory(tmp_path, client)
    for role in ("llm", "embedder"):
        config_part = config[role]["config"]
        assert config_part["openai_base_url"] == local + "/v1"
        assert config_part["api_key"] == chosen
    assert config["vector_store"]["config"]["embedding_model_dims"] == 2
    assert config["vector_store"]["config"]["path"] == str(tmp_path / "vectors")
    for url, auth in (("https://example.com", headers), (local, {})):
        with httpx.Client(base_url=url, headers=auth, transport=httpx.MockTransport(encode)) as c:
            with pytest.raises(ValueError, match="loopback"):
                memory.AuthenticatedMemory(tmp_path, c)
