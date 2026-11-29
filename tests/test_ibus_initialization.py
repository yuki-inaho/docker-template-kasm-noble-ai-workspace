"""Check one-time IBus selection without a running desktop."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/initialize-ibus-engine.sh"
HOME_REPAIR = SCRIPT.with_name("home-repair.sh")


class IbusInitializationTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)
        self.bin = self.home / "bin"
        self.bin.mkdir()
        fake = self.bin / "ibus"
        fake.write_text('#!/bin/sh\nif [ "$2" = mozc-jp ]; then echo mozc-jp > "$HOME/engine"; else cat "$HOME/engine"; fi\n')
        fake.chmod(0o755)
        (self.home / "engine").write_text("xkb:jp::jpn\n")

    def run_init(self):
        return subprocess.run(["bash", str(SCRIPT)], env=dict(os.environ, HOME=str(self.home), PATH=f"{self.bin}:{os.environ['PATH']}"), check=False)

    def test_fresh_home_selects_once_and_preserves_later_choice(self):
        pending = self.home / ".kasm-ibus-initialize"
        pending.touch()
        self.assertEqual(self.run_init().returncode, 0)
        self.assertEqual((self.home / "engine").read_text().strip(), "mozc-jp")
        self.assertFalse(pending.exists())
        self.assertTrue((self.home / ".kasm-ibus-initialized").exists())
        (self.home / "engine").write_text("xkb:jp::jpn\n")
        self.assertEqual(self.run_init().returncode, 0)
        self.assertEqual((self.home / "engine").read_text().strip(), "xkb:jp::jpn")

    def test_no_marker_does_not_change_engine(self):
        self.assertEqual(self.run_init().returncode, 0)
        self.assertEqual((self.home / "engine").read_text().strip(), "xkb:jp::jpn")

    def test_symlinked_marker_is_not_followed(self):
        (self.home / ".kasm-ibus-initialize").symlink_to(self.home / "engine")
        self.assertEqual(self.run_init().returncode, 0)
        self.assertEqual((self.home / "engine").read_text().strip(), "xkb:jp::jpn")

    def repair_home(self):
        profile = self.home / "default-profile"
        profile.mkdir(exist_ok=True)
        (profile / ".profile").touch()
        command = 'source "$1"; home_repair_run_sudo() { "$@"; }; configure_home_profile'
        subprocess.run(
            ["bash", "-c", command, "test", str(HOME_REPAIR)],
            env=dict(os.environ, HOME=str(self.home), DEFAULT_PROFILE_HOME=str(profile)),
            capture_output=True,
            text=True,
            check=True,
        )

    def test_home_repair_enables_hiragana_only_on_fresh_home(self):
        config = self.home / ".config/mozc/ibus_config.textproto"
        self.repair_home()
        self.assertIn("active_on_launch: True", config.read_text())
        self.assertTrue((self.home / ".kasm-ibus-initialize").is_file())
        config.write_text("active_on_launch: False\n")
        self.repair_home()
        self.assertEqual(config.read_text(), "active_on_launch: False\n")

    def test_home_repair_preserves_legacy_mozc_config(self):
        config = self.home / ".mozc/ibus_config.textproto"
        config.parent.mkdir()
        config.write_text("active_on_launch: False\n")
        self.repair_home()
        self.assertEqual(config.read_text(), "active_on_launch: False\n")
        self.assertFalse((self.home / ".kasm-ibus-initialize").exists())


if __name__ == "__main__":
    unittest.main()
