import os
import subprocess
from datetime import datetime
from typing import Optional

from ulauncher.api.client.EventListener import EventListener
from ulauncher.api.client.Extension import Extension
from ulauncher.api.shared.action.DoNothingAction import DoNothingAction
from ulauncher.api.shared.action.ExtensionCustomAction import ExtensionCustomAction
from ulauncher.api.shared.action.OpenAction import OpenAction
from ulauncher.api.shared.action.RenderResultListAction import RenderResultListAction
from ulauncher.api.shared.action.SetUserQueryAction import SetUserQueryAction
from ulauncher.api.shared.event import ItemEnterEvent, KeywordQueryEvent
from ulauncher.api.shared.item.ExtensionResultItem import ExtensionResultItem

import recorder

HERE = os.path.dirname(os.path.abspath(__file__))


def notify(title: str, body: str = "", icon: str = "images/icon.png") -> None:
    try:
        subprocess.Popen(
            ["notify-send", "-a", "Audio Recorder", "-i", os.path.join(HERE, icon), title, body],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except OSError:
        pass


def human_size(size: int) -> str:
    for unit in ("B", "KB", "MB"):
        if size < 1024:
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} GB"


def describe_file(path: str, with_name: bool = True) -> str:
    name = os.path.basename(path)
    try:
        stat = os.stat(path)
    except OSError:
        return name
    when = datetime.fromtimestamp(stat.st_mtime).strftime("%m/%d %H:%M")
    details = f"{when} · {human_size(stat.st_size)}"
    return f"{name} · {details}" if with_name else details


class AudioRecorderExtension(Extension):
    def __init__(self):
        super().__init__()
        self.subscribe(KeywordQueryEvent, KeywordQueryEventListener())
        self.subscribe(ItemEnterEvent, ItemEnterEventListener())
        self.recorder = recorder.Recorder(device_sync=recorder.sync_devices)

    RECENT_LIMIT = 5
    FILES_COMMAND = "file"

    def _keyword(self) -> str:
        return (self.preferences or {}).get("audio_recorder_kw") or "rec"

    def render(self, argument: Optional[str] = None) -> RenderResultListAction:
        state = self.recorder.status()
        words = (argument or "").strip().split(None, 1)
        if words and words[0].lower() == self.FILES_COMMAND:
            return self.render_files(state, words[1] if len(words) > 1 else "")
        return self.render_root(state)

    def render_root(self, state: str) -> RenderResultListAction:
        toggle = ExtensionCustomAction({"action": "toggle"}, keep_app_open=False)
        recording = state in (recorder.RECORDING, recorder.PAUSED)

        if recording:
            status = "錄音中" if state == recorder.RECORDING else "已暫停"
            items = [
                ExtensionResultItem(
                    icon="images/stop.png",
                    name="停止錄音",
                    description=f"{status} · Enter 停止並存檔",
                    on_enter=toggle,
                )
            ]
        else:
            items = [
                ExtensionResultItem(
                    icon="images/record.png",
                    name="開始錄音",
                    description="Enter 開始錄音（使用 Audio Recorder 目前的音源設定）",
                    on_enter=toggle,
                )
            ]

        recent = self.recorder.recent_recordings(self.RECENT_LIMIT, skip_newest=recording)
        if recent:
            files_description = f"最新：{describe_file(recent[0])} · Enter 看近期 {self.RECENT_LIMIT} 筆"
        else:
            files_description = "還沒有錄音檔"
        items.append(
            ExtensionResultItem(
                icon="images/files.png",
                name="錄音檔",
                description=files_description,
                on_enter=SetUserQueryAction(f"{self._keyword()} {self.FILES_COMMAND} "),
            )
        )

        folder = self.recorder.folder()
        if folder:
            items.append(
                ExtensionResultItem(
                    icon="images/folder.png",
                    name="打開儲存資料夾",
                    description=folder,
                    on_enter=OpenAction(folder),
                )
            )
        return RenderResultListAction(items)

    def render_files(self, state: str, text: str) -> RenderResultListAction:
        recording = state in (recorder.RECORDING, recorder.PAUSED)
        items = [
            ExtensionResultItem(
                icon="images/back.png",
                name="← 返回",
                description="回到主選單",
                on_enter=SetUserQueryAction(f"{self._keyword()} "),
            )
        ]
        files = self.recorder.recent_recordings(self.RECENT_LIMIT, skip_newest=recording)
        needle = text.strip().lower()
        if needle:
            files = [f for f in files if needle in os.path.basename(f).lower()]
        for path in files:
            items.append(
                ExtensionResultItem(
                    icon="images/open.png",
                    name=os.path.basename(path),
                    description=describe_file(path, with_name=False),
                    on_enter=OpenAction(path),
                )
            )
        if not files:
            items.append(
                ExtensionResultItem(
                    icon="images/open.png",
                    name="沒有錄音檔",
                    description="找不到符合的錄音" if needle else "還沒有錄音檔",
                    on_enter=DoNothingAction(),
                )
            )
        return RenderResultListAction(items)

    def handle_toggle(self) -> None:
        what, error = self.recorder.toggle()
        if error:
            verb = "開始" if what == "started" else "停止"
            notify(f"{verb}錄音失敗", error)
        elif what == "started":
            notify("開始錄音", "再執行一次即可停止", icon="images/record.png")
        else:
            last = self.recorder.last_recording()
            notify("錄音已停止", describe_file(last) if last else "", icon="images/stop.png")


class KeywordQueryEventListener(EventListener):
    def on_event(self, event, extension):
        return extension.render(event.get_argument())


class ItemEnterEventListener(EventListener):
    def on_event(self, event, extension):
        data = event.get_data() or {}
        if data.get("action") == "toggle":
            extension.handle_toggle()


if __name__ == "__main__":
    AudioRecorderExtension().run()
