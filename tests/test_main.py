import os
import unittest
from unittest import mock

# ulauncher's Client refuses to construct without this; no connection is made.
os.environ.setdefault("ULAUNCHER_WS_API", "ws://127.0.0.1:1/test")

try:
    import main
except ImportError:  # ulauncher not installed
    main = None

import recorder


def make_ext(state, last=None):
    ext = main.AudioRecorderExtension()
    ext.recorder = mock.Mock()
    ext.recorder.status.return_value = state
    ext.recorder.last_recording.return_value = last
    return ext


def names(action):
    return [item.get_name() for item in action.result_list]


@unittest.skipIf(main is None, "ulauncher not installed")
class RenderTest(unittest.TestCase):
    def test_idle_offers_start_and_open_last(self):
        action = make_ext(recorder.IDLE, "/home/u/Audio/2026-12-04-16-18-05.m4a").render()
        self.assertEqual(names(action), ["開始錄音", "打開剛錄的檔案"])
        self.assertIn("2026-12-04-16-18-05.m4a", action.result_list[1]._description)

    def test_not_running_still_offers_start(self):
        action = make_ext(recorder.NOT_RUNNING).render()
        self.assertEqual(names(action), ["開始錄音"])

    def test_recording_offers_stop_only(self):
        action = make_ext(recorder.RECORDING, "/home/u/Audio/old.m4a").render()
        self.assertEqual(names(action), ["停止錄音"])
        self.assertIn("錄音中", action.result_list[0]._description)

    def test_paused_offers_stop(self):
        action = make_ext(recorder.PAUSED).render()
        self.assertEqual(names(action), ["停止錄音"])
        self.assertIn("暫停", action.result_list[0]._description)

    def test_open_item_opens_file(self):
        path = "/home/u/Audio/a.m4a"
        open_item = make_ext(recorder.IDLE, path).render().result_list[1]
        self.assertEqual(open_item._on_enter.path, path)


@unittest.skipIf(main is None, "ulauncher not installed")
class ToggleTest(unittest.TestCase):
    def setUp(self):
        self.ext = make_ext(recorder.IDLE)
        self.notify = mock.patch.object(main, "notify").start()
        self.addCleanup(mock.patch.stopall)

    def test_start_notifies(self):
        self.ext.recorder.toggle.return_value = ("started", None)
        self.ext.handle_toggle()
        self.notify.assert_called_once()
        self.assertEqual(self.notify.call_args.args[0], "開始錄音")

    def test_stop_notifies_with_file_name(self):
        self.ext.recorder.toggle.return_value = ("stopped", None)
        self.ext.recorder.last_recording.return_value = "/home/u/Audio/meeting.m4a"
        self.ext.handle_toggle()
        title, body = self.notify.call_args.args[:2]
        self.assertEqual(title, "錄音已停止")
        self.assertIn("meeting.m4a", body)

    def test_error_is_notified(self):
        self.ext.recorder.toggle.return_value = ("started", "Recording did not start")
        self.ext.handle_toggle()
        title, body = self.notify.call_args.args[:2]
        self.assertIn("失敗", title)
        self.assertIn("Recording did not start", body)


if __name__ == "__main__":
    unittest.main()
