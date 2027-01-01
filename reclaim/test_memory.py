"""Exercise the physical reader itself in addition to mutating the saved evidence."""
import unittest

from . import memory as ram


class Readback(unittest.TestCase):
    def test_partition(self):
        intervals = sorted((*ram.SPANS,
                            (ram.ACTIVE,ram.ACTIVE+ram.PAGES*ram.PAGE),
                            (ram.TASK,ram.TASK+5*ram.PAGE)))
        cursor = 1<<20
        for start,end in intervals:
            self.assertEqual(start,cursor)
            self.assertGreater(end,start)
            self.assertEqual(end%ram.PAGE,0)
            cursor = end
        self.assertEqual(cursor,256<<20)

    def test_catches_last_word(self):
        zero = memoryview(bytes(ram.CHUNK))
        observed = []

        def read(addr, size):
            self.assertGreater(size,0)
            self.assertLessEqual(size,ram.CHUNK)
            observed.append((addr,addr+size))
            if addr+size==256<<20:
                return bytes(size-4)+b"\x01\0\0\0"
            return zero[:size]

        with self.assertRaisesRegex(ValueError,"residue"):
            ram.sample_after(read)
        self.assertEqual(observed[-1][1],256<<20)
        self.assertEqual(sum(b-a for a,b in observed),65115*ram.PAGE)

    def test_short_read(self):
        with self.assertRaisesRegex(ValueError,"short physical"):
            ram.scan(lambda addr,n: bytes(n-1))

    def test_refuse_non_ram_roots_before_read(self):
        cpu = {"HLT":1,"CR0":1<<31}
        samples = {"parked":[0,[{},cpu]]}
        for root in (0,ram.ACTIVE,ram.TASK,256<<20,0xfee00000):
            cpu["CR3"] = root | 7
            with self.assertRaisesRegex(ValueError,"outside"):
                ram.sample_before(samples,lambda *_: self.fail("unexpected read"))

    def test_cr3_low_bits(self):
        cpu = {"HLT":1,"CR0":1<<31,"CR3":(32<<20)|7}
        self.assertEqual(ram.root_address({"parked":[0,[{},cpu]]}),32<<20)
