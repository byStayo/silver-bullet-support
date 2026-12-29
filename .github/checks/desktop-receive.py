"""Open the verified preview with a separate standard Windows user on a disposable hosted runner."""
import ctypes
import os
from pathlib import Path
import subprocess
import sys
import tempfile

folder = Path(__file__).resolve().parent
assert sys.platform == 'win32' and __debug__
assert folder.name == 'SBProfileCheck' and folder == Path.cwd()
assert not ctypes.windll.shell32.IsUserAnAdmin(), 'Elevated check refused'
who = subprocess.check_output(['whoami.exe'], text=True).strip().split('\\')[-1]
assert who.casefold() == 'libraryqa'
def user_folder(key):
    buf=ctypes.create_unicode_buffer(1024)
    assert ctypes.windll.shell32.SHGetFolderPathW(None,key,None,0,buf)==0
    place=Path(buf.value)
    assert place.is_dir() and place.is_absolute()
    return place
home=user_folder(40)
local=user_folder(28)
roaming=user_folder(26)
assert home.name.casefold().startswith('libraryqa') and local.is_relative_to(home) and roaming.is_relative_to(home)
app=Path(os.environ['ProgramFiles'])/'Silver Bullet'
python=app/'python'/'python.exe'
assert python.samefile(sys.executable)
print('Standard profile and non-administrator access verified before launching the installed app.',flush=True)
safe={k:v for k,v in os.environ.items() if k.upper() in ('ALLUSERSPROFILE','COMPUTERNAME','SYSTEMDRIVE','SYSTEMROOT','PUBLIC','PATHEXT','COMSPEC','COMMONPROGRAMFILES','COMMONPROGRAMFILES(X86)','PROGRAMFILES','PROGRAMFILES(X86)','PROGRAMW6432','PROGRAMDATA','APPDATA','WINDIR','PROCESSOR_ARCHITECTURE','NUMBER_OF_PROCESSORS','OS','USERDOMAIN','PATH')}
args=sys.argv[1:]
assert [v.lower() for v in args]==['true','bystayo/silver-bullet-support','bystayo','bystayo']
safe.update(dict(zip(('GITHUB_ACTIONS','GITHUB_REPOSITORY','GITHUB_ACTOR','GITHUB_TRIGGERING_ACTOR'),args,strict=True)))
safe.update(LOCALAPPDATA=str(local),APPDATA=str(roaming),USERPROFILE=str(home),USERNAME=who,HOME=str(home),HOMEDRIVE=home.drive,HOMEPATH=str(home)[2:])
with tempfile.TemporaryDirectory(prefix='Testing-',dir=local) as work:
    safe.update(TMP=work,TEMP=work,RUNNER_TEMP=work)
    for script,mode in [('desktop-smoke.py','1.2.3'),('library-check.py','installed')]:
        print('Profile check',script,flush=True)
        proc=subprocess.run([str(python),'-B','-u',str(folder/script),str(app),mode],env=safe,cwd=work,timeout=475)
        if proc.returncode:
            print('Normal usage failure',script,proc.returncode,flush=True)
            raise SystemExit(1)
print('Ordinary access passed for the installed Library and private movie.',flush=True)
