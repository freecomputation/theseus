"""Replay the two published traces and intentionally altered copies."""
from copy import deepcopy
import json
from pathlib import Path
import re
import unittest

from relay.verify import Mismatch
from .verify import verify


class FlightTests(unittest.TestCase):
    def test_records(self):
        for directory in ("results","ungated"):
            path = Path(__file__).parent/directory
            host = (path/"host.log").read_text()
            peer = (path/"peer.log").read_text()
            obs = json.loads((path/"observer.json").read_text())
            with self.subTest(directory=directory):
                self.assertIn("100 handoffs",verify(host,peer,obs))

            def reject(label,h=host,c=peer,o=obs):
                with self.subTest(directory=directory,altered=label), self.assertRaises(Mismatch):
                    verify(h,c,o)

            for label,src,dst in (
                ("input queue"," 32 0\n"," 31 0\n"),
                ("output queue"," 69 "," 68 "),
                ("ccm","ccm 54","ccm 55"),
                ("stack accumulator"," stream "," stream 0"),
                ("execution order","order 01","order 10"),
                ("retirement","bytes 131072","bytes 1"),
                ("jump","jump 4194304","jump 2097152")
            ):
                reject(label,h=host.replace(src,dst,1))

            for label,src,dst in (
                ("application order",r" 002b"," 001b"),
                ("time reversal",r"flight-rx \d+ 002b","flight-rx 0 002b"),
                ("missing input",r"flight-tx 2 .*\n",""),
                ("FIN","fin=0","fin=1"),
                ("reconnect","syn=1","syn=2")
            ):
                reject(label,c=re.sub(src,dst,peer,count=1))

            bad = deepcopy(obs)
            bad["qmp_events"].append("RESET")
            reject("machine reset",o=bad)
            for i,label,value in ((3,"pc",0),(4,"cpl",3),(7,"image",""),(8,"slot","")):
                bad = deepcopy(obs)
                bad["samples"][0][i] = value
                reject(label,o=bad)

            bad = deepcopy(obs)
            next(e for e in bad["packets"] if e[2]=="drop")[2]="pass"
            reject("drop removed",o=bad)
            bad = deepcopy(obs)
            if obs["gated"]:
                next(e for e in bad["packets"] if e[2]=="hold")[2]="pass"
            else:
                bad["packets"][3][2]="hold"
            reject("return path gate",o=bad)
            bad = deepcopy(obs)
            bad["packets"][3][3] = bad["packets"][3][3][:-2] + "ff"
            reject("wire corruption",o=bad)
            bad = deepcopy(obs)
            bad["packets"].pop()
            reject("missing final ack",o=bad)
            bad = deepcopy(obs)
            bad["packets"].insert(1,bad["packets"][0])
            reject("second syn",o=bad)


if __name__=="__main__":
    unittest.main()
