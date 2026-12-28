from __future__ import annotations

import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class SecurityEntrypointTests(unittest.TestCase):
    def test_legacy_google_delivery_entrypoint_fails_closed_without_echo(self):
        secret = "SYNTHETIC-OAUTH-DO-NOT-ECHO"
        env = dict(os.environ, GOOGLE_SHEETS_OAUTH=secret, GOOGLE_DRIVE_OAUTH=secret)
        result = subprocess.run([sys.executable, str(ROOT / "scripts/a3_delivery_cli.py"), "plan"],
                                capture_output=True, text=True, env=env, check=False)
        self.assertEqual(result.returncode, 2)
        self.assertNotIn(secret, result.stdout + result.stderr)
        self.assertIn("CONNECTOR_HANDOFF_REQUIRED", result.stderr)

    def test_legacy_readiness_entrypoint_fails_closed_without_echo(self):
        secret = "SYNTHETIC-OAUTH-DO-NOT-ECHO"
        env = dict(os.environ, GOOGLE_SHEETS_OAUTH=secret, GOOGLE_DRIVE_OAUTH=secret)
        result = subprocess.run([sys.executable, str(ROOT / "scripts/a3_cloud_readiness.py")],
                                capture_output=True, text=True, env=env, check=False)
        self.assertEqual(result.returncode, 2)
        self.assertNotIn(secret, result.stdout + result.stderr)
        self.assertIn("CONNECTOR_REQUIRED", result.stderr)


if __name__ == "__main__":
    unittest.main()
