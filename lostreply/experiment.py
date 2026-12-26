"""Give every client the same orders and the same random seeds, and count the damage."""
import random
from dataclasses import dataclass

from .broker import Clock, FakeBroker, Fault
from .clients import AskOnceClient, Crash, RetryClient, SafeClient
from .journal import MemoryJournal

FAULTS = [f for f in Fault if f is not Fault.NONE]


@dataclass
class Damage:
    orders: int = 0
    too_much: int = 0      # more was executed than wanted
    too_little: int = 0    # less was executed than wanted
    wrong_book: int = 0    # the client believes something that is not true
    seconds: float = 0.0   # simulated time per order


def run(kind, orders=2000, fault_rate=0.2, crash_rate=0.01, latest=20.0, seed=0, volume=10, settle=30.0):
    total = Damage(orders)
    for n in range(orders):
        rng = random.Random(f"{seed}-{n}")      # same seeds for every client
        clock = Clock()
        broker = FakeBroker(
            clock,
            lambda: rng.choice(FAULTS) if rng.random() < fault_rate else Fault.NONE,
            late_by=lambda: rng.uniform(0, latest))
        crash_rng = random.Random(f"crash-{seed}-{n}")

        def checkpoint(name):
            if crash_rng.random() < crash_rate:
                raise Crash(name)

        journal, extra = MemoryJournal(), {"settle": settle} if kind is SafeClient else {}
        while True:
            try:
                believed = kind(broker, journal, checkpoint, **extra).execute(f"order{n}", volume)
                break
            except Crash:
                clock.sleep(2.0)                 # restart
        real = broker.truth(f"order{n}")
        total.too_much += real > volume
        total.too_little += real < volume
        total.wrong_book += real != believed
        total.seconds += clock.now / orders
    return total


CLIENTS = {"Send again": RetryClient, "Look once, then send again": AskOnceClient, "Journal and wait": SafeClient}
