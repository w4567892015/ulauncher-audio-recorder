import os
import tempfile
import unittest
from unittest import mock

import recorder


class FakeRunner:
    """Stands in for subprocess: maps a command tuple to (returncode, stdout)."""

    def __init__(self, responses):
        self.responses = responses
        self.calls = []

    def __call__(self, args):
        self.calls.append(tuple(args))
        value = self.responses[tuple(args)]
        if callable(value):
            value = value()
        if isinstance(value, Exception):
            raise value
        return value


STATUS = ("audio-recorder", "-c", "status")
START = ("audio-recorder", "-c", "start")
STOP = ("audio-recorder", "-c", "stop")
HIDE = ("audio-recorder", "-c", "hide")
LAST = ("gsettings", "get", "org.gnome.audio-recorder.track", "last-file-name")
FOLDER = ("gsettings", "get", "org.gnome.audio-recorder", "folder-name")


def sequence(*values):
    it = iter(values)
    last = [None]

    def nxt():
        try:
            last[0] = next(it)
        except StopIteration:
            pass
        return last[0]

    return nxt


class ParseStatusTest(unittest.TestCase):
    def test_known_states(self):
        for raw, state in [
            ("on\n", recorder.RECORDING),
            ("off", recorder.IDLE),
            ("paused\n", recorder.PAUSED),
            ("not running\n", recorder.NOT_RUNNING),
        ]:
            self.assertEqual(recorder.parse_status(raw), state)

    def test_noise_before_status_line_is_ignored(self):
        raw = "Error: DBus-interface for org.mpris... DesktopEntry\non\n"
        self.assertEqual(recorder.parse_status(raw), recorder.RECORDING)

    def test_unknown_output(self):
        self.assertEqual(recorder.parse_status(""), recorder.UNKNOWN)
        self.assertEqual(recorder.parse_status("weird"), recorder.UNKNOWN)


class ParseGVariantStringTest(unittest.TestCase):
    def test_plain(self):
        self.assertEqual(recorder.parse_gvariant_string("'/home/u/Audio/a.m4a'\n"), "/home/u/Audio/a.m4a")

    def test_double_quoted_with_apostrophe(self):
        self.assertEqual(recorder.parse_gvariant_string('"/home/u/Rick\'s/a.m4a"'), "/home/u/Rick's/a.m4a")

    def test_empty_and_garbage(self):
        self.assertEqual(recorder.parse_gvariant_string("''"), "")
        self.assertEqual(recorder.parse_gvariant_string(""), "")
        self.assertEqual(recorder.parse_gvariant_string("not a string"), "")


class StatusTest(unittest.TestCase):
    def test_status_runs_cli(self):
        r = recorder.Recorder(runner=FakeRunner({STATUS: (0, "off\n")}))
        self.assertEqual(r.status(), recorder.IDLE)

    def test_status_when_cli_missing(self):
        r = recorder.Recorder(runner=FakeRunner({STATUS: FileNotFoundError("audio-recorder")}))
        self.assertEqual(r.status(), recorder.UNKNOWN)


class StartStopTest(unittest.TestCase):
    def make(self, responses):
        runner = FakeRunner(responses)
        self.launched = []
        r = recorder.Recorder(runner=runner, sleep=lambda s: None, launcher=lambda: self.launched.append(1))
        return r, runner

    def test_start_waits_until_recording(self):
        r, runner = self.make({START: (0, ""), STATUS: sequence((0, "off"), (0, "off"), (0, "on"))})
        self.assertIsNone(r.start())
        self.assertEqual(runner.calls.count(STATUS), 3)

    def test_start_reports_timeout(self):
        r, runner = self.make({START: (0, ""), STATUS: (0, "off")})
        error = r.start()
        self.assertIn("did not start", error)
        self.assertLessEqual(runner.calls.count(STATUS), 40)

    def test_start_reports_cli_failure(self):
        r, _ = self.make({STATUS: (0, "off"), START: FileNotFoundError("No such file: audio-recorder")})
        self.assertIn("audio-recorder", r.start())

    def test_start_nonzero_exit(self):
        r, _ = self.make({STATUS: (0, "off"), START: (1, "boom")})
        self.assertIn("boom", r.start())

    def test_stop_waits_until_idle(self):
        r, runner = self.make({STOP: (0, ""), STATUS: sequence((0, "on"), (0, "off"))})
        self.assertIsNone(r.stop())
        self.assertEqual(runner.calls.count(STATUS), 2)

    def test_start_launches_app_first_when_not_running(self):
        r, runner = self.make(
            {
                START: (0, ""),
                HIDE: (0, ""),
                STATUS: sequence((0, "not running"), (0, "not running"), (0, "off"), (0, "on")),
            }
        )
        self.assertIsNone(r.start())
        self.assertEqual(self.launched, [1])
        self.assertLess(runner.calls.index(HIDE), runner.calls.index(START))

    def test_hide_failure_does_not_block_recording(self):
        r, runner = self.make(
            {START: (0, ""), HIDE: OSError("x"), STATUS: sequence((0, "not running"), (0, "off"), (0, "on"))}
        )
        self.assertIsNone(r.start())
        self.assertIn(START, runner.calls)

    def test_window_left_alone_when_app_already_running(self):
        r, runner = self.make({START: (0, ""), STATUS: sequence((0, "off"), (0, "on"))})
        self.assertIsNone(r.start())
        self.assertNotIn(HIDE, runner.calls)

    def test_start_reports_app_that_never_comes_up(self):
        r, runner = self.make({START: (0, ""), STATUS: (0, "not running")})
        self.assertIn("could not launch", r.start())
        self.assertNotIn(START, runner.calls)

    def test_toggle_starts_when_idle_or_not_running(self):
        for state in ("off", "not running"):
            r, runner = self.make(
                {START: (0, ""), HIDE: (0, ""), STATUS: sequence((0, state), (0, state), (0, "off"), (0, "on"))}
            )
            self.assertEqual(r.toggle(), ("started", None))
            self.assertIn(START, runner.calls)

    def test_toggle_stops_when_recording_or_paused(self):
        for state in ("on", "paused"):
            r, runner = self.make({STOP: (0, ""), STATUS: sequence((0, state), (0, "off"))})
            self.assertEqual(r.toggle(), ("stopped", None))
            self.assertIn(STOP, runner.calls)


class LastRecordingTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def touch(self, name, mtime):
        path = os.path.join(self.dir, name)
        with open(path, "wb") as f:
            f.write(b"x")
        os.utime(path, (mtime, mtime))
        return path

    def make(self, last):
        return recorder.Recorder(
            runner=FakeRunner({LAST: (0, f"'{last}'\n"), FOLDER: (0, f"'{self.dir}'\n")})
        )

    def test_uses_last_file_name_when_it_exists(self):
        path = self.touch("a.m4a", 100)
        self.touch("b.m4a", 200)
        self.assertEqual(self.make(path).last_recording(), path)

    def test_falls_back_to_newest_audio_file_in_folder(self):
        self.touch("old.m4a", 100)
        newest = self.touch("new.ogg", 300)
        self.touch("notes.txt", 400)
        missing = os.path.join(self.dir, "deleted.m4a")
        self.assertEqual(self.make(missing).last_recording(), newest)

    def test_none_when_nothing_recorded(self):
        self.assertIsNone(self.make("").last_recording())

    def test_none_when_gsettings_fails(self):
        r = recorder.Recorder(runner=FakeRunner({LAST: OSError("x"), FOLDER: OSError("x")}))
        self.assertIsNone(r.last_recording())


class RecentRecordingsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name
        self.r = recorder.Recorder(runner=FakeRunner({FOLDER: (0, f"'{self.dir}'\n")}))

    def tearDown(self):
        self.tmp.cleanup()

    def touch(self, name, mtime):
        path = os.path.join(self.dir, name)
        with open(path, "wb") as f:
            f.write(b"x")
        os.utime(path, (mtime, mtime))
        return path

    def test_folder(self):
        self.assertEqual(self.r.folder(), self.dir)

    def test_newest_first_limited(self):
        paths = [self.touch(f"{i}.m4a", 100 + i) for i in range(7)]
        self.touch("notes.txt", 999)
        os.mkdir(os.path.join(self.dir, "sub.m4a"))
        self.assertEqual(self.r.recent_recordings(5), list(reversed(paths))[:5])

    def test_skip_newest_while_recording(self):
        paths = [self.touch(f"{i}.m4a", 100 + i) for i in range(3)]
        self.assertEqual(self.r.recent_recordings(5, skip_newest=True), [paths[1], paths[0]])

    def test_missing_folder(self):
        r = recorder.Recorder(runner=FakeRunner({FOLDER: (0, "'/nonexistent/xyz'")}))
        self.assertEqual(r.recent_recordings(5), [])
        self.assertIsNone(r.folder())


if __name__ == "__main__":
    unittest.main()
