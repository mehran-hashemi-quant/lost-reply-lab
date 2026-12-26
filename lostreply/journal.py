"""The memory that must survive a crash: one JSON record per line, append only."""
import json
import os


class MemoryJournal:
    """Survives a simulated crash because the test keeps the object."""

    def __init__(self):
        self.records = []

    def write(self, **record):
        self.records.append(record)


class FileJournal:
    def __init__(self, path):
        self.path = path
        self.records, good_bytes = self._read()
        self._file = open(path, "ab")
        if self._file.tell() != good_bytes:   # cut off a half-written last line
            self._file.truncate(good_bytes)

    def _read(self):
        if not os.path.exists(self.path):
            return [], 0
        records, good = [], 0
        with open(self.path, "rb") as f:
            lines = f.readlines()
        for i, line in enumerate(lines):
            try:
                if not line.endswith(b"\n"):
                    raise ValueError("no line end")
                records.append(json.loads(line))
            except ValueError:
                if i == len(lines) - 1:
                    break
                raise ValueError(f"journal damaged at line {i + 1}; refusing to trade") from None
            good += len(line)
        return records, good

    def write(self, **record):
        self._file.write(json.dumps(record).encode() + b"\n")
        self._file.flush()
        os.fsync(self._file.fileno())         # on disk before the next step starts
        self.records.append(record)

    def close(self):
        self._file.close()
