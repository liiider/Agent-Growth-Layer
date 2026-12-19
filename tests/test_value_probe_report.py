from scripts.value import probe_report as report


def test_direct_and_model_gain_have_independent_margins():
    before = {"n": 600, "f1": 0.46}
    main = {"f1": 0.49, "gain": 62, "loss": 2}
    assert report.accept(142, 1, 157, before, main)
    assert not report.accept(142, 2, 157, before, main)
    assert not report.accept(141, 0, 157, before, main)
    assert not report.accept(142, 0, 157, before, {**main, "gain": 61})
    assert not report.accept(142, 0, 157, before, {**main, "f1": 0.45})


def test_certified_checks_retain_all_questions_disagreements_and_receipts():
    from scripts.value import probe_scores as ps
    from scripts.value.procedure_inputs import HOT, WIKI
    from scripts.value.verify import Checks

    archive = Checks()
    rows, sealed, grades, truth = ps.validate(archive.read)
    results, tests, cost = ps.collect(rows, sealed, truth)
    assert len(results["0"]["weighted.20"]) == 2000 and len(truth) == 428
    assert sum(cost["0"]["complete"]) == 122
    assert sum(cost["0"]["full"]) == 474
    assert tests["0"][WIKI]["weighted.20"]["correctness"]["detected"] == 1098
    assert tests["0"][HOT]["weighted.20"]["correctness"]["total"] == 144
    assert len(grades[WIKI]) == 352 and len(grades[HOT]) == 76
