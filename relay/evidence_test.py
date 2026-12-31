"""Regression checks against the published warm and cold serial captures."""
import gzip
import json
from pathlib import Path
import re
import unittest

from .evidence import transcript
from .verify import DISK, Mismatch


def capture(name):
    path = Path(__file__).parent / "results" / name
    meta = json.loads((path / "case.json").read_text())
    server = (path / "server.log").read_text()
    client = (path / "client.log").read_text()
    with gzip.open(path / "journal.gz") as f:
        raw = f.read(DISK + 1)
    return server, client, meta["first"], meta["warm"], raw


class TranscriptTests(unittest.TestCase):
    def test_captures_and_log_only_api(self):
        for mode in ("cold", "warm", "cold-reverse", "warm-reverse"):
            server, client, first, warm, raw = capture(mode)
            expected = transcript(server, client, first, warm)
            self.assertEqual(transcript(server, client, first, warm, raw=raw), expected)

    def test_initial_parent(self):
        for mode in ("cold", "warm", "cold-reverse", "warm-reverse"):
            server, client, first, warm, raw = capture(mode)
            for wrong in ("0" * 64, "missing"):
                changed = re.sub(r"(relay-ready 0 \S+ \S+ )\S+",
                                 lambda m: m[1] + wrong, server)
                with self.subTest(mode=mode, wrong=wrong), self.assertRaises(Mismatch):
                    transcript(changed, client, first, warm, raw=raw)

    def test_version_prefix(self):
        for mode in ("cold", "warm", "cold-reverse", "warm-reverse"):
            server, client, first, warm, raw = capture(mode)
            changed = re.sub(r"(relay-ready \d netbsd )(\d)\S+", r"\1\2", server, count=1)
            with self.assertRaisesRegex(Mismatch, "kernel release"):
                transcript(changed, client, first, warm, raw=raw)

    def test_cold_boot_order(self):
        server, client, first, warm, raw = capture("cold")
        # Keep all six boot labels in order, but move the second boot
        # ahead of the previous guest's handoff.
        changed = server.replace("theseus-boot netbsd\n", "", 1)
        changed = changed.replace("relay-next 1 ", "theseus-boot netbsd\nrelay-next 1 ", 1)
        with self.assertRaises(Mismatch):
            transcript(changed, client, first, warm, raw=raw)

    def test_missing_cold_banner(self):
        server, client, first, warm, raw = capture("cold")
        changed = re.sub(r"(?m)^Linux [^\n]+\n", "", server, count=1)
        with self.assertRaises(Mismatch):
            transcript(changed, client, first, warm, raw=raw)

    def test_warm_staging(self):
        server, client, first, warm, raw = capture("warm")
        for changed in (server.replace("csm-standby linux", "csm-standby netbsd"),
                        server + "\ntheseus-boot linux\n"):
            with self.assertRaises(Mismatch):
                transcript(changed, client, first, warm, raw=raw)

    def test_broken_connection(self):
        server, client, first, warm, raw = capture("warm")
        for changed in (client.replace("rst=0", "rst=1"),
                        client.replace("fin=0", "fin=1"),
                        client.replace("syn=1", "syn=0"),
                        client + "\nwitness-connected 192.0.2.2:1 192.0.2.1:9070\n"):
            with self.assertRaises(Mismatch):
                transcript(server, changed, first, warm, raw=raw)


if __name__ == "__main__":
    unittest.main()
