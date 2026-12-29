"""Run the native Library and setup checks as the distinct standard user created on the disposable VM."""
import csv
import ctypes
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import winreg
def stage(text):
    print('Check stage',text,flush=True)
def require(condition, reason):
    if not condition:
        raise RuntimeError(reason)
stage('Checking test folder and access')
folder=Path(__file__).resolve().parent
require(sys.platform=='win32' and __debug__ and folder.name.casefold()=='sbprofilecheck','QA folder')
os.chdir(folder)
require(not ctypes.windll.shell32.IsUserAnAdmin(),'Administrator access detected')
labels=sys.argv[1:5]
require([x.lower() for x in labels]==['true','bystayo/silver-bullet-support','bystayo','bystayo'],'Runner identity')
out=subprocess.check_output([str(Path(os.environ['SystemRoot'])/'System32'/'whoami.exe'),'/user','/fo','csv','/nh'], text=True)
name,sid=next(csv.reader(out.splitlines()))
require(name.split('\\')[-1].casefold()=='libraryqa' and sid==sys.argv[5] and sid.startswith('S-1-5-21-'),'Different test account')
stage('Distinct standard account verified')
profile_key='SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\ProfileList\\'+sid
with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,profile_key,0,winreg.KEY_READ|winreg.KEY_WOW64_64KEY) as k:
    home=Path(os.path.expandvars(winreg.QueryValueEx(k,'ProfileImagePath')[0])).resolve()
require(home.is_dir() and home.name.casefold().startswith('libraryqa'),'New OS profile missing')
local,roaming=(home/'AppData'/s for s in ('Local','Roaming'))
for d in [local,roaming]:
    require(d.resolve().is_relative_to(home),'Unexpected user folder')
    d.mkdir(parents=True,exist_ok=True)
app=Path(sys.executable).resolve().parents[1]
require(app.name=='Silver Bullet' and (app/'Silver Bullet.exe').is_file(),'Incorrect installation')
python=app/'python'/'python.exe'
require(python.samefile(sys.executable),'Wrong Python')
print('Standard profile and non-administrator access verified before launching the installed app.',flush=True)
safe={k:v for k,v in os.environ.items() if k.upper() in ('ALLUSERSPROFILE','COMPUTERNAME','SYSTEMDRIVE','SYSTEMROOT','PUBLIC','PATHEXT','COMSPEC','COMMONPROGRAMFILES','COMMONPROGRAMFILES(X86)','PROGRAMFILES','PROGRAMFILES(X86)','PROGRAMW6432','PROGRAMDATA','WINDIR','PROCESSOR_ARCHITECTURE','NUMBER_OF_PROCESSORS','OS','USERDOMAIN','PATH')}
safe.update(dict(zip(('GITHUB_ACTIONS','GITHUB_REPOSITORY','GITHUB_ACTOR','GITHUB_TRIGGERING_ACTOR'),labels,strict=True)))
safe.update(LOCALAPPDATA=str(local),APPDATA=str(roaming),USERPROFILE=str(home),USERNAME='LibraryQA',HOME=str(home),HOMEDRIVE=home.drive,HOMEPATH=str(home)[2:],ProgramFiles=str(app.parent))
private=local/'SBProof'
require(not private.exists() and private.resolve().parent==local.resolve(),'Existing proof')
private.mkdir()
with tempfile.TemporaryDirectory(prefix='Testing-',dir=local) as work:
    safe.update(TMP=work,TEMP=work,RUNNER_TEMP=work)
    for script,mode in [('library-check.py','installed')]:
        print('Profile check',script,flush=True)
        proc=subprocess.run([str(python),'-B','-u',str(folder/script),str(app),mode],env=safe,cwd=work,timeout=475)
        if proc.returncode:
            print('Normal usage failure',script,proc.returncode,flush=True)
            raise SystemExit(1)
print('Ordinary access passed for all-source recovery, selection and the kept movie.',flush=True)
