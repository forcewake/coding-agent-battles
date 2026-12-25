"""Two explanatory examples outside Pack 03. Opt-in only. Never used to score a session."""
import sys

if __package__:
    from . import battle, build_hard as report, hard
else:
    import battle
    import build_hard as report
    import hard


def example(payees):
    capture = dict(id="C", rev=0, at=0, op="capture", order="O", src="USD",
                   amount=2, dst="EUR", rate=[1, 1], weights={p: 1 for p in payees})
    refund = dict(id="R", rev=0, at=1, op="refund", order="O", src="USD", amount=1)
    return dict(events=[capture, refund], queries=[[2, 1]])


def probe():
    task = hard.TASKS["BB-019"]
    battle.frozen(task)
    battle.ISOLATED = True
    programs = {"reference": battle.file_bytes(task.path / "reference" / task.editable)}
    for config in ("mai", "mai-fast"):
        folder = report.SERIES / "evidence" / config / "r1" / "BB-019"
        receipt = report.pilot.load(folder / "receipt.json")
        code = battle.file_bytes(folder / task.editable)
        report.validate(receipt, "BB-019", report.pilot.load(hard.PACK)["tasks"]["BB-019"], code)
        programs[config] = code

    for payees in ("ab", "abc"):
        payload = battle.encode([example(payees)])
        expected = [[dict(net={"EUR": {p: int(p == "b") for p in payees}}, open={"C": 1}, rejected=[])]]
        for name, code in programs.items():
            try:
                result = battle.run(task, code, payload)
            except battle.Invalid as exc:
                if name == "reference":
                    raise
                print(payees, name, str(exc))
                continue
            if name == "reference":
                battle.require(battle.encode(result) == battle.encode(expected), "reference disagreement")
            print(payees, name, battle.encode(result).decode()[:250])


if __name__ == "__main__":
    try:
        probe()
    except (OSError, RuntimeError, ValueError) as exc:
        sys.exit(f"Cannot run isolated probes: {exc}")
