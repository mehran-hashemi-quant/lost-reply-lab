"""Three ways to handle silence. All offer execute(order_id, volume) -> known filled volume."""
from .broker import NoReply


class Crash(Exception):
    """The program died here."""


class _Client:
    TIMEOUT = 5.0
    MAX_SENDS = 6

    def __init__(self, broker, journal=None, checkpoint=lambda name: None):
        self.broker, self.clock = broker, broker.clock
        self.journal, self.checkpoint = journal, checkpoint


class RetryClient(_Client):
    """No answer? Send again."""

    def execute(self, order_id, volume):
        for n in range(1, self.MAX_SENDS + 1):
            self.checkpoint("before send")
            try:
                filled = self.broker.send(f"{order_id}/{n}", volume, self.TIMEOUT)
            except NoReply:
                continue
            self.checkpoint("after send")
            if filled:
                return filled
        return 0


class AskOnceClient(_Client):
    """No answer? Look at the order list once. Not there? Send again."""

    def execute(self, order_id, volume):
        for n in range(1, self.MAX_SENDS + 1):
            tag = f"{order_id}/{n}"
            self.checkpoint("before send")
            try:
                filled = self.broker.send(tag, volume, self.TIMEOUT)
            except NoReply:
                filled = self.broker.filled(tag)
            self.checkpoint("after send")
            if filled:
                return filled
        return 0


class SafeClient(_Client):
    """No answer means UNKNOWN. Write first, then find out, and only then decide.

    1. The intent and every send are written to the journal before they happen.
    2. After silence, nothing is sent until the answer is found or `settle` seconds
       have passed since that send.
    3. Only the missing volume is sent again.
    4. After a crash the same call continues from the journal.
    """
    POLL = 1.0

    def __init__(self, broker, journal, checkpoint=lambda name: None, settle=30.0):
        super().__init__(broker, journal, checkpoint)
        self.settle = settle
        self.sends, self.results, self.done, self.volumes = {}, {}, {}, {}
        for record in journal.records:
            self._apply(record)

    def _apply(self, r):
        kind = r["kind"]
        if kind == "intent":
            self.volumes[r["order"]] = r["volume"]
            self.sends[r["order"]] = []
        elif kind == "send":
            self.sends[r["order"]].append((r["tag"], r["time"], r["volume"]))
        elif kind == "result":
            self.results[r["tag"]] = r["filled"]
        elif kind == "done":
            self.done[r["order"]] = r["filled"]

    def _record(self, **r):
        self.journal.write(**r)
        self._apply(r)

    def unfinished(self):
        """Orders to continue after a restart."""
        return [(o, v) for o, v in self.volumes.items() if o not in self.done]

    def execute(self, order_id, volume):
        if self.volumes.get(order_id, volume) != volume:
            raise ValueError(f"{order_id} was already used for another volume")
        if order_id in self.done:
            return self.done[order_id]
        if order_id not in self.volumes:
            self._record(kind="intent", order=order_id, volume=volume)
        self.checkpoint("intent written")
        while True:
            sends = self.sends[order_id]
            for tag, sent_at, asked in sends:
                if tag not in self.results:
                    self._record(kind="result", tag=tag, filled=self._find_out(tag, sent_at, asked))
            filled = sum(self.results[tag] for tag, _, _ in sends)
            if filled >= volume or len(sends) >= self.MAX_SENDS:
                break
            self._send(order_id, f"{order_id}/{len(sends) + 1}", volume - filled)
        self._record(kind="done", order=order_id, filled=filled)
        return filled

    def _send(self, order_id, tag, volume):
        self._record(kind="send", order=order_id, tag=tag, volume=volume, time=self.clock.now)
        self.checkpoint("before send")
        try:
            filled = self.broker.send(tag, volume, self.TIMEOUT)
        except NoReply:
            self.checkpoint("no reply")
            return                            # stays unknown; execute() will find out
        self.checkpoint("after send")
        self._record(kind="result", tag=tag, filled=filled)

    def _find_out(self, tag, sent_at, asked):
        """Ask until the full fill is seen or the settle time is over."""
        while True:
            filled = self.broker.filled(tag)
            if filled >= asked or self.clock.now >= sent_at + self.settle:
                return filled
            self.clock.sleep(self.POLL)

    def audit(self):
        """Compare the journal with the order list. Anything returned here needs a human."""
        return {tag: (known, self.broker.filled(tag)) for tag, known in self.results.items()
                if known != self.broker.filled(tag)}
