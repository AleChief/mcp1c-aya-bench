"""Release integrity: what bench fetch keeps and what verify() lets through. No network: downloads are faked."""
from __future__ import annotations

import hashlib
import re
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from bench import env, fetch  # noqa: E402


class PypiPinsTest(unittest.TestCase):
    def test_pypi_releases_install_from_hashed_requirements(self):
        for path in sorted((ROOT / "servers").glob("*/server.yaml")):
            for ver, v in env.load_yaml(path)["versions"].items():
                if not v.get("pypi"):
                    continue
                with self.subTest(server=path.parent.name, version=ver):
                    self.assertTrue(v.get("requirements"), "a PyPI release needs a requirements file with hashes")
                    text = (path.parent / v["requirements"]).read_text(encoding="utf-8")
                    name, want = v["pypi"].split("==")
                    pins = fetch.pins(path.parent.name, v)
                    self.assertEqual(pins.get(name), want)
                    blocks = re.split(r"\n(?=[A-Za-z0-9])", text.split("\n\n", 1)[1].strip())
                    self.assertEqual(len(blocks), len(pins))
                    for b in blocks:
                        self.assertRegex(b, r"--hash=sha256:[0-9a-f]{64}")


class ReleaseFilesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cache = Path(self.tmp.name)
        self.archive = self.cache / "src.zip"
        with zipfile.ZipFile(self.archive, "w") as z:
            z.writestr("tool.exe", b"MZ program")
            z.writestr("lib/data.bin", b"data")
        digest = hashlib.sha256(self.archive.read_bytes()).hexdigest()
        self.versions = {"1.0": {"url": "https://example.invalid/r/src.zip", "sha256": digest, "exe": "tool.exe"},
                         "2.0": {"agent": {"files": [{"url": "https://example.invalid/r/rules.md", "sha256": "0" * 64}]}}}
        self.patches = [mock.patch.object(env, "machine", return_value={"bin_cache": str(self.cache)}),
                        mock.patch.object(env, "manifest", return_value={"versions": self.versions})]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def test_archive_is_unpacked_in_full_or_not_trusted(self):
        d = fetch.release_dir("srv", "1.0")
        d.mkdir(parents=True)
        (d / "src.zip").write_bytes(self.archive.read_bytes())   # already downloaded: no network
        fetch.fetch("srv", "1.0")
        fetch.verify("srv", "1.0")
        (d / fetch.UNPACKED).unlink()          # unpacking interrupted before the last file
        (d / "lib" / "data.bin").unlink()
        with self.assertRaisesRegex(fetch.IntegrityError, "not unpacked completely"):
            fetch.verify("srv", "1.0")
        fetch.fetch("srv", "1.0")
        self.assertEqual((d / "lib" / "data.bin").read_bytes(), b"data")

    def test_agent_file_with_a_wrong_sum_is_not_kept(self):
        def download(url, dest):
            Path(dest).write_bytes(b"something else")
        with mock.patch.object(fetch.urllib.request, "urlretrieve", side_effect=download):
            with self.assertRaises(fetch.IntegrityError):
                fetch.fetch_agent("srv", "2.0")
        self.assertEqual(list(fetch.agent_dir("srv", "2.0").iterdir()), [])


if __name__ == "__main__":
    unittest.main()
