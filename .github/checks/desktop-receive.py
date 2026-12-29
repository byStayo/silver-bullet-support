"""Confirm that the installed application runs with only normal Windows rights."""
import ctypes
import os
import subprocess
import sys
from pathlib import Path

folder = Path(__file__).resolve().parent
assert sys.platform == 'win32' and __debug__
assert folder.name == 'SBOrdinaryProfile' and folder == Path.cwd()
assert not os.environ.get('GH_TOKEN')
assert not ctypes.windll.shell32.IsUserAnAdmin(), 'Elevated check refused'
print('Basic User status confirmed before launching the desktop software.', flush=True)
app = Path(os.environ['ProgramFiles']) / 'Silver Bullet'
python = app / 'python' / 'python.exe'
assert python.samefile(sys.executable)
for script, mode in [('desktop-smoke.py','1.2.3'), ('library-check.py','installed')]:
    run = subprocess.run([str(python), '-B', '-u', str(folder / script), str(app), mode], timeout=450)
    if run.returncode:
        print('Normal usage failure', script, run.returncode, flush=True)
        raise SystemExit(1)
print('Ordinary access passed for the installed Library and private movie.', flush=True)
