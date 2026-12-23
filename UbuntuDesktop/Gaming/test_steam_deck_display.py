from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import Mock, patch


module = runpy.run_path(str(Path(__file__).with_name("steam-deck-display")))
Monitor = module["Monitor"]
REQUEST = ("Received streaming request 42 with device ID 123 from client\n"
           "Responding to streaming request 42 from client with k_ERemoteDeviceStreamingSuccess\n")


class SwitchTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.log = root / "connections"
        self.log.write_text(REQUEST)
        device = root / "device"
        device.write_text("123")
        self.tv, self.deck, self.idle = Mock(), Mock(), Mock(return_value=True)
        self.marker = root / "marker"
        self.clock = Mock()
        self.clock.monotonic.return_value = 0
        self.state = Mock(return_value=(1, [], [], {}))
        ctx = patch.dict(Monitor.__init__.__globals__, LOG=self.log, DEVICE=device,
                         PRIMED=self.marker, call=self.state, time=self.clock,
                         idle=self.idle, deck=self.deck, tv=self.tv)
        ctx.start()
        self.addCleanup(ctx.stop)
        self.m = Monitor()

    def tick(self, seconds):
        self.clock.monotonic.return_value = seconds
        self.assertTrue(self.m.tick())

    def send(self, text=REQUEST):
        with self.log.open("a") as f:
            f.write(text)
        self.m.read_requests()

    def test_reject_old_other_and_pending(self):
        self.m.read_requests()
        self.send(REQUEST.replace("123", "999"))
        self.send(REQUEST.splitlines(True)[0])
        self.deck.assert_not_called()
        self.send(REQUEST.splitlines(True)[1])
        self.deck.assert_called_once()

    def test_rotation_and_failed_connection(self):
        self.log.rename(self.log.with_suffix(".old"))
        self.send()
        self.deck.assert_called_once()
        self.tick(5)
        self.tick(35)
        self.tv.assert_called_once()

    def test_busy_unknown_reconnect(self):
        self.send()
        self.tick(5)
        self.idle.return_value = False
        self.tick(40)
        self.idle.side_effect = TimeoutError()
        self.tick(80)
        self.idle.side_effect = None
        self.idle.return_value = True
        self.tick(90)
        self.send()
        self.tick(120)
        self.tick(145)
        self.tv.assert_not_called()
        self.tick(150)
        self.tv.assert_called_once()

    def test_restart_in_deck_mode(self):
        self.state.return_value = (1, [], [(0, 0, 1, 0, True, [module["DECK"]])], {})
        self.m = Monitor()
        self.tick(5)
        self.tick(35)
        self.tv.assert_called_once()

    def test_samsung_mode_selection(self):
        spec = ("HDMI-1", "SAM", "S90F", "serial")
        slow = ("3840x2160@60.000+vrr", 3840, 2160, 60, 1, [1, 2])
        fast = ("3840x2160@119.880+vrr", 3840, 2160, 119.88, 1, [1, 2])
        modes = module["tv_modes"]
        self.assertEqual(modes([(spec, [slow, fast], {})])[0], fast)
        self.assertEqual(modes([(spec, [slow], {})]), [slow])
        self.assertEqual(modes([(("HDMI-2",), [fast], {})]), [])

    def test_fallback_upgrade_waits_for_idle(self):
        self.m.fallback = True
        spec = ("HDMI-1", "SAM", "S90F", "serial")
        fast = ("3840x2160@119.880+vrr", 3840, 2160, 119.88, 1, [1, 2])
        self.state.return_value = (1, [(spec, [fast], {})], [], {})
        self.idle.return_value = False
        self.tick(10)
        self.tv.assert_not_called()
        self.idle.return_value = True
        self.tick(35)
        self.tv.assert_called_once()

    def test_startup_returns_tv_but_not_over_connection(self):
        self.marker.touch()
        self.tick(1)
        self.tick(9)
        self.tv.assert_called_once()
        self.marker.touch()
        self.tick(10)
        self.send()
        self.tick(20)
        self.tv.assert_called_once()
