"""Thin wrapper around the `audio-recorder` command line (Audio Recorder by Osmo Antero)."""

import ast
import os
import subprocess
import tempfile
import time
from typing import Callable, List, Optional, Tuple

RECORDING = "on"
IDLE = "off"
PAUSED = "paused"
NOT_RUNNING = "not running"
UNKNOWN = "unknown"

_STATES = (RECORDING, IDLE, PAUSED, NOT_RUNNING)

AUDIO_EXTENSIONS = (".m4a", ".mp3", ".ogg", ".oga", ".opus", ".flac", ".wav", ".aac", ".webm", ".mkv")

Runner = Callable[[List[str]], Tuple[int, str]]


def run_command(args: List[str], timeout: float = 10) -> Tuple[int, str]:
    """Run a command and return (returncode, stdout+stderr).

    Output goes to a temporary file rather than a pipe: if audio-recorder spawns its
    long-lived GUI process, that process inherits our stdout and a pipe would never
    reach EOF.
    """
    with tempfile.TemporaryFile() as out:
        proc = subprocess.Popen(args, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
        try:
            code = proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            proc.kill()
            raise
        out.seek(0)
        return code, out.read().decode("utf-8", "replace")


def launch_app() -> None:
    """Start Audio Recorder in the background, detached from Ulauncher."""
    subprocess.Popen(
        ["audio-recorder", "--show-window=0"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )


def parse_status(raw: str) -> str:
    """audio-recorder prints GLib warnings before the status; the last known line wins."""
    for line in reversed(raw.strip().splitlines()):
        if line.strip() in _STATES:
            return line.strip()
    return UNKNOWN


def parse_gvariant_string(raw: str) -> str:
    """Turn `gsettings get` output such as `'/home/u/a.m4a'` into a plain string."""
    raw = raw.strip()
    if not raw:
        return ""
    try:
        value = ast.literal_eval(raw)
    except (ValueError, SyntaxError):
        return ""
    return value if isinstance(value, str) else ""


def error_message(command: str, detail: str) -> str:
    detail = " ".join(detail.split())
    return f"{command} failed: {detail}" if detail else f"{command} failed"


class Recorder:
    def __init__(
        self,
        runner: Runner = run_command,
        sleep: Callable[[float], None] = time.sleep,
        launcher: Callable[[], None] = launch_app,
        attempts: int = 20,
        interval: float = 0.25,
    ):
        self._run = runner
        self._sleep = sleep
        self._launch = launcher
        self._attempts = attempts
        self._interval = interval

    # --- state -----------------------------------------------------------

    def status(self) -> str:
        try:
            _, out = self._run(["audio-recorder", "-c", "status"])
        except (OSError, subprocess.SubprocessError):
            return UNKNOWN
        return parse_status(out)

    def _wait_for(self, done: Callable[[str], bool]) -> bool:
        for _ in range(self._attempts):
            if done(self.status()):
                return True
            self._sleep(self._interval)
        return False

    def _command(self, name: str) -> Optional[str]:
        args = ["audio-recorder", "-c", name]
        try:
            code, out = self._run(args)
        except subprocess.TimeoutExpired:
            return f"{' '.join(args)} failed: timed out"
        except (OSError, subprocess.SubprocessError) as e:
            return error_message(" ".join(args), str(e))
        if code != 0:
            return error_message(" ".join(args), out)
        return None

    # --- actions ---------------------------------------------------------

    def start(self) -> Optional[str]:
        """Start recording; return None on success, else an error message."""
        if self.status() == NOT_RUNNING:
            try:
                self._launch()
            except OSError as e:
                return error_message("audio-recorder", str(e))
            if not self._wait_for(lambda s: s != NOT_RUNNING):
                return "Audio Recorder could not launch"
            # --show-window=0 alone still maps the window; hiding it is best-effort.
            self._command("hide")
        error = self._command("start")
        if error:
            return error
        if not self._wait_for(lambda s: s == RECORDING):
            return "Recording did not start"
        return None

    def stop(self) -> Optional[str]:
        """Stop recording; return None on success, else an error message."""
        error = self._command("stop")
        if error:
            return error
        if not self._wait_for(lambda s: s in (IDLE, NOT_RUNNING)):
            return "Recording did not stop"
        return None

    def toggle(self) -> Tuple[str, Optional[str]]:
        """Stop if recording or paused, otherwise start. Returns (what, error)."""
        if self.status() in (RECORDING, PAUSED):
            return "stopped", self.stop()
        return "started", self.start()

    # --- files -----------------------------------------------------------

    def _gsetting(self, schema: str, key: str) -> str:
        try:
            code, out = self._run(["gsettings", "get", schema, key])
        except (OSError, subprocess.SubprocessError):
            return ""
        return parse_gvariant_string(out) if code == 0 else ""

    def folder(self) -> Optional[str]:
        """The folder Audio Recorder saves into, if it exists."""
        folder = self._gsetting("org.gnome.audio-recorder", "folder-name")
        return folder if folder and os.path.isdir(folder) else None

    def recent_recordings(self, limit: int = 5, skip_newest: bool = False) -> List[str]:
        """Audio files in the save folder, newest first.

        skip_newest drops the file currently being written while a recording is in progress.
        """
        folder = self.folder()
        if folder is None:
            return []
        try:
            names = os.listdir(folder)
        except OSError:
            return []
        files = [
            os.path.join(folder, name)
            for name in names
            if name.lower().endswith(AUDIO_EXTENSIONS) and os.path.isfile(os.path.join(folder, name))
        ]
        files.sort(key=os.path.getmtime, reverse=True)
        if skip_newest:
            files = files[1:]
        return files[:limit]

    def last_recording(self) -> Optional[str]:
        """The file Audio Recorder last wrote, or the newest audio file in its folder."""
        last = self._gsetting("org.gnome.audio-recorder.track", "last-file-name")
        if last and os.path.isfile(last):
            return last
        recent = self.recent_recordings(1)
        return recent[0] if recent else None
