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
assert sha(kit.read_bytes())=='218698bfbf54a3ad45d68219ae52723c71869e8e89c33d59e66a8f1c93540a55'
k="tools/cut_room_story.py"
with zipfile.ZipFile(kit) as data,zipfile.ZipFile(io.BytesIO(data.read("program.zip"))) as payload:patch=payload.read(k)
assert sha(patch)=="05c2adb72f0bfb0a76cf06ffbafa5a416d6c36ca9c0133504bb4e21020fe46ce"
(p/k).write_bytes(patch)
r["files"][k]=sha(patch)
k="web/film-timeline.css"
with zipfile.ZipFile(kit) as data,zipfile.ZipFile(io.BytesIO(data.read("program.zip"))) as payload:patch=payload.read(k)
assert sha(patch)=="b9a6c6097e7ba97a4bad6c2f04428c755ccfbaa1c4c23a679fe4c0689034fc72"
(p/k).write_bytes(patch)
r["files"][k]=sha(patch)
k="server.py"
with zipfile.ZipFile(kit) as data,zipfile.ZipFile(io.BytesIO(data.read("program.zip"))) as payload:patch=payload.read(k)
assert sha(patch)=="d43c36a856d75c4ed5cdd28228f419e319017f63ddf15649d3626fd59a6a2074"
(p/k).write_bytes(patch)
r["files"][k]=sha(patch)
k="studio/video_archive.py"
with zipfile.ZipFile(kit) as data,zipfile.ZipFile(io.BytesIO(data.read("program.zip"))) as payload:patch=payload.read(k)
assert sha(patch)=="9dc08eeda9a9db99121c17af8d553b22f4348e7e4c46e9fa72c140f2c586567d"
(p/k).write_bytes(patch)
r["files"][k]=sha(patch)
manifest.write_text(json.dumps(r))
verify("34abf2da87d837a8361cb78417347cd7085343a36830d95695552df980599780")
print("Four-file candidate on disposable installed runtime. Rechecked every file.",flush=True)

sys.path.insert(0,str(p))
import unittest.mock as mock
from studio import video_archive, verified_files
assert Path(video_archive.__file__).resolve().is_relative_to(p)
class OpenedPlayback(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "movie.mp4"
        self.original = b"registered movie"
        self.path.write_bytes(self.original)
        self.sha = hashlib.sha256(self.original).hexdigest()
        windows = mock.patch.object(video_archive.host, "WINDOWS", True)
        windows.start()
        self.addCleanup(windows.stop)

    def test_separate_creation_and_change_clocks_share_only_verified_seeks(self):
        with self.path.open("rb") as stream:
            opened = verified_files.signature(os.fstat(stream.fileno()))
            named = (*opened[:4], opened[4] + 100)
            with mock.patch.object(video_archive, "fingerprint", return_value=named):
                stream.seek(3)
                self.assertEqual(video_archive.opened_playback_digest(self.path, stream, opened), self.sha)
                self.assertEqual(stream.tell(), 0)
                if opened[1]:
                    with mock.patch.object(hashlib, "file_digest", side_effect=AssertionError("Rehashed a seek")):
                        self.assertEqual(video_archive.opened_playback_digest(self.path, stream, opened), self.sha)
            changed = (*opened[:4], named[4] + 100)
            with mock.patch.object(video_archive, "fingerprint", return_value=changed), \
                    mock.patch.object(hashlib, "file_digest", wraps=hashlib.file_digest) as measure:
                self.assertEqual(video_archive.opened_playback_digest(self.path, stream, opened), self.sha)
                measure.assert_called_once()

    def test_different_file_or_changed_stream_is_refused(self):
        with self.path.open("rb") as stream:
            stamp = verified_files.signature(os.fstat(stream.fileno()))
            for field in range(5):
                changed = list(stamp)
                changed[field] += 1
                with self.subTest(field=field), self.assertRaises(LookupError):
                    video_archive.opened_playback_digest(self.path, stream, tuple(changed))
            with mock.patch.object(video_archive, "fingerprint", side_effect=[stamp, tuple(changed)]):
                with self.assertRaises(LookupError):
                    video_archive.opened_playback_digest(self.path, stream, stamp)

    def test_rewritten_file_with_same_size_gets_measured_again(self):
        def read():
            with self.path.open("rb") as stream:
                return video_archive.opened_playback_digest(
                    self.path, stream, verified_files.signature(os.fstat(stream.fileno())))
        self.assertEqual(read(), self.sha)
        changed = b"X" + self.original[1:]
        self.path.write_bytes(changed)
        modified = self.path.stat().st_mtime_ns + 2_000_000_000
        os.utime(self.path, ns=(modified, modified))
        self.assertEqual(read(), hashlib.sha256(changed).hexdigest())



suite=unittest.defaultTestLoader.loadTestsFromTestCase(OpenedPlayback)
done=unittest.TextTestRunner(verbosity=2).run(suite)
assert done.testsRun==3 and done.wasSuccessful()
