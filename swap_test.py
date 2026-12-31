"""Fail closed before the new guest receives a work grant."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, main
from unittest.mock import Mock

from swap import Endpoint, Machine


class SwapTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        m = Machine.__new__(Machine)
        self.machine = m
        m.root = Path(tmp.name)
        self.disk = m.root/"disk"
        with self.disk.open("wb") as f:
            f.truncate(8 << 20)
        m.name = "linux"
        m.resets = []
        m.loads = 0
        m.snapshot = Mock()
        m.probe = Mock()
        m.qmp = Mock(return_value={"running": True})
        m.send = Mock()

    def rejected(self, reason):
        m = self.machine
        with self.assertRaisesRegex(RuntimeError, reason):
            Endpoint(m, "netbsd").send(1, "parent", "csm-done 2")
        m.send.assert_not_called()
        self.assertEqual(m.loads, 0)

    def test_reset(self):
        self.machine.resets.append("guest-reset")
        self.rejected("reset")

    def test_failed_probe(self):
        self.machine.probe.side_effect = RuntimeError("stale reply")
        self.rejected("stale reply")

    def test_rollback(self):
        def alter(*args):
            with self.disk.open("r+b") as f:
                f.seek(-1, 2)
                f.write(b"x")
        self.machine.snapshot.side_effect = alter
        self.rejected("disk changed")

    def test_failed_load(self):
        self.machine.snapshot.side_effect = RuntimeError("bad image")
        self.rejected("bad image")

    def test_paused_guest(self):
        self.machine.qmp.return_value = {"running": False}
        self.rejected("stop")


if __name__ == "__main__":
    main()
