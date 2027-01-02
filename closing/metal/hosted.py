"""Run the closing failure workload as native Linux processes on either ISA."""
from pathlib import Path
from platform import machine
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import run
import verify


class Native:
    """Implements only the request/response interface. There is no guest kernel."""
    def __init__(self, base, who):
        self.p = subprocess.Popen([base/who],stdin=subprocess.PIPE,stdout=subprocess.PIPE)
        expected = b'THESEUS\n' if who=='T' else b'LINUX '
        if not self.p.stdout.readline().startswith(expected):
            self.stop()
            raise RuntimeError('native banner')

    def ask(self, cmd):
        self.p.stdin.write(cmd.encode('ascii'))
        self.p.stdin.flush()
        return self.p.stdout.readline().decode('ascii').strip()

    def stop(self):
        self.p.kill()
        self.p.wait(timeout=5)
        self.p.stdin.close()
        self.p.stdout.close()


if __name__=='__main__':
    print('Native processes only, Linux',machine(),flush=True)
    path=Path(sys.argv[1])
    with TemporaryDirectory() as tmp:
        base=Path(tmp)
        subprocess.run(['rustc','--edition=2021','-C','overflow-checks=yes','-O',
                        HERE/'native.rs','-o',base/'T'],check=True)
        subprocess.run(['gcc','-O2','-Wall','-Wextra','-Werror',
                        run.ROOT/'future/init.c','-o',base/'L'],check=True)
        with patch.object(run.live,'VM',Native):
            run.run(base,path)
    import json
    wins=verify.check_failures([json.loads(line) for line in path.read_bytes().splitlines()])
    print('Native failure suite passed, 815 cases. Race winners by producer',dict(wins))
