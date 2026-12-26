"""Check direct sharing with two disposable Studios and an HTTPS phone client.

Run with the installed app's Python. Keep the gateway on loopback, give each
instance a different port and use temporary footage with matching filenames.
"""

import os
import subprocess
import sys
import tempfile
import time
from contextlib import ExitStack
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import requests

app = Path(sys.argv[1]).resolve()
bundle = app if sys.platform == "win32" else app / "Contents/Resources"
ffmpeg = bundle / "bin" / ("ffmpeg.exe" if os.name == "nt" else "ffmpeg")
os.environ["SILVER_BULLET_BUNDLE"] = str(bundle)
sys.path.insert(0, str(bundle / "program"))
from desktop import home, jobs


def wait_for(predicate, label):
    end = time.monotonic() + 150
    while not predicate():
        if time.monotonic() >= end:
            raise RuntimeError("Timed out starting " + label)
        time.sleep(0.4)


def check(response):
    response.raise_for_status()
    return response


class Desktop:
    def __init__(self, stack, root, name, port, tls, color):
        data = root / name
        os.environ["SILVER_BULLET_DATA"] = str(data)
        self.studio = data / "Studio"
        home.install(bundle / "program", self.studio)
        self.runner = jobs.Supervisor(port)
        self.runner.jobs = [
            j for j in self.runner.jobs if j.name in ("studio", "phone")
        ]
        phone = next(j for j in self.runner.jobs if j.name == "phone")
        # The gateway's reply advertises its own address on every handshake.
        # Match that address to our loopback-only listener as well as the client.
        assert phone.words[0] == "mobile_gateway.py"
        phone.words = (
            "-c",
            (
                "import runpy;from studio import phone;phone.addresses=lambda:['127.0.0.1'];"
                "runpy.run_module('mobile_gateway',run_name='__main__')"
            ),
            *phone.words[1:],
            "--listen",
            "127.0.0.1",
            "--port",
            str(tls),
        )
        phone.ready = None
        self.runner.env.update(
            SILVER_BULLET_LINK_PORT=str(tls), SILVER_BULLET_DATA=str(data)
        )
        assert jobs.free(port) and jobs.free(tls)
        stack.callback(self.runner.close)
        self.runner.start()
        self.cert = self.studio / "data/mobile/studio-identity.pem"
        wait_for(
            lambda: (
                self.runner.healthy() and self.cert.is_file() and not jobs.free(tls)
            ),
            name,
        )
        self.base = f"http://127.0.0.1:{port}"
        self.gateway = f"https://127.0.0.1:{tls}"
        self.session = stack.enter_context(requests.Session())
        self.session.trust_env = False
        self.session.headers.update(Origin=self.base)
        entry = self.run("-m", "desktop.entry", str(port))
        self.post("/api/session", entry=entry)
        self.post("/api/desktop", action="name", name=name, studio=name)
        src = root / (name + " footage")
        src.mkdir()
        source = src / "IMG_0001.mp4"
        subprocess.run(
            [
                str(ffmpeg),
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                f"color=c={color}:s=320x480:d=2",
                "-c:v",
                "libx264",
                str(source),
            ],
            check=True,
            timeout=40,
        )
        self.content = source.read_bytes()
        self.post("/api/desktop", action="add-folder", path=str(src))
        wait_for(lambda: len(self.rows()) == 1, "first source")
        assert (
            check(
                self.session.get(self.base + self.rows()[0]["url"], timeout=30)
            ).content
            == self.content
        )

    def run(self, *args, stdin=None):
        return subprocess.check_output(
            [sys.executable, "-B", *args],
            input=stdin,
            cwd=self.studio,
            env=self.runner.env,
            text=True,
            timeout=170,
        ).strip()

    def link(self, command, stdin=None):
        # The installed link API normally advertises a LAN address. Keep both
        # peers inside this process's test machine and use the assigned ports.
        code = (
            "from desktop import linked; from studio import host, phone;"
            'host.network_address=lambda:"127.0.0.1";phone.addresses=lambda:["127.0.0.1"];'
        )
        return self.run("-c", code + command, stdin=stdin)

    def post(self, route, **values):
        return check(
            self.session.post(self.base + route, json=values, timeout=50)
        ).json()

    def rows(self):
        return check(
            self.session.get(self.base + "/api/footage?view=sources", timeout=45)
        ).json()["rows"]


def main():
    with (
        tempfile.TemporaryDirectory(prefix="Silver Bullet link ") as folder,
        ExitStack() as stack,
    ):
        root = Path(folder)
        a = Desktop(stack, root, "North", 48861, 48862, "red")
        pair = a.post("/api/phone-pair")
        code = parse_qs(urlsplit(pair["url"]).query)["code"][0]
        mobile = stack.enter_context(requests.Session())
        mobile.trust_env = False
        mobile.verify = str(a.cert)
        result = check(
            mobile.post(a.gateway + "/v1/pair", json={"code": code}, timeout=30)
        )
        mobile.headers.update(Authorization="Bearer " + result.json()["token"])

        def rows():
            return check(
                mobile.get(a.gateway + "/api/footage?view=sources", timeout=50)
            ).json()["rows"]

        check(
            mobile.post(
                a.gateway + "/api/upload?cut_room=1&brand=california&name=Phone.mp4",
                data=a.content,
                headers={"Content-Type": "application/octet-stream"},
                timeout=40,
            )
        )
        wait_for(lambda: len(rows()) == 2, "phone clip")
        original = {r["id"] for r in rows()}
        b = Desktop(stack, root, "South", 48863, 48864, "blue")
        assert a.content != b.content
        # A local entry can be played before its index for sharing is ready.
        for desktop, expected in ((a, 2), (b, 1)):
            wait_for(
                lambda d=desktop, n=expected: (
                    int(d.link("print(len(linked.listing()))")) == n
                ),
                "shareable footage",
            )
        invite = a.link('print(linked.code()["code"])')
        b.link("phone.PORT=48862;linked.join(input())", stdin=invite + "\n")
        a.link("linked.look()")
        b.link("linked.look()")
        counts = (len(rows()), len(a.rows()), len(b.rows()))
        print("Phone and desktop counts", counts)
        if counts != (3, 3, 3):
            for desktop in (a, b):
                print(
                    desktop.link(
                        "print([(x['online'],x['clips'],x['new']) for x in linked.shown()]);print('remote entries',len(linked.library().rows('drives')))"
                    )
                )
        assert counts == (3, 3, 3)
        print("Same-named camera clips and a phone upload available on both computers")
        peer = next(r for r in rows() if r["id"] not in original)
        media = a.gateway + peer["url"]
        assert check(mobile.get(media, timeout=50)).content == b.content
        part = mobile.get(media, headers={"Range": "bytes=50-90"}, timeout=50)
        assert part.status_code == 206 and part.content == b.content[50:91]
        assert part.headers["Content-Range"] == f"bytes 50-90/{len(b.content)}"
        assert (
            check(mobile.get(a.gateway + peer["poster"], timeout=45)).content[:2]
            == b"\xff\xd8"
        )
        assert (
            mobile.get(
                media, headers={"Range": "bytes=99999999-"}, timeout=30
            ).status_code
            == 416
        )
        assert requests.get(media, verify=str(a.cert), timeout=30).status_code in (
            401,
            403,
        )
        print("Remote original, range, poster, invalid ranges and authorization passed")
        a.link("linked.leave(next(iter(linked.peers())))")
        assert {r["id"] for r in rows()} == original
        assert mobile.get(media, timeout=30).status_code == 404
        print("Disconnection removed the remote clip and preserved both local entries")


if __name__ == "__main__":
    main()
