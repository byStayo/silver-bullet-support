from pathlib import Path
import sys,os,hashlib,json,zipfile,io,tempfile,subprocess,shutil,unittest,wave
from unittest.mock import Mock
assert __debug__ and sys.platform=="win32" and os.environ.get("GITHUB_ACTIONS")=="true" and not os.environ.get("GH_TOKEN")
root=Path(os.environ["ProgramFiles"])/"Silver Bullet"
p=root/"program"
def sha(b):return hashlib.sha256(b).hexdigest()
manifest=p/"app-files.json"
r=json.loads(manifest.read_bytes())
def verify(before):
    assert len(r["files"])==624 and r["version"]=="1.2.3"
    assert all(sha((p/k).read_bytes())==v for k,v in r["files"].items())
    common={k:v for k,v in r["files"].items() if not k.startswith("tools/inspo-runtime/")}
    assert sha(json.dumps(dict(version="1.2.3",files=common),sort_keys=True).encode())==before
verify("f0ac41962eb4b17199039a49414d12f47f8169cdb5d7d4c25ab967c81e7b1919")
kit=Path(os.environ['RUNNER_TEMP'])/'update.zip'
assert sha(kit.read_bytes())=='175f055228f7b957fe6e34015ff9484a7f79e264526977122761a7c973101271'
k="tools/cut_room_story.py"
with zipfile.ZipFile(kit) as data,zipfile.ZipFile(io.BytesIO(data.read("program.zip"))) as payload:patch=payload.read(k)
assert sha(patch)=="05c2adb72f0bfb0a76cf06ffbafa5a416d6c36ca9c0133504bb4e21020fe46ce"
(p/k).write_bytes(patch)
r["files"][k]=sha(patch)
manifest.write_text(json.dumps(r))
verify("b39f50eeff162ea92f7ebf157d421a747dbaf0941c3d0c724d827f21dc79ff59")
print("One-file candidate on disposable installed runtime. Rechecked every file.",flush=True)
sys.path.insert(0,str(p))
os.environ["PATH"]=str(root/"bin")+os.pathsep+os.environ["PATH"]
os.environ["SILVER_BULLET_MODELS"]=str(root/"helpers/models")
from tools import cut_room_story as story,cut_room_watch as watch
assert Path(story.__file__).resolve()==p/k
assert shutil.which("ffmpeg") and Path(shutil.which("ffmpeg")).resolve()==root/"bin/ffmpeg.exe"


class TakeSoundTests(unittest.TestCase):
    def test_without_a_reader_there_is_no_audition(self):
        worker = Mock()
        self.assertEqual(story.take_sounds(worker, {"story": {}}, None, Path("take.mp4")), [])
        worker.run.assert_not_called()

    def test_native_reader_still_gets_the_original_strip(self):
        worker = Mock()
        worker.run.return_value = b'[{"start":0}]'
        config = {"story": {"vision": "/helpers/CutRoomVision"}}
        self.assertEqual(story.take_sounds(worker, config, None, Path("Take A.mp4")), [{"start": 0}])
        worker.run.assert_called_once_with(["/helpers/CutRoomVision", "sound", "Take A.mp4"], timeout=120)

    def test_reader_failure_leaves_no_audio_copy_and_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            worker = Mock(LOCAL=[], ffmpeg=lambda config: ["ffmpeg"])
            def run(args, timeout):
                if args[0] == "ffmpeg":
                    Path(args[-1]).write_bytes(b"test")
                    return b""
                raise ValueError("analysis failed")
            worker.run.side_effect = run
            with self.assertRaisesRegex(ValueError, "analysis failed"):
                story.take_sounds(worker, {"story": {"vision": "CutRoomVision.EXE"}}, folder, folder / "test.mp4")
            self.assertFalse(list(folder.iterdir()))

    @unittest.skipUnless(shutil.which("ffmpeg"), "requires the media tools")
    def test_windows_reader_gets_pcm_and_the_strip_is_unchanged(self):
        from tools import cut_room_watch as watch

        with tempfile.TemporaryDirectory(prefix="Camera takes ") as tmp:
            folder = Path(tmp)
            vision = str(folder / "CutRoomVision.exe")
            config = {"ffmpeg": shutil.which("ffmpeg"), "story": {"vision": vision}}
            for source, audible in (("anullsrc=r=48000:cl=stereo", False), ("sine=f=440:r=48000", True)):
                with self.subTest(audible=audible):
                    strip = folder / ("Take B.mp4" if audible else "Take A.mp4")
                    watch.run([*watch.ffmpeg(config), "-f", "lavfi", "-i", "color=s=64x64:r=30",
                               "-f", "lavfi", "-i", source, "-t", "1", "-c:v", "mpeg4", "-c:a", "aac",
                               "-ac", "2", str(strip)])
                    original = strip.read_bytes()
                    worker = Mock(LOCAL=watch.LOCAL, ffmpeg=watch.ffmpeg)
                    copies = []
                    def run(args, timeout):
                        if args[0] != vision:
                            return watch.run(args, timeout=timeout)
                        self.assertEqual(args[1], "sound")
                        copies.append(Path(args[2]))
                        with wave.open(args[2], "rb") as audio:
                            self.assertEqual(audio.getparams()[:3], (1, 2, 16000))
                            self.assertLess(abs(audio.getnframes() - 16000), 540)
                            self.assertEqual(any(audio.readframes(audio.getnframes())), audible)
                        return b'[{"start":0,"duration":0.6,"labels":{}}]'
                    worker.run.side_effect = run
                    result = story.take_sounds(worker, config, folder, strip)
                    self.assertEqual(result, [{"start": 0, "duration": .6, "labels": {}}])
                    self.assertEqual(len(copies), 1)
                    self.assertFalse(copies[0].exists())
                    self.assertEqual(strip.read_bytes(), original)



result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(TakeSoundTests))
assert result.wasSuccessful() and result.testsRun==4 and not result.skipped
with tempfile.TemporaryDirectory() as place:
    temp=Path(place)
    file=temp/'Take with sound.mp4'
    reader=str(root/"helpers/CutRoomVision.exe")
    config={"ffmpeg":shutil.which("ffmpeg"),"story":{"vision":reader}}
    watch.run([*watch.ffmpeg(config),"-f","lavfi","-i","color=s=64x64:r=30","-f","lavfi","-i","sine=f=440:r=48000","-t","2","-c:v","libx264","-c:a","aac","-ac","2",str(file)])
    digest=sha(file.read_bytes())
    previous=subprocess.run([reader,"sound",str(file)],capture_output=True,timeout=40)
    assert previous.returncode and b'RIFF' in previous.stderr, "The original incompatibility was not reproduced"
    print("Confirmed MP4 rejected by the shipped Windows WAV reader.",flush=True)
    marks=story.take_sounds(watch,config,temp,file)
    assert len(marks)>=8 and all("labels" in x and "start" in x for x in marks)
    assert list(temp.iterdir())==[file] and sha(file.read_bytes())==digest
    print("PASS: shipped Windows sound helper read",len(marks),"windows. No change to source bytes, no leftover copy.",flush=True)
