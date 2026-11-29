"""Unit tests for Sandbox Micro-Script Validator and Executor."""
import unittest
from riko import sandbox


class TestSandbox(unittest.TestCase):
    def test_safe_math_script_execution(self):
        code = "import math\nprint(f'PI={math.pi:.2f}')\nprint(sum([x*2 for x in range(5)]))"
        res = sandbox.execute_script("test_math.py", code)
        self.assertIn("PI=3.14", res)
        self.assertIn("20", res)

    def test_forbidden_module_rejected(self):
        code = "import os\nos.system('dir')"
        is_safe, err = sandbox.validate_script(code)
        self.assertFalse(is_safe)
        self.assertIn("os", err)

        res = sandbox.execute_script("bad_script.py", code)
        self.assertIn("safety violation", res.lower())

    def test_forbidden_builtin_rejected(self):
        code = "eval('2 + 2')"
        is_safe, err = sandbox.validate_script(code)
        self.assertFalse(is_safe)
        self.assertIn("eval", err)


if __name__ == "__main__":
    unittest.main()
