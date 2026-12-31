"""Unit tests for the two-report protocol, using prefixes of bridge traces.

These tests exercise wire framing independently of CPU retirement. They do
not run a VM or produce evidence for a retirement trial.
"""
from copy import deepcopy
import json
from pathlib import Path
import unittest

from bridge.verify import snapshots
from bridge.wire_verify import verify_stream as verify_bridge
from flight.run import parts
from retirecpu.peer import verify_stream


class RetireCPUTests(unittest.TestCase):
    def test_two_reports(self):
        results = Path(__file__).resolve().parents[1]/"bridge/results"
        for path in (results/"tcp-107.json", results/"tcp-117.json"):
            data = json.loads(path.read_text())
            states = tuple(snapshots(data["initial"], bytes.fromhex(data["nonce"])))
            full = data["peer"]
            expected, journal, port, gaps = verify_bridge(full, states)
            records = [s.replace("bridge-wire ", "retirecpu-wire ") for s in expected[:2]]
            # Reuse all original wire bytes up to the first NetBSD payload.
            cut = next(i for i, row in enumerate(full["packets"])
                       if parts(bytes.fromhex(row[3]))[-1].startswith(b"3 netbsd "))
            client = full["client"]
            end = next(i for i, line in enumerate(client) if line.startswith("witness-rx 3 "))
            lines = [s.replace("start bridge", "start retirecpu") for s in client[:end]]
            peer = {"client": lines + [client[-2], "witness-pass 2"],
                    "packets": full["packets"][:cut]}
            pair = states[:2]
            with self.subTest(capture=path.name):
                self.assertEqual(verify_stream(peer, pair), (records, journal, port, gaps[:1]))
                with self.assertRaises(ValueError):
                    verify_stream(full, pair)
                with self.assertRaises(ValueError):
                    verify_bridge(peer, states)
                with self.assertRaises(ValueError):
                    verify_stream(peer, (states[0], states[2]))
                for fault in ("missing ack", "extra syn", "third report", "wrong role"):
                    bad = deepcopy(peer)
                    frames = bad["packets"]
                    if fault == "missing ack":
                        frames.pop()
                    elif fault == "extra syn":
                        frames.append([frames[-1][0], *frames[0][1:]])
                    elif fault == "third report":
                        frames.extend(full["packets"][cut:])
                    else:
                        bad["client"] = [s.replace("2 theseus ", "2 netbsd ")
                                         for s in bad["client"]]
                    with self.subTest(fault=fault), self.assertRaises(ValueError):
                        verify_stream(bad, pair)


if __name__ == "__main__":
    unittest.main()
