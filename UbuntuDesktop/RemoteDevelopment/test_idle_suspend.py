"""Non-mutating tests; no SSH, D-Bus or suspend calls."""
import pathlib
import runpy
import unittest
from unittest.mock import patch

watchdog = runpy.run_path(str(pathlib.Path(__file__).with_name("idle-suspend-watchdog")))
eligible = watchdog["eligible"]


class SuspendPolicyTests(unittest.TestCase):
    def test_idle_without_blockers(self):
        self.assertTrue(eligible(900000, 900, "suspend", False, False, False))

    def test_all_safety_gates(self):
        base = dict(idle_ms=900000, timeout=900, action="suspend",
                    ssh_active=False, session_blocked=False, sleep_blocked=False)
        for change in ({"idle_ms": 899999}, {"timeout": 0}, {"action": "nothing"},
                       {"ssh_active": True}, {"session_blocked": True},
                       {"sleep_blocked": True}):
            with self.subTest(change=change):
                self.assertFalse(eligible(**(base | change)))

    def test_suspend_checks_real_inhibitors_without_systemctl_session_veto(self):
        with patch('subprocess.run') as run:
            watchdog['request_suspend']()
        run.assert_called_once_with([
            'busctl', 'call', 'org.freedesktop.login1', '/org/freedesktop/login1',
            'org.freedesktop.login1.Manager', 'SuspendWithFlags', 't', '1',
        ], timeout=30, check=True)

    def test_logind_refusal_is_not_bypassed(self):
        import subprocess
        with patch('subprocess.run', side_effect=subprocess.CalledProcessError(1, 'busctl')) as run:
            with self.assertRaises(subprocess.CalledProcessError):
                watchdog['request_suspend']()
        self.assertEqual(run.call_count, 1)


if __name__ == "__main__":
    unittest.main()
