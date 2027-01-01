import sys
from pathlib import Path
from vm import VM

for name in 'TL':
    a=VM(Path(sys.argv[1]),name)
    try:
        print(a.ask('0'))
        print(a.ask('3e27862740'))
        print(a.ask('1a3270c4f388001'))
    finally:
        a.stop()
