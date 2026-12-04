# Ulauncher Audio Recorder

A Ulauncher extension that starts/stops [Audio Recorder](https://launchpad.net/audio-recorder) and opens the last recording.

Type `rec` in Ulauncher:

- **開始錄音 / 停止錄音** — toggles recording (launches Audio Recorder in the background if it isn't running) and shows a desktop notification.
- **錄音檔** — jumps to `rec file`: the 5 most recent recordings (newest first); Enter opens one with the default player. Type more to filter, e.g. `rec file 12-04`.
- **打開儲存資料夾** — opens Audio Recorder's save folder.

Recording sources (microphone, speaker/headset monitor) are whatever is configured in Audio Recorder itself.

## Requirements

- `audio-recorder` (3.x, provides `audio-recorder -c start|stop|status`)
- `gsettings`, `notify-send`

## Development

```sh
python3 -m pytest      # unit tests
./dev.sh               # copy into Ulauncher's extensions dir and restart on change
```

## Red-dot tray icon (optional)

`tray/audio-recorder-on.svg` replaces Audio Recorder's "recording" tray icon with a red dot:

```sh
mkdir -p ~/.local/share/icons/Yaru/scalable/status
cp tray/audio-recorder-on.svg ~/.local/share/icons/Yaru/scalable/status/
```

It must go under your *current* icon theme (Yaru here), not hicolor: the panel looks up
`audio-recorder-on` with generic fallback, so Yaru's `audio-recorder` app icon wins over
hicolor's status icons and the icon never changes while recording.

Then restart Audio Recorder. Remove the copied file to go back to the default icon.
