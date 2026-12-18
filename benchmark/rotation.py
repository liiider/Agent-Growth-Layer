"""Diagnostic only. Replay A and E with the frozen guidance and rotated choices."""

import argparse
import json
from pathlib import Path
from uuid import uuid4

from benchmark.growth import DATA, load_cases
from benchmark.local_models import ChoiceModel, fingerprint, server
from benchmark.transfer import Model, Record, compare, decide, digest, messages, render_question
from benchmark.transfer_report import validate


def replay(report: Record, target: Model, rotation: int) -> list[Record]:
    cases = {c.id: c for c in load_cases()}
    rows = []
    for row in report["cases"]:
        if row["status"] != "corrected":
            continue
        case = cases[row["id"]]
        if len(case.actions) != 3:
            raise ValueError("Rotation study requires three options")
        probes = []
        for p in row["probes"]:
            task, codes = render_question(case, p["kind"], rotation)
            original, original_codes = render_question(case, p["kind"])
            hint = p["learned"]["prompt"].replace(row["experience_id"], "experience_1")
            hints = {"A": "", "E": hint.replace(row["cognition_id"], "candidate_1")}
            arms = {}
            for arm, text in hints.items():
                prior = messages(original, text)
                checksum = digest(json.dumps(prior, ensure_ascii=False))
                if original_codes != p["codes"] or checksum != p["arms"][arm]["prompt_sha256"]:
                    raise ValueError("Input changed since the original run")
                arms[arm] = decide(target, messages(task, text), codes)
            probes.append({"kind": p["kind"], "codes": codes, "arms": arms,
                           "expected": p["expected"], "original_error": p["original_error"]})
        rows.append({"id": case.id, "probes": probes})
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("server", "target", "report"):
        parser.add_argument("--" + name, required=True, type=Path)
    args = parser.parse_args()
    report = json.loads(args.report.read_text(encoding="utf8"))
    validate(report)
    for role in ("server", "target"):
        if fingerprint(getattr(args, role)) != report["files"][role]["sha256"]:
            parser.error(f"Different {role} from original run")
    folder = DATA.parents[1] / "data" / "growth" / uuid4().hex
    folder.mkdir(parents=True)
    print(folder, flush=True)
    runs = [report["cases"]]
    with server(args.server, args.target, folder / "target.log") as client:
        for index in (1, 2):
            runs.append(replay(report, ChoiceModel(client), index))
            print(index, compare(runs[-1], "A", "E")["transfer"], flush=True)
    full = compare([row for run in runs for row in run], "A", "E")
    result = {"report_sha256": fingerprint(args.report), "extra_rotations": runs[1:],
              "by_rotation": [compare(run, "A", "E") for run in runs], "combined": full}
    with (folder / "rotation.json").open("x", encoding="utf8") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
    return int(not full["all"]["paired"] or bool(full["all"]["missing"]))


if __name__ == "__main__":
    raise SystemExit(main())
