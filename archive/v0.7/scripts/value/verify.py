"""Recount public development studies without network calls, model weights or training data."""

import argparse
import json
from pathlib import Path

from benchmark.datasets import FILES
from benchmark.protocol import canonical, check, hash_value
from scripts.value import (
    adaptive_answers,
    adaptive_study,
    allocation_report,
    amend_study,
    answers,
    authors,
    batches,
    bridge_scores,
    budgets,
    calendar_context,
    ceiling,
    challenge_study,
    context_answers,
    contrast_study,
    contributors,
    cost_trial,
    daily,
    donors,
    effect,
    effect_study,
    efficiency,
    execution_score,
    fact_baseline,
    fact_study,
    field_replay,
    folds,
    gaps,
    handover,
    hosts,
    impact,
    incremental,
    learning_curve,
    memory,
    models,
    onboard_report,
    operation_audit,
    operator_scores,
    panel_report,
    partition,
    peer_trial,
    positive_study,
    preference,
    price_check,
    probe_report,
    procedure_inputs,
    procedure_scores,
    projection_scores,
    qualification,
    queue_answers,
    queue_study,
    reading_diagnostics,
    reading_scores,
    ready,
    review_audit,
    review_study,
    revision_study,
    robust_study,
    role_study,
    roles,
    route_scores,
    schedule_replay,
    semantic,
    service_scoring,
    signals,
    single,
    source_choice,
    source_study,
    sparse,
    spending_study,
    split_study,
    strong,
    time_answers,
    time_study,
    transfer_evidence,
    visibility,
    votes,
    window_scores,
    withdrawal,
    work_study,
)
from scripts.value.decisions import ARCHIVES, BANK, Row, archived, public
from scripts.value.robust_study import RESULTS, save


def require_result(bundle: Row, result: Row, key: str = "summary") -> Row:
    check(canonical(bundle[key]) == canonical(result), "Different recorded and recomputed results")
    return result


def check_manifest(current: Row, recorded: Row) -> None:
    check(canonical(current) == canonical(recorded), "Different files, inputs or aggregate results")


class Checks:
    def __init__(self):
        self.files: dict[str, str] = {}
        self.cache: dict[str, Row] = {}
        self.completed: dict[str, Row] = {}

    def run(self, group: str) -> Row:
        """Verify a dependency once within this immutable set of public inputs."""
        check(group in GROUPS, "Unknown study")
        if group not in self.completed:
            self.completed[group] = getattr(self, group)()
        return self.completed[group]

    def read(self, name: str) -> Row:
        # Caller uses only literal artifact names and the five fixed public sources.
        if name not in self.cache:
            record = json.loads((RESULTS / (name + ".json")).read_bytes())
            self.files[name] = hash_value(record)
            self.cache[name] = record
        return self.cache[name]

    def small(self) -> Row:
        original = self.read("memory")
        check(original["embedding"] == archived("qwen")["meta"]["model_sha256"]
              and original["versions"] == {"mem0ai": "1.0.11", "qdrant-client": "1.20.1"},
              "Different retrieval setup")
        require_result(original, memory.verify(public(), original))
        vectors = self.read("semantic")
        require_result(vectors, semantic.score(vectors), "score")
        baseline = self.read("facts")
        require_result(baseline, fact_baseline.replay(baseline, vectors, strong.fields()), "score")
        total = disagreement = 0
        for name in ARCHIVES:
            item = self.read(name)
            check(item["meta"]["model"] == name, "Wrong model")
            report = require_result(item, models.replay(item, original))
            total += len(item["rows"])
            disagreement += report["M"]["disagreement"]
        return {"choices": total, "same_prompt_disagreements": disagreement}

    def workflow(self) -> Row:
        sources = {"handover": handover, "batches": batches, "hosts": hosts,
                   "contributors": contributors}
        for key, module in sources.items():
            data = self.read(key)
            require_result(data, module.replay(data))
        table = self.read("handover")["summary"]
        people = self.read("contributors")["summary"]
        return {"unauthorized": table["unwanted"] + people["unexpected"],
                "jobs": table["latency_us"]["count"], "conflicts": people["conflicts_blocked"]}

    def retrieval(self) -> Row:
        doc = self.read("ranking")
        scores = require_result(doc, transfer_evidence.replay(doc))
        controls = self.read("robustness")
        require_result(controls, robust_study.replay(controls, doc))
        single = self.read("sparse")
        require_result(single, sparse.replay(single, doc))
        limited = self.read("budgets")
        quantities = require_result(limited, budgets.replay(limited, doc, controls))
        proposal = self.read("adaptive")
        require_result(proposal, adaptive_study.replay(proposal, doc))
        passed = sorted(k for k, v in scores.items() if v["strong"])
        broad = len(passed) >= 3 and all(
            s["arms"]["team"]["all5"] >= s["arms"]["fixed"]["all5"] for s in scores.values()
        )
        return {"scored": sum(s["scored"] for s in scores.values()), "strong": passed,
                "broad": broad, "eligible_cost_calls": sum(v["calls"] for v in quantities.values())}

    def matched(self) -> Row:
        doc = self.read("amend")
        scores = require_result(doc, amend_study.replay(doc, self.read("ranking")))
        return {"verified_and_withdrawn": sum(v["approvals"] for d in scores.values()
                                              for v in d.values()),
                "signal": sorted(k for k, v in scores.items() if v["fixed"]["signal"])}

    def queues(self) -> Row:
        trial = self.read("review")
        sources = self.read("ranking")["studies"]
        result = require_result(
            trial, review_study.replay(trial, self.read("ranking"), self.read("amend")),
        )
        tasks = {
            name: {arm: review_audit.exposure(sources[name]["rows"], trial["studies"][name], arm)
                   for arm in report["arms"]} for name, report in result.items()
        }
        return {"verified": sum(v["verified"] for v in result.values()),
                "reviewed": sum(v["arms"]["shown"]["reviewed"] for v in result.values()),
                "exposure": tasks,
                "signal": sorted(k for k, v in result.items() if v["signal"])}

    def splits(self) -> Row:
        study = self.read("splits")
        summary = require_result(
            study, split_study.replay(study, self.read("ranking"), self.read("robustness")),
        )
        return {k: v for k, v in summary.items() if k != "trials"}

    def roles(self) -> Row:
        sample = self.read("roles")
        original, review = self.read("ranking"), self.read("review")
        result = role_study.replay(sample, original, review)
        require_result(sample, result)
        exposure = {
            name: roles.review_roles(bundle["roles"], original["studies"][name]["rows"],
                                     review["studies"][name])
            for name, bundle in sample["studies"].items()
        }
        return {"broad": result["broad"], "exposure": exposure,
                "roles": sum(len(v) for v in role_study.ROSTER.values())}

    def donors(self) -> Row:
        sample = self.read("donors")
        result = donors.replay(
            sample, self.read("ranking"), self.read("review"), self.read("roles"),
        )
        require_result(sample, result)
        return {"recipients": sum(len(v) for v in result.values()),
                "comparisons": sum(len(a) for v in result.values() for a in v.values())}

    def challenge(self) -> Row:
        data = self.read("challenge")
        result = challenge_study.replay(data, self.read("ranking"), self.read("review"))
        require_result(data, result)
        return {"matched": result["matched"], "resilient": result["resilient"],
                "noise": result["noise"], "conditions": len(result["arms"])}

    def inbox(self) -> Row:
        data = self.read("peer")
        result = peer_trial.replay(data, self.read("ranking"), self.read("review"))
        require_result(data, result)
        return {k: result[k] for k in (
            "history", "used", "overlap", "retired", "reviews", "signal", "unauthorized",
        )}

    def lookup(self) -> Row:
        self.run("inbox")
        data = self.read("indexed")
        require_result(data, peer_trial.replay(data, self.read("ranking"), self.read("review")))
        return peer_trial.lookup_change(self.read("peer"), data)

    def recipient(self) -> Row:
        data, spec = self.read("semantic"), strong.fields()
        main = self.read("recipient")
        require_result(main, strong.replay(main, data, spec))
        sdk = self.read("read")
        result = require_result(sdk, field_replay.replay(sdk, main, data, spec))
        return {"choices": len(main["rows"]), "facts": result["ordinary_fact_gate"],
                "sdk": result["sdk_decisions"], "embedding_gate": result["routing"]["passed"]}

    def drafts(self) -> Row:
        self.read("diagnostic-map")
        data, spec = self.read("semantic"), strong.fields()
        count, accepted, selection = 0, [], {}
        for name in (*ARCHIVES, "strong"):
            draft = self.read(name + "-draft")
            check(draft["meta"]["model"] == name, "Wrong draft model")
            summary = require_result(draft, authors.summarize(draft, data, spec))
            selection[name] = preference.replay(name, draft, self.read("recipient"), data, spec)
            reference = self.read("recipient" if name == "strong" else name)["summary"]["C"]
            if (efficiency.should_advance(reference, summary["scores"]["D"])
                    and summary["stress_errors"]["D"]["all"] == 0):
                accepted.append(name)
            count += len(draft["rows"])
        return {"choices": count, "cleared_normal_and_stress": accepted, "selection": selection,
                "stable_preferences": [k for k, v in selection.items() if v["stable"]]}

    def single(self) -> Row:
        data, spec = self.read("semantic"), strong.fields()
        self.read("diagnostic-map")
        observations = {name: preference.observations(
            name, self.read(name + "-draft"), self.read("recipient"), data, spec,
        ) for name in (*ARCHIVES, "strong")}
        matrix = single.transfer(observations)
        return {"selection": matrix, "stable": [
            k for k, result in matrix.items() if all(v["signal"] for v in result[k].values())
        ]}

    def short(self) -> Row:
        count, passed, harm = 0, [], []
        for name in FILES:
            trial = self.read(name + "-answers")
            check(name == trial["source"], "Unpaired answers")
            summary = require_result(trial, answers.replay(trial, self.read("robustness")))
            count += len(trial["rows"])
            if summary["strong"]:
                passed.append(name)
            arms = summary["arms"]
            if any(arms["T"][k] < arms["S"][k] for k in ("em", "f1")):
                harm.append(name)
        return {"calls": count, "strong": passed, "loss": harm, "broad": len(passed) >= 3
                and not harm}

    def effects(self) -> Row:
        study = self.read("effect")
        inputs = effect_study.replay(study, self.read("ranking"), self.read("amend"))
        require_result(study, inputs)
        passed = []
        count = 0
        for name in effect_study.SIZES:
            trial = self.read(name + "-effect")
            check(trial["source"] == name, "Unpaired matched answers")
            result = require_result(trial, effect.replay(trial, study))
            count += result["calls"]
            if result["signal"]:
                passed.append(name)
        return {"calls": count, "signal": passed}

    def followup(self) -> Row:
        name = queue_study.NAME
        inputs = self.read("queue")
        refs = queue_study.replay(inputs, self.read("ranking"), self.read("review"))
        require_result(inputs, refs)
        result = self.read(name + "-queue")
        stats = require_result(result, queue_answers.replay(result, inputs))
        checks = inputs["studies"][name]["reviews"]
        return {"calls": stats["calls"], "signal": stats["signal"], "models": len(checks),
                "withdrawn": sum(r["retired"] for r in checks)}

    def sensitivity(self) -> Row:
        ranking, policy = self.read("ranking"), self.read("budgets")
        assignments = self.read("roles")["studies"]
        report = {}
        for name in FILES:
            source = {**ranking["studies"][name], "roles": assignments[name]["roles"]}
            first = policy["link"][name]
            second = self.read("adaptive")["studies"][name]["links"]
            original = self.read(name + "-answers")
            row = {
                "five": folds.analyze(source, first, original, "T", "SP"),
                "fixed": folds.fixed(
                    source, first, policy["summary"][name], original, self.read(name + "-cost"),
                ),
                "adaptive": folds.analyze(
                    source, second, self.read(name + "-adaptive"), "D", "BHI",
                ),
            }
            if name in effect_study.SIZES:
                third = self.read("effect")["studies"][name]["links"]
                row["effect"] = folds.analyze(source, third, self.read(name + "-effect"), "M", "VS")
            if name == queue_study.NAME:
                fourth = self.read("queue")["studies"][name]["links"]
                row["queue"] = folds.analyze(source, fourth, self.read(name + "-queue"), "M", "VS")
            report[name] = row
        return {"folds": report}

    def gaps(self) -> Row:
        trial = self.read("gaps")
        expected = gaps.study(self.read("ranking"), self.read("adaptive"))
        check(canonical(trial) == canonical(expected), "Missing evidence check changed")
        summary = trial["summary"]
        return {"missing": sum(v["missing"] for v in summary.values()),
                "reviewed": sum(v["limit"] for v in summary.values()),
                "signal": sorted(k for k, v in summary.items() if v["signal"])}

    def procedures(self) -> Row:
        studies = {key: self.read("robustness" if key == "answers" else key)["studies"]
                   for key in procedure_inputs.SOURCES}
        files = {f"{s}-{k}" for s, k, _, _ in procedure_inputs.TRIALS.values()}
        return procedure_scores.replay(
            self.read("procedures"), self.read("procedure-scores"), studies,
            {name: self.read(name) for name in sorted(files)},
        )

    def service(self) -> Row:
        data = self.read("service")
        result = require_result(data, service_scoring.replay(
            data, self.read("procedures"), self.read("procedure-scores"),
            self.read("service-roster"),
        ))
        return {k: v for k, v in result.items() if k not in ("all", "eligible", "outside")}

    def operations(self) -> Row:
        return operation_audit.recount(self.read)

    def revisions(self) -> Row:
        return revision_study.replay(
            self.read("revision"), self.read("procedures"), self.read("procedure-scores"),
        )

    def updates(self) -> Row:
        return incremental.replay(
            self.read("incremental"), self.read("procedures"), self.read("procedure-scores"),
        )

    def growth(self) -> Row:
        return learning_curve.replay(
            self.read("procedures"), self.read("procedure-scores"), self.read("incremental"),
            self.read("2wikimultihopqa-queue"),
        )

    def disputes(self) -> Row:
        return fact_study.replay(
            self.read("fact-review"), self.read("procedures"), self.read("procedure-scores"),
            self.read("2wikimultihopqa-queue"),
        )

    def contrast(self) -> Row:
        record = self.read("contrast")
        return require_result(record, contrast_study.replay(
            record, self.read("semantic"), strong.fields(), self.read("recipient"),
            self.read("strong-draft"),
        ))

    def probes(self) -> Row:
        return probe_report.replay(self.read)

    def panels(self) -> Row:
        return panel_report.replay(self.read)

    def onboarding(self) -> Row:
        return onboard_report.replay(self.read)

    def allocation(self) -> Row:
        return allocation_report.replay(self.read)

    def partitions(self) -> Row:
        return partition.replay(self.read)

    def spending(self) -> Row:
        return spending_study.replay(self.read)

    def signals(self) -> Row:
        return signals.replay(self.read)

    def schedules(self) -> Row:
        return schedule_replay.replay(self.read)

    def prices(self) -> Row:
        return price_check.replay(self.read)

    def execution(self) -> Row:
        data = self.read("execution")
        return require_result(data, execution_score.replay(data, self.read))

    def visibility(self) -> Row:
        return visibility.replay(self.read)

    def qualification(self) -> Row:
        return qualification.replay(self.read)

    def withdrawal(self) -> Row:
        return withdrawal.replay(self.read)

    def work(self) -> Row:
        return work_study.replay(self.read)

    def ready(self) -> Row:
        self.run("work")
        return ready.replay(self.read)

    def daily(self) -> Row:
        return {"direct": daily.replay(self.read)}

    def reading(self) -> Row:
        trials = {}
        for name in FILES:
            record = self.read(name + "-reading")
            check(record["name"] == name, "Different source")
            grades = self.read(name + "-marks")
            methods = ["answers", "adaptive"]
            if name in effect_study.SIZES:
                methods.append("effect")
            models = {k: self.read(name + "-" + k) for k in methods}
            trials[name] = reading_scores.replay(
                record, grades, self.read("ranking")["studies"][name], models,
            )
            trials[name]["availability"] = reading_diagnostics.summary(
                self.read(name + "-availability"), record, grades,
            )
        return {"trials": trials, "passed": [n for n, r in trials.items() if r["signal"]["team"]],
                "tasks": sum(t["arms"]["model"]["n"] for t in trials.values())}

    def context(self) -> Row:
        plan = self.read("context-read")
        self.read("time")
        for name in FILES:
            self.read(name + "-reading")
        runs = {n: self.read(n + "-context") for n in FILES}
        return context_answers.aggregate(plan, runs, self.read("ranking"))

    def positive(self) -> Row:
        data = self.read("positive")
        return require_result(data, positive_study.replay(
            data, self.read("positive-inputs"), self.read("ranking"),
            self.read("2wikimultihopqa-reading"),
        ))

    def cacheplans(self) -> Row:
        self.run("positive")
        recorded = self.read("operator-cache")
        return require_result(recorded, operator_scores.replay(
            self.read("positive-inputs"), self.read("positive"), recorded,
        ))

    def projection(self) -> Row:
        self.run("cacheplans")
        short = self.read("2wikimultihopqa-context")
        require_result(short, context_answers.replay(short, self.read("context-read")))
        report = projection_scores.replay(
            self.read("projection-inputs"), self.read("projection"), short,
            self.read("positive-inputs"), self.read("positive"),
            self.read("ranking"), self.read("2wikimultihopqa-reading"),
        )
        base = projection_scores._baseline(
            self.read("projection-inputs"), self.read("projection"), short,
        )
        keys = self.read("2wikimultihopqa-reading")["keys"]
        rows = self.read("ranking")["studies"]["2wikimultihopqa"]["rows"]
        groups = {key: row["fold"] for key, row in zip(keys, rows, strict=True)}
        report["cache"] = operator_scores.whole(
            self.read("positive-inputs"), self.read("positive"), self.read("operator-cache"),
            base, groups,
        )
        return report

    def votes(self) -> Row:
        self.run("projection")
        return votes.replay(self.read)

    def bridge(self) -> Row:
        self.run("votes")
        return bridge_scores.replay(self.read)

    def windows(self) -> Row:
        self.run("positive")
        return window_scores.replay(self.read)

    def sources(self) -> Row:
        prior = self.read("ranking")["studies"][source_study.SOURCE]
        bundle = self.read("source-turns")
        return require_result(bundle, source_study.replay(bundle, prior))

    def speaker(self) -> Row:
        self.run("sources")
        bundle = self.read("source-choice")
        return require_result(bundle, source_choice.replay(bundle, self.read("source-turns")))

    def ceiling(self) -> Row:
        self.run("windows")
        self.run("bridge")
        self.run("context")
        return ceiling.replay(self.read)

    def routes(self) -> Row:
        self.run("projection")
        return route_scores.replay(
            self.read("routes"), self.read("projection-inputs"), self.read("projection"),
            self.read("2wikimultihopqa-context"),
        )

    def calendar(self) -> Row:
        plan = self.read("time")
        summary = time_study.replay(plan, self.read("ranking"), self.read("budgets"),
                                    self.read("adaptive"))
        require_result(plan, summary)
        trial = self.read(time_study.NAME + "-time")
        stats = require_result(trial, time_answers.replay(trial, plan))
        check(stats["calls"] == summary["calls"], "Different time study size")
        return {k: stats[k] for k in ("calls", "procedure", "team", "ordinary")}

    def datecontext(self) -> Row:
        self.run("calendar")
        data = self.read("calendar-context")
        return require_result(data, calendar_context.replay(data, self.read("time")))

    def costs(self) -> Row:
        self.run("gaps")
        fixed, variable, explained = {}, {}, {}
        for name in FILES:
            trial = self.read(name + "-cost")
            adjusted = self.read(name + "-adaptive")
            check(name == trial["source"] == adjusted["source"], "Unpaired costs")
            fixed[name] = require_result(trial, cost_trial.replay(
                trial, self.read(name + "-answers"), self.read("budgets"), self.read("robustness"),
            ))
            variable[name] = require_result(
                adjusted, adaptive_answers.replay(adjusted, self.read("adaptive")),
            )
            explained[name] = impact.explain(
                name, self.read("ranking"), self.read("budgets"), self.read("adaptive"),
                self.read(name + "-answers"), trial, adjusted,
            )
            explained[name]["gaps"] = gaps.cross(
                self.read("gaps")["summary"][name], self.read("ranking")["studies"][name],
                self.read("adaptive")["studies"][name]["links"], adjusted["rows"],
            )
        return {"fixed_calls": sum(v["calls"] for v in fixed.values()),
                "impact": explained,
                "adaptive_calls": sum(v["calls"] for v in variable.values()),
                "fixed": [k for k, v in fixed.items() if v["savings"]],
                "adaptive": [k for k, v in variable.items() if v["savings"]["B"]],
                "adaptive_vs_scored_fixed": [k for k, v in variable.items() if v["savings"]["H"]]}


GROUPS = (
    "small", "workflow", "retrieval", "matched", "queues", "inbox", "recipient", "drafts",
    "challenge", "single", "lookup", "roles", "short", "costs", "effects", "followup",
    "sensitivity", "donors", "splits", "gaps", "calendar", "procedures", "service", "operations",
    "revisions", "updates", "growth", "disputes", "contrast", "reading", "probes", "panels",
    "onboarding", "allocation", "partitions", "spending", "signals", "schedules", "prices",
    "execution", "visibility", "qualification", "withdrawal", "work", "ready", "daily",
    "positive", "context", "projection", "routes", "cacheplans", "datecontext", "votes", "bridge",
    "windows", "ceiling", "sources", "speaker",
)


# Frozen scope, independent of what files happen to exist on this machine.
DEFERRED = (
    "followup", "sensitivity", "calendar", "procedures", "service", "operations", "growth",
    "disputes", "contrast", "execution", "context", "datecontext", "bridge", "windows", "ceiling",
)
ARCHIVED = tuple(group for group in GROUPS if group not in DEFERRED)


def audit(groups: tuple[str, ...] = ARCHIVED) -> Row:
    check(bool(groups) and set(groups) <= set(GROUPS), "Unknown study")
    recorder = Checks()
    summary = {k: recorder.run(k) for k in groups}
    return {"protocol": "public-check-1", "public": BANK, "model_baselines": ARCHIVES,
            "fields": hash_value(strong.fields()), "files": recorder.files, "results": summary}


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--group", choices=ARCHIVED, nargs="+")
    mode.add_argument("--save", type=Path)
    args = cli.parse_args()
    result = audit(tuple(args.group) if args.group else ARCHIVED)
    if args.save:
        save(args.save, result)
    elif not args.group:
        check_manifest(result, json.loads((RESULTS / "manifest.json").read_bytes()))
    print(len(result["files"]), "public files checked")
    if not args.group:
        print(len(result["results"]), "groups,", "manifest saved" if args.save else
              "manifest verified")
        return
    detail = {"impact", "folds", "exposure", "selection", "trials"}
    print(canonical({k: {p: q for p, q in v.items() if p not in detail}
                     for k, v in result["results"].items()}))


if __name__ == "__main__":
    main()
