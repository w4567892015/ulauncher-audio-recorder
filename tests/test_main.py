import os
import unittest
from unittest import mock

# ulauncher's Client refuses to construct without this; no connection is made.
os.environ.setdefault("ULAUNCHER_WS_API", "ws://127.0.0.1:1/test")

try:
    import main
    from ulauncher.api.shared.action.OpenAction import OpenAction
    from ulauncher.api.shared.action.SetUserQueryAction import SetUserQueryAction
except ImportError:  # ulauncher not installed
    main = None

import recorder

FILES = [f"/home/u/Audio/2026-12-0{i}-10-00-00.m4a" for i in range(5, 0, -1)]


def make_ext(state, files=(), folder="/home/u/Audio"):
    ext = main.AudioRecorderExtension()
    ext.preferences = {"audio_recorder_kw": "rec"}
    ext.recorder = mock.Mock()
    ext.recorder.status.return_value = state
    ext.recorder.folder.return_value = folder
    ext.recorder.recent_recordings.return_value = list(files)
    ext.recorder.last_recording.return_value = files[0] if files else None
    return ext


def names(action):
    return [item.get_name() for item in action.result_list]


@unittest.skipIf(main is None, "ulauncher not installed")
class RootTest(unittest.TestCase):
    def test_idle_root(self):
        action = make_ext(recorder.IDLE, FILES).render("")
        self.assertEqual(names(action), ["開始錄音", "錄音檔", "打開儲存資料夾"])

    def test_recording_root(self):
        action = make_ext(recorder.RECORDING, FILES).render("")
        self.assertEqual(names(action), ["停止錄音", "錄音檔", "打開儲存資料夾"])
        self.assertIn("錄音中", action.result_list[0]._description)

    def test_paused_offers_stop(self):
        action = make_ext(recorder.PAUSED).render(None)
        self.assertEqual(names(action)[0], "停止錄音")
        self.assertIn("暫停", action.result_list[0]._description)

    def test_files_row_switches_query(self):
        files_row = make_ext(recorder.IDLE, FILES).render("").result_list[1]
        self.assertIsInstance(files_row._on_enter, SetUserQueryAction)
        self.assertEqual(files_row._on_enter.new_query, "rec file ")

    def test_files_row_uses_custom_keyword(self):
        ext = make_ext(recorder.IDLE, FILES)
        ext.preferences = {"audio_recorder_kw": "錄"}
        self.assertEqual(ext.render("").result_list[1]._on_enter.new_query, "錄 file ")

    def test_folder_row_opens_folder(self):
        folder_row = make_ext(recorder.IDLE).render("").result_list[2]
        self.assertIsInstance(folder_row._on_enter, OpenAction)
        self.assertEqual(folder_row._on_enter.path, "/home/u/Audio")

    def test_no_folder_row_when_folder_missing(self):
        action = make_ext(recorder.IDLE, folder=None).render("")
        self.assertNotIn("打開儲存資料夾", names(action))

    def test_files_row_says_when_empty(self):
        action = make_ext(recorder.IDLE).render("")
        self.assertIn("還沒有", action.result_list[1]._description)


@unittest.skipIf(main is None, "ulauncher not installed")
class FilesTest(unittest.TestCase):
    def test_lists_recent_five_with_back_row(self):
        ext = make_ext(recorder.IDLE, FILES)
        action = ext.render("file")
        self.assertEqual(names(action)[0], "← 返回")
        self.assertEqual(action.result_list[0]._on_enter.new_query, "rec ")
        self.assertEqual(names(action)[1:], [os.path.basename(f) for f in FILES])
        self.assertEqual(action.result_list[1]._on_enter.path, FILES[0])
        ext.recorder.recent_recordings.assert_called_with(5, skip_newest=False)

    def test_skips_file_being_recorded(self):
        ext = make_ext(recorder.RECORDING, FILES)
        ext.render("file")
        ext.recorder.recent_recordings.assert_called_with(5, skip_newest=True)

    def test_filter_by_text(self):
        action = make_ext(recorder.IDLE, FILES).render("file 12-03")
        self.assertEqual(names(action)[1:], ["2026-12-03-10-00-00.m4a"])

    def test_empty(self):
        action = make_ext(recorder.IDLE).render("file")
        self.assertEqual(names(action), ["← 返回", "沒有錄音檔"])


@unittest.skipIf(main is None, "ulauncher not installed")
class ToggleTest(unittest.TestCase):
    def setUp(self):
        self.ext = make_ext(recorder.IDLE)
        self.notify = mock.patch.object(main, "notify").start()
        self.addCleanup(mock.patch.stopall)

    def test_start_notifies(self):
        self.ext.recorder.toggle.return_value = ("started", None)
        self.ext.handle_toggle()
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
