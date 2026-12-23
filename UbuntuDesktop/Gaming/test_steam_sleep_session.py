import importlib.machinery
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

loader = importlib.machinery.SourceFileLoader("steam_sleep", str(Path(__file__).with_name("steam-sleep-session")))
spec = importlib.util.spec_from_loader(loader.name, loader)
module = importlib.util.module_from_spec(spec)
loader.exec_module(module)


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.runtime = Path(self.tmp.name)
        self.running = True
        self.graphical = True
        self.fail_stop = False
        self.fail_start = False
        self.busy = False
        self.client = False
        self.sinks = []
        self.calls = []
        self.session = module.Session(self.runtime, run=self.run_command)
        self.session.boot = lambda: "boot-one"
        self.session.processes = lambda: (self.busy, self.client)

    def run_command(self, args, timeout=6):
        self.calls.append(args)
        rc, output = 0, ""
        if args[:3] == ["systemctl", "--user", "is-active"]:
            active = self.graphical if args[-1] == "graphical-session.target" else self.running
            rc = 0 if active else 3
        elif args[:3] == ["systemctl", "--user", "stop"]:
            if self.fail_stop:
                raise subprocess.TimeoutExpired(args, timeout)
            self.running = False
        elif args[:3] == ["systemctl", "--user", "start"]:
            self.running = not self.fail_start
            rc = int(self.fail_start)
        elif args[0] == "pactl":
            output = json.dumps(self.sinks)
        return subprocess.CompletedProcess(args, rc, output, "")

    def stopped(self):
        return any(c[:3] == ["systemctl", "--user", "stop"] for c in self.calls)

    def started(self):
        return any(c[:3] == ["systemctl", "--user", "start"] for c in self.calls)

    def test_idle_refresh_and_marker_permissions(self):
        self.session.prepare()
        self.assertTrue(self.stopped())
        self.assertTrue(self.session.saved())
        self.assertEqual(self.session.marker.stat().st_mode & 0o777, 0o600)
        self.session.resume()
        self.assertTrue(self.started())
        self.assertFalse(self.session.marker.exists())
        self.assertLess(self.calls.index(["systemctl", "--user", "daemon-reload"]),
                        self.calls.index(["systemctl", "--user", "start", module.UNIT]))

    def test_no_game_termination(self):
        self.busy = True
        self.session.prepare()
        self.assertFalse(self.stopped())
        self.assertFalse(self.session.marker.exists())

    def test_even_silent_stream_blocks_stop(self):
        self.sinks = [{"name": "steam-streaming-playback", "state": "IDLE"}]
        self.session.prepare()
        self.assertFalse(self.stopped())

    def test_deliberate_exit_not_reopened(self):
        self.running = False
        self.session.prepare()
        self.session.resume()
        self.assertFalse(self.started())

    def test_repeated_prepare_preserves_marker(self):
        self.session.prepare()
        self.session.prepare()
        self.session.resume()
        self.assertTrue(self.started())

    def test_old_boot_marker_ignored(self):
        self.session.prepare()
        self.session.boot = lambda: "boot-two"
        self.session.resume()
        self.assertFalse(self.started())

    def test_no_headless_start(self):
        self.session.prepare()
        self.graphical = False
        self.session.resume()
        self.assertFalse(self.started())

    def test_no_second_client(self):
        self.session.prepare()
        self.client = True
        self.session.resume()
        self.assertFalse(self.started())

    def test_start_failure_retains_marker(self):
        self.session.prepare()
        self.fail_start = True
        self.session.resume()
        self.assertTrue(self.session.saved())

    def test_stop_timeout_preserves_intent_without_forcing(self):
        self.fail_stop = True
        with self.assertRaises(subprocess.TimeoutExpired):
            self.session.prepare()
        self.assertTrue(self.session.saved())
        self.session.resume()
        self.assertFalse(self.started())
        self.assertFalse(any("kill" in c for c in self.calls))

    def test_racing_game_blocks_stop(self):
        with patch.object(self.session, "idle", side_effect=[True, False]):
            self.session.prepare()
        self.assertFalse(self.stopped())

    def test_bad_audio_status_fails_closed(self):
        with patch.object(self.session, "run", return_value=subprocess.CompletedProcess([], 1, "", "")):
            self.assertFalse(self.session.idle())


class ProcessTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.session = module.Session(self.root, proc=self.root)

    def process(self, comm, env=b"", zombie=False):
        directory = self.root / "1234"
        directory.mkdir()
        (directory / "comm").write_text(comm)
        (directory / "status").write_text("Name:\ttest\nState:\tZ (zombie)" if zombie else "State:\tS (sleeping)")
        (directory / "environ").write_bytes(env)
        (directory / "cgroup").write_text("0::/user.slice/app-steam.service\n")

    def test_reaper_is_busy(self):
        self.process("reaper")
        self.assertTrue(self.session.processes()[0])

    def test_native_and_nonsteam_game_environment(self):
        self.process("unknown", b"SteamGameId=123456789\0")
        self.assertTrue(self.session.processes()[0])

    def test_idle_client_is_not_game(self):
        self.process("steam", b"SteamAppId=753\0SteamGameId=0\0")
        self.assertEqual(self.session.processes(), (False, True))

    def test_zombie_ignored_for_game(self):
        self.process("steam", b"SteamAppId=1234\0", zombie=True)
        self.assertEqual(self.session.processes(), (False, False))

    def test_unreadable_steam_task_still_blocks(self):
        self.process("unknown")
        with patch.object(Path, "read_bytes", side_effect=PermissionError):
            self.assertTrue(self.session.processes()[0])

    def test_protected_helper_outside_steam_not_a_false_alarm(self):
        self.process("systemd")
        (self.root / "1234/cgroup").write_text("0::/user.slice/init.scope\n")
        with patch.object(Path, "read_bytes", side_effect=PermissionError):
            self.assertEqual(self.session.processes(), (False, False))


if __name__ == "__main__":
    unittest.main()
