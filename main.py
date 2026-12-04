import os
import subprocess
from datetime import datetime
from typing import Optional

from ulauncher.api.client.EventListener import EventListener
from ulauncher.api.client.Extension import Extension
from ulauncher.api.shared.action.ExtensionCustomAction import ExtensionCustomAction
from ulauncher.api.shared.action.OpenAction import OpenAction
from ulauncher.api.shared.action.RenderResultListAction import RenderResultListAction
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


def describe_file(path: str) -> str:
    try:
        when = datetime.fromtimestamp(os.path.getmtime(path)).strftime("%m/%d %H:%M")
    except OSError:
        return os.path.basename(path)
    return f"{os.path.basename(path)} · {when}"


class AudioRecorderExtension(Extension):
    def __init__(self):
        super().__init__()
        self.subscribe(KeywordQueryEvent, KeywordQueryEventListener())
        self.subscribe(ItemEnterEvent, ItemEnterEventListener())
        self.recorder = recorder.Recorder()

    def render(self) -> RenderResultListAction:
        state = self.recorder.status()
        toggle = ExtensionCustomAction({"action": "toggle"}, keep_app_open=False)

        if state in (recorder.RECORDING, recorder.PAUSED):
            description = "錄音中" if state == recorder.RECORDING else "已暫停"
            return RenderResultListAction(
                [
                    ExtensionResultItem(
                        icon="images/stop.png",
                        name="停止錄音",
                        description=f"{description} · Enter 停止並存檔",
                        on_enter=toggle,
                    )
                ]
            )

        items = [
            ExtensionResultItem(
                icon="images/record.png",
                name="開始錄音",
                description="Enter 開始錄音（使用 Audio Recorder 目前的音源設定）",
                on_enter=toggle,
            )
        ]
        last: Optional[str] = self.recorder.last_recording()
        if last:
            items.append(
                ExtensionResultItem(
                    icon="images/open.png",
                    name="打開剛錄的檔案",
                    description=describe_file(last),
                    on_enter=OpenAction(last),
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
        return extension.render()


class ItemEnterEventListener(EventListener):
    def on_event(self, event, extension):
        data = event.get_data() or {}
        if data.get("action") == "toggle":
            extension.handle_toggle()


if __name__ == "__main__":
    AudioRecorderExtension().run()
