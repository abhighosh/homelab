import importlib.machinery
import importlib.util
from pathlib import Path
import subprocess
import threading
import unittest
from unittest.mock import patch, Mock


source = Path(__file__).resolve().parents[1] / "systemd/supervise-frigate-stack"
loader = importlib.machinery.SourceFileLoader("supervisor", str(source))
spec = importlib.util.spec_from_loader(loader.name, loader)
supervisor = importlib.util.module_from_spec(spec)
loader.exec_module(supervisor)


def healthy_states():
    return {name: {"State": "running", "Health": "healthy"}
            for name in supervisor.SERVICES}


class RecoveryTests(unittest.TestCase):
    @patch.object(supervisor, "verify_media")
    @patch.object(supervisor, "run")
    def test_recovers_only_failed_containers(self, run, verify):
        states = healthy_states()
        states["frigate"] = {"State": "exited", "Health": ""}
        states["nest-transcoder"]["Health"] = "unhealthy"
        del states["go2rtc-kiosk-proxy"]
        supervisor.recover(states, {}, now=1000)
        self.assertEqual([call.args[0] for call in run.call_args_list], [
            supervisor.COMPOSE + ["restart", "--no-deps", "nest-transcoder"],
            supervisor.COMPOSE + ["up", "--detach", "--no-deps", "frigate"],
            supervisor.COMPOSE + ["up", "--detach", "--no-deps", "go2rtc-kiosk-proxy"],
        ])
        self.assertEqual(verify.call_count, 3)

    @patch.object(supervisor, "verify_media")
    @patch.object(supervisor, "run")
    def test_leaves_healthy_starting_and_paused_containers_alone(self, run, verify):
        states = healthy_states()
        states["frigate"]["Health"] = "starting"
        states["nest-transcoder"]["State"] = "paused"
        supervisor.recover(states, {}, now=1000)
        run.assert_not_called()
        verify.assert_not_called()

    @patch.object(supervisor, "verify_media")
    @patch.object(supervisor, "run")
    def test_cooldown_prevents_restart_loop(self, run, verify):
        states = healthy_states()
        states["frigate"]["Health"] = "unhealthy"
        supervisor.recover(states, {"frigate": 990}, now=1000)
        run.assert_not_called()
        supervisor.recover(states, {"frigate": 880}, now=1000)
        run.assert_called_once()

    @patch.object(supervisor, "run")
    def test_bad_disk_blocks_recovery(self, run):
        failure = subprocess.CalledProcessError(1, [supervisor.VERIFIER])
        with patch.object(supervisor, "verify_media", side_effect=failure):
            with self.assertRaises(subprocess.CalledProcessError):
                supervisor.recover({}, {}, now=1000)
        run.assert_not_called()

    @patch.object(supervisor.signal, "signal")
    @patch.object(supervisor, "run")
    def test_guard_failure_shuts_down_stack(self, run, signal):
        failure = subprocess.CalledProcessError(1, [supervisor.VERIFIER])
        # Startup succeeds, but the first ongoing mount check fails.
        with patch.object(supervisor, "verify_media", side_effect=[None, failure]):
            with self.assertRaises(subprocess.CalledProcessError):
                supervisor.main()
        self.assertEqual([call.args[0] for call in run.call_args_list], [
            supervisor.COMPOSE + ["up", "--detach", "--remove-orphans"],
            supervisor.COMPOSE + ["down"],
        ])

    @patch.object(supervisor, "run")
    def test_shutdown_does_not_recover_containers(self, run):
        stopped = threading.Event()
        stopped.set()
        supervisor.recover({}, {}, now=1000, stopped=stopped)
        run.assert_not_called()

    @patch.object(supervisor, "run")
    def test_compose_json_formats(self, run):
        row = '{"Service":"frigate","State":"exited","Health":""}'
        for output in (row + "\n", "[" + row + "]"):
            run.return_value = Mock(stdout=output)
            self.assertEqual(supervisor.container_states()["frigate"]["State"], "exited")


if __name__ == "__main__":
    unittest.main()
