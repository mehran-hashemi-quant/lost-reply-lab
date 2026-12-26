import itertools
import json
import subprocess
import sys

import pytest

from lostreply import Clock, Crash, FakeBroker, Fault, FileJournal, MemoryJournal, RetryClient, SafeClient
from lostreply.experiment import run


def play(faults, crash_at=(), kind=SafeClient, volume=10, late_by=20.0, **extra):
    """One order. `faults` are used in turn, then all is normal. `crash_at` = step numbers that die."""
    clock, script, steps = Clock(), iter(faults), itertools.count()
    broker = FakeBroker(clock, lambda: next(script, Fault.NONE), lambda: late_by)
    journal = MemoryJournal()

    def checkpoint(name):
        if next(steps) in crash_at:
            raise Crash(name)

    while True:
        client = kind(broker, journal, checkpoint, **extra)
        try:
            return client.execute("A", volume), broker.truth("A"), client
        except Crash:
            clock.sleep(2)


def test_every_combination_of_three_faults_and_two_crashes():
    """7 x 7 x 7 fault sequences, each with no crash, one crash and two crashes at every early step."""
    crashes = [(), *((i,) for i in range(8)), *itertools.combinations(range(8), 2)]
    checked = 0
    for faults in itertools.product(Fault, repeat=3):
        for crash_at in crashes:
            believed, real, _ = play(faults, crash_at)
            assert (believed, real) == (10, 10), (faults, crash_at)
            checked += 1
    assert checked == 343 * 37


@pytest.mark.parametrize("fault", [Fault.LOST_REPLY, Fault.LATE])
def test_sending_again_doubles_the_order(fault):
    assert play([fault], kind=RetryClient)[:2] == (10, 20)


def test_only_the_missing_part_is_sent():
    _, _, client = play([Fault.PARTIAL_LOST])
    assert [volume for _, _, volume in client.sends["A"]] == [10, 5]


def test_too_short_a_wait_is_dangerous_and_the_audit_sees_it():
    believed, real, client = play([Fault.LATE], settle=10)
    assert (believed, real) == (10, 20)
    client.clock.sleep(60)
    assert client.audit() == {"A/1": (0, 10)}


def test_audit_is_silent_when_all_is_well():
    _, _, client = play([Fault.LOST_REPLY, Fault.PARTIAL])
    client.clock.sleep(60)
    assert client.audit() == {}


def test_same_order_twice_is_sent_once():
    _, _, client = play([])
    assert client.execute("A", 10) == 10 and client.broker.truth("A") == 10
    with pytest.raises(ValueError):
        client.execute("A", 11)


def test_endless_refusal_stops():
    believed, real, client = play([Fault.REJECT] * 50)
    assert (believed, real) == (0, 0) and len(client.sends["A"]) == SafeClient.MAX_SENDS


def test_restart_from_a_real_file(tmp_path):
    path, clock = tmp_path / "journal.jsonl", Clock()
    faults = iter([Fault.LOST_REPLY])
    broker = FakeBroker(clock, lambda: next(faults, Fault.NONE))

    def die(name):
        if name == "no reply":
            raise Crash(name)

    with pytest.raises(Crash):
        SafeClient(broker, FileJournal(path), die).execute("A", 10)
    restarted = SafeClient(broker, FileJournal(path))
    assert restarted.unfinished() == [("A", 10)]
    assert restarted.execute("A", 10) == 10 == broker.truth("A")
    assert SafeClient(broker, FileJournal(path)).unfinished() == []


def test_half_written_last_line_is_cut_off(tmp_path):
    path = tmp_path / "journal.jsonl"
    journal = FileJournal(path)
    journal.write(kind="intent", order="A", volume=1)
    journal.close()
    with open(path, "ab") as f:
        f.write(b'{"kind": "se')
    journal = FileJournal(path)
    assert len(journal.records) == 1
    journal.write(kind="intent", order="B", volume=2)
    assert [json.loads(x)["order"] for x in path.read_text().splitlines()] == ["A", "B"]


def test_damage_in_the_middle_stops_everything(tmp_path):
    path = tmp_path / "journal.jsonl"
    path.write_text('{"kind": "intent"}\nbroken\n{"kind": "done"}\n')
    with pytest.raises(ValueError, match="line 2"):
        FileJournal(path)


def test_random_storm():
    d = run(SafeClient, orders=3000, fault_rate=0.6, crash_rate=0.05, seed=5)
    assert d.too_much == d.wrong_book == 0


def test_command_line():
    done = subprocess.run([sys.executable, "-m", "lostreply", "--orders", "300"], capture_output=True, text=True)
    assert done.returncode == 0 and "Journal and wait" in done.stdout
