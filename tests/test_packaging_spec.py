"""What the Linux package leaves to the system."""
import ast
import unittest
from pathlib import Path

SPEC = Path(__file__).resolve().parent.parent / "packaging" / "psytags.spec"


def system_libs() -> tuple[str, ...]:
    for node in ast.walk(ast.parse(SPEC.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "SYSTEM_LIBS":
            return ast.literal_eval(node.value)
    raise AssertionError("no SYSTEM_LIBS in the spec")


class SystemLibsTests(unittest.TestCase):
    def test_the_c_runtime_of_the_system_is_used(self):
        # an older libstdc++ in the package keeps the Vulkan drivers of a newer system from loading
        for name in ("libstdc++.so.6", "libgcc_s.so.1"):
            with self.subTest(name):
                self.assertTrue(name.startswith(system_libs()))

    def test_the_fonts_of_the_system_are_used(self):
        # Expat too: a newer fontconfig needs functions an older one in the package does not have
        for name in ("libfontconfig.so.1", "libfreetype.so.6", "libexpat.so.1"):
            with self.subTest(name):
                self.assertTrue(name.startswith(system_libs()))


if __name__ == "__main__":
    unittest.main()
