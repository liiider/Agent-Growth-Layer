"""Exercise the entire file envelope with synthetic placeholders; no study cases or model I/O."""

import unittest
from contextlib import ExitStack
from unittest.mock import patch
from uuid import uuid4

from research.handoff import shop
from research.linked import custodian, pipeline, reveal, run, study, transport
from research.linked import evidence as ev
from research.linked.study import compact, read, write


class Envelope(unittest.TestCase):
    home = study.RUN / "checks"

    def setUp(self):
        self.home = home = study.RUN/"checks"/uuid4().hex
        stack = ExitStack()
        self.addCleanup(stack.close)
        for module in (study, transport, pipeline, custodian, run, reveal):
            for name, value in {
                "RUN": home, "CALLS": home/"calls", "HISTORY": home/"history",
                "AUTHOR": home/"author", "CAL": home/"cal", "POLICY": home/"previous",
                "CARDS": home/"cards.json", "SCHEDULE": home/"schedule.json",
                "SEALED": home/"sealed.json", "LEARNED": home/"learned.json",
                "READY": home/"ready.json", "SEALED_OUTPUTS": home/"end.json",
                "GOLD": home/"gold.json", "TRUTH": home/"ref.json", "REVIEW": home/"review",
            }.items():
                if hasattr(module, name):
                    stack.enter_context(patch.object(module, name, value))

    def test_retries_are_bounded_and_linked(self):
        job = pipeline.task("dummy", "stub", 512)

        def offline(_):
            raise transport.EmptyTransport("no return")

        for _ in range(2):
            with self.assertRaises(transport.EmptyTransport):
                transport.collect([job], offline, "stub")
        with self.assertRaises(FileExistsError):
            transport.collect([job], offline, "stub")
        with self.assertRaises(ValueError):
            transport.collect([{**job, "body": "tampered"}], offline, "stub")
        with self.assertRaises(ValueError):
            transport.codex_call(job)

    def test_mocked_remote(self):
        job = pipeline.task("mock", "placeholder", 512, arm="D")
        stream = [dict(type="thread.started", thread_id="sample"), dict(type="turn.started"),
                  dict(type="item.completed", item=dict(type="agent_message", text="ok")),
                  dict(type="turn.completed", usage=dict(
                      input_tokens=1001, cached_input_tokens=20, output_tokens=20))]
        self.home.mkdir(parents=True)
        with patch("shutil.which", return_value="dummy"), patch("subprocess.run") as fake:
            fake.return_value.stdout = b""
            with self.assertRaises(transport.EmptyTransport):
                transport.codex_call(job)
            fake.return_value.stdout = "\n".join(map(compact, stream)).encode()
            self.assertEqual(transport.codex_call(job)["answer"], "ok")

    def test_whole_envelope(self):
        names = ev.fields("D")
        labels = [["未知", []] for _ in names]
        rows = [dict(topic="D", role=ev.OPEN, id=str(i), lines=[["客户", str(i)]])
                for i in range(25)]
        result = ev.next_step("D", 1, "??????", ev.OPEN)
        second = ev.next_step("D", 2, "??????", ev.OPEN)
        write(study.AUTHOR/"visible.json", rows)
        write(custodian.GOLD, {r["id"]: dict(labels=labels, kind=1, exception=[False]*2,
              decision=[result, second]) for r in rows})
        write(study.CAL/"visible.json", rows[:20])
        write(study.CAL/"labels.json", {r["id"]: labels for r in rows[:20]})
        write(study.HISTORY/"logs.json", [])
        write(custodian.TRUTH, [])
        for v in (1, 2):
            write(study.POLICY/f"writer-{v}.json", {"answer": "{}"})
        write(pipeline.SEALED, {"fake": True})

        def send(job):
            txt = compact(dict.fromkeys(names, ["未知", []]))
            return dict(answer=txt, usage=dict(input_tokens=1, output_tokens=1,
                        cached_input_tokens=0), finish="stop", thread=job["key"])

        with patch.object(transport, "local_server"), patch.object(
            transport, "local_call", side_effect=lambda _, job: send(job)
        ), patch("builtins.print"):
            run.first()
            run.first()
            batch = run.terminal()
            transport.local(batch)
            run.seal_outputs(batch)
        with patch.object(run, "verify_inputs"), patch("builtins.print"):
            reveal.main()
            with self.assertRaises(ValueError):
                reveal.main()
        report = read(study.RUN/"reveal.json")
        self.assertEqual(report["decisions"]["decision"], "Stop")
        self.assertEqual(report["exposure"]["same"], 50)
        self.assertEqual(report["totals"]["calibrate"]["calls"], 20)
        self.assertEqual(report["summaries"]["E"]["correct"], 50)
        self.assertTrue(shop.topics())
