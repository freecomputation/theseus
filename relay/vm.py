"""Disposable guests. No guest is given a disk, network or host mount."""
import os
import select
import subprocess
import time


class VM:
    def __init__(self, base, osname):
        self.name = osname
        args = ['qemu-system-x86_64', '-machine', 'pc', '-accel', 'tcg',
                '-cpu', 'max', '-smp', '1', '-m', '384M', '-nodefaults',
                '-display', 'none', '-monitor', 'none', '-nic', 'none',
                '-no-reboot', '-serial', 'stdio', '-kernel']
        if osname == 'T':
            args += [str(base/'theseus.elf')]
        else:
            args += [str(base/'vmlinuz'), '-initrd', str(base/'initrd'),
                     '-append', 'console=ttyS0,115200 rdinit=/init panic=-1 quiet loglevel=1 nokaslr']
        self.p = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0)
        self.buf = b''
        try:
            deadline = time.monotonic()+90
            while True:
                line = self.line(deadline)
                if ((osname == 'T' and line == 'THESEUS') or
                        (osname == 'L' and line.startswith('LINUX '))):
                    print('BOOT', line, flush=True)
                    break
                print('boot:', line[:120], flush=True)
        except BaseException:
            self.stop()
            raise

    def line(self, deadline=None):
        deadline = deadline or time.monotonic()+8
        while b'\n' not in self.buf:
            if not select.select([self.p.stdout], [], [], max(0, deadline-time.monotonic()))[0]:
                raise TimeoutError(self.name, self.buf[:120])
            block = os.read(self.p.stdout.fileno(), 2048)
            if not block:
                raise EOFError(self.name, self.buf)
            self.buf += block
            if len(self.buf)>8192:
                raise ValueError('oversize reply')
        raw,self.buf = self.buf.split(b'\n',1)
        return raw.decode('ascii', 'replace').strip()

    def ask(self, cmd):
        self.p.stdin.write(cmd.encode())
        return self.line()

    def stop(self):
        if self.p.poll() is None:
            self.p.kill()
        self.p.wait(timeout=5)
        self.p.stdin.close()
        self.p.stdout.close()
