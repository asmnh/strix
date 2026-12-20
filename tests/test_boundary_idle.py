"""Exercise the observation overlay with a synthetic preflight and no Docker daemon."""

import os
import selectors
import signal
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import yaml


BOUNDARY = Path(__file__).resolve().parents[1] / "containers" / "boundary"


class IdleControllerTest(unittest.TestCase):
    def setUp(self) -> None:
        overlay = yaml.safe_load((BOUNDARY / "compose.idle.yaml").read_text())
        services = overlay["services"]
        self.assertEqual(set(services), {"controller"})
        controller = services["controller"]
        self.assertEqual(set(controller), {"entrypoint", "command"})
        self.assertEqual(controller["command"], [])
        python, isolated, inline, code = controller["entrypoint"]
        self.assertEqual((python, isolated, inline), ("python3", "-I", "-c"))
        base = yaml.safe_load((BOUNDARY / "compose.yaml").read_text())
        preflight = base["services"]["controller"]["entrypoint"][-1]
        self.assertEqual(code.count(preflight), 1)
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.check = Path(tmp.name) / "check.py"
        self.args = [sys.executable, isolated, inline, code.replace(preflight, str(self.check))]

    def test_failed_preflight_exits_without_readiness(self) -> None:
        self.check.write_text("raise SystemExit(17)\n")
        result = subprocess.run(  # noqa: S603 - isolated interpreter and local fixture
            self.args, capture_output=True, timeout=5, check=False
        )
        self.assertEqual(result.returncode, 17)
        self.assertEqual(result.stdout, b"")

    def test_idle_until_stopped(self) -> None:
        self.check.write_text('if __name__ == "__main__": print("checked")\n')
        for sig in (signal.SIGTERM, signal.SIGINT):
            with (
                self.subTest(sig=sig),
                subprocess.Popen(self.args, stdout=subprocess.PIPE) as child,  # noqa: S603
                selectors.DefaultSelector() as selector,
            ):
                try:
                    assert child.stdout is not None
                    selector.register(child.stdout, selectors.EVENT_READ)
                    expected = b"checked\nPREFLIGHT PASSED - controller idle\n"
                    output = b""
                    while len(output) < len(expected):
                        self.assertTrue(selector.select(timeout=5))
                        chunk = os.read(child.stdout.fileno(), 1024)
                        self.assertTrue(chunk)
                        output += chunk
                    self.assertEqual(output, expected)
                    self.assertIsNone(child.poll())
                    child.send_signal(sig)
                    self.assertEqual(child.wait(timeout=5), 0)
                    self.assertEqual(child.stdout.read(), b"")
                finally:
                    if child.poll() is None:
                        child.kill()
