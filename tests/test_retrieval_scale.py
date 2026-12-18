import pytest


def test_scale_sample_uses_every_target_and_explicit_negatives(tmp_path):
    from scripts.retrieval_scale import experiment, summarize

    report = experiment(tmp_path / "small.db", 60, repeats=1)
    assert report["index"]["indexed"] == 120
    assert report["index"]["ready"]
    assert report["size"] == 60
    for strategy, result in report["results"].items():
        assert len(result["rows"]) == 22
        assert summarize(result["rows"]) == result["summary"]
        assert result["summary"]["mandatory_retained"] == 22
        assert result["summary"]["budget_violations"] == 0
        if strategy == "bm25":
            assert result["summary"]["recall_at_5"] == 1
            assert result["summary"]["false_selections"] == 0
    assert report["results"]["recency"]["summary"]["recall_at_5"] < 1
    with pytest.raises(FileExistsError):
        experiment(tmp_path / "small.db", 60, repeats=1)


def test_index_maintenance_rejects_unknown_databases_and_can_restore_fts(tmp_path, monkeypatch):
    from scripts.rebuild_index import rebuild_existing
    from server.storage import search_index
    from server.storage.sqlite import initialize_database

    path = tmp_path / "service.db"
    with pytest.raises(ValueError, match="existing"):
        rebuild_existing(path)
    assert not path.exists()
    unrelated = tmp_path / "foreign.db"
    unrelated.touch()
    with pytest.raises(ValueError, match="AGL"):
        rebuild_existing(unrelated)
    assert unrelated.stat().st_size == 0
    with monkeypatch.context() as patch:
        patch.setattr(search_index, "available", lambda _: False)
        initialize_database(f"sqlite:///{path}")
        assert rebuild_existing(path)["reason"] == "fts_unavailable"
    result = rebuild_existing(path)
    assert result["ready"] and result["indexed"] == 0
