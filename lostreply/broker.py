"""A fake broker that fails on request. Time is simulated, so nothing really waits.

Like many real ones, this broker does NOT refuse a second copy of an order. It only
stores the text tag sent with each order and lets the client look tags up later.
"""
from dataclasses import dataclass
from enum import Enum


class Fault(Enum):
    NONE = "normal"
    LOST_REPLY = "executed, but the answer is lost"
    LOST_REQUEST = "never arrived, no answer"
    LATE = "executed after the client stopped waiting"
    PARTIAL = "half filled, answer arrives"
    PARTIAL_LOST = "half filled, answer lost"
    REJECT = "refused, answer arrives"


class NoReply(Exception):
    """The client waited for the full timeout. The order may or may not exist."""


class Clock:
    def __init__(self):
        self.now = 0.0

    def sleep(self, seconds):
        self.now += seconds


@dataclass(frozen=True)
class Fill:
    tag: str
    volume: int      # whole units, never floating point
    visible_at: float


class FakeBroker:
    EXECUTION = 0.2  # seconds until a normal order is executed
    LIST_LAG = 1.0   # seconds until a fill appears in the order list

    def __init__(self, clock, next_fault, late_by=lambda: 10.0):
        self.clock, self.next_fault, self.late_by = clock, next_fault, late_by
        self.fills = []

    def send(self, tag, volume, timeout):
        """Return the filled volume, or raise NoReply."""
        fault = self.next_fault()
        if fault is Fault.REJECT:
            self.clock.sleep(self.EXECUTION)
            return 0
        half = fault in (Fault.PARTIAL, Fault.PARTIAL_LOST)
        filled = max(1, volume // 2) if half else volume
        if fault is not Fault.LOST_REQUEST:
            delay = timeout + self.late_by() if fault is Fault.LATE else self.EXECUTION
            self.fills.append(Fill(tag, filled, self.clock.now + delay + self.LIST_LAG))
        if fault in (Fault.NONE, Fault.PARTIAL):
            self.clock.sleep(self.EXECUTION)
            return filled
        self.clock.sleep(timeout)
        raise NoReply(tag)

    def filled(self, tag):
        """What the order list shows NOW for this tag. It can be behind the truth."""
        return sum(f.volume for f in self.fills if f.tag == tag and f.visible_at <= self.clock.now)

    def truth(self, order_id):
        """For the referee only: everything that was or will be executed for one order."""
        return sum(f.volume for f in self.fills if f.tag.split("/")[0] == order_id)
