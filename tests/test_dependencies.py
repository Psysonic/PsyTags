"""The ONNX Runtime packages per platform: each system gets one runtime, and the WebGPU plugin
only where an onnxruntime build new enough for it exists."""
import importlib.util
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

PLATFORMS = {
    "windows": {"sys_platform": "win32", "platform_machine": "AMD64"},
    "linux": {"sys_platform": "linux", "platform_machine": "x86_64"},
    "mac-arm": {"sys_platform": "darwin", "platform_machine": "arm64"},
    "mac-intel": {"sys_platform": "darwin", "platform_machine": "x86_64"},
}


@unittest.skipUnless(importlib.util.find_spec("packaging"), "needs the packaging module")
class OnnxRuntimeTests(unittest.TestCase):
    def _wanted(self, platform: str) -> dict[str, str]:
        from packaging.requirements import Requirement
        deps = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["dependencies"]
        found = {}
        for line in deps:
            req = Requirement(line)
            if req.name.startswith("onnxruntime") and (req.marker is None or req.marker.evaluate(PLATFORMS[platform])):
                self.assertNotIn(req.name, found, f"{req.name} twice on {platform}")
                found[req.name] = str(req.specifier)
        return found

    def test_windows_uses_directml(self):
        self.assertEqual(set(self._wanted("windows")), {"onnxruntime-directml"})

    def test_linux_and_apple_silicon_get_webgpu(self):
        for platform in ("linux", "mac-arm"):
            with self.subTest(platform):
                wanted = self._wanted(platform)
                self.assertEqual(set(wanted), {"onnxruntime", "onnxruntime-ep-webgpu"})
                self.assertIn(">=1.24.4", wanted["onnxruntime"])

    def test_intel_macs_get_a_runtime_that_exists_for_them(self):
        # the last onnxruntime with a build for Intel Macs is 1.23.2
        from packaging.version import Version
        from packaging.specifiers import SpecifierSet
        wanted = self._wanted("mac-intel")
        self.assertEqual(set(wanted), {"onnxruntime"})
        self.assertIn(Version("1.23.2"), SpecifierSet(wanted["onnxruntime"]))


if __name__ == "__main__":
    unittest.main()
