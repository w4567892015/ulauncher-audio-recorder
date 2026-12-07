# Ulauncher Audio Recorder

A Ulauncher extension that starts/stops [Audio Recorder](https://launchpad.net/audio-recorder), lists recent recordings and opens the save folder. Made for recording meetings: your microphone and everyone else's voice from the speaker/headset.

Type `rec` in Ulauncher:

- **開始錄音 / 停止錄音** — toggles recording and shows a desktop notification. If Audio Recorder isn't running it is launched in the background, with its window hidden.
- **錄音檔** — jumps to `rec file`: the 5 most recent recordings (newest first); Enter opens one with the default player. Type more to filter, e.g. `rec file 12-04`. While recording, the file being written is left out.
- **打開儲存資料夾** — opens Audio Recorder's save folder.

The keyword can be changed in Ulauncher → Preferences → Extensions.

## 1. Install the required packages

Tested on Ubuntu 22.04 (GNOME, X11, PipeWire).

```sh
# Audio Recorder 3.x (the version in Ubuntu's own archive is older; use the PPA)
sudo add-apt-repository ppa:audio-recorder/ppa
sudo apt update
sudo apt install audio-recorder

# Ulauncher 5.x — see https://ulauncher.io if it isn't installed yet

# notify-send and gsettings (usually already installed)
sudo apt install libnotify-bin libglib2.0-bin
```

Check that the command-line control works:

```sh
audio-recorder -c status   # prints: not running / on / off / paused
```

## 2. Install the extension

Ulauncher → Preferences → Extensions → **Add extension**, and paste:

```
https://github.com/w4567892015/ulauncher-audio-recorder
```

## 3. Set up Audio Recorder to record the whole meeting

The extension only presses start/stop: **what gets recorded is configured in Audio Recorder itself.** By default it records a single source, so you get either your own voice or the other participants, not both.

1. Open Audio Recorder. Under **Audio source**, choose **User defined audio source (Select devices)**.
2. In **Additional settings → Device settings**, tick:
   - your **microphone** (e.g. `SoundWire microphones`) — your own voice
   - the output you listen on — the other participants' voices:
     - laptop speaker (e.g. `Speaker`)
     - and/or your Bluetooth headset (listed by its name)

   Ticking both speaker and headset is fine; the one that isn't playing just adds silence. Leave HDMI / DisplayPort unticked unless you play meeting audio through a monitor.
3. Pick a compact **Format** such as MP3, OGG or M4A (WAV gets very large).
4. Make sure the microphone input volume is high enough: Settings → Sound → Input, around 80–100%.
5. Do a 10-second test: talk for a few seconds, then play a video, and listen to the result.

Things to watch out for:

- **Bluetooth headsets are re-selected automatically.** Audio Recorder stores devices by PipeWire node id and only resolves them at startup, and a Bluetooth headset gets a new id each time it reconnects. When you start recording from this extension, it drops ids that no longer exist, adds every connected Bluetooth output, and restarts Audio Recorder (only if it is idle and the list changed) so the headset is actually recorded. This needs `pw-dump` (part of PipeWire) and only applies to *User defined audio source*.
- **Use the laptop microphone, not the headset's.** Using a Bluetooth headset's microphone switches it to the low-quality call profile (HFP), which renames the device and breaks the selection.
- Let the people in the meeting know you are recording.

## 4. Optional: tray icon

Show Audio Recorder in the top bar:

```sh
gsettings set org.gnome.audio-recorder show-systray-icon true
```

Restart Audio Recorder afterwards (`audio-recorder -c quit`, then `rec` starts it again). Clicking the icon opens a menu with **Stop recording**.

### Red dot while recording

Out of the box the icon does not change while recording: the panel looks up `audio-recorder-on` with generic fallback, so your icon theme's `audio-recorder` app icon is found first. `tray/audio-recorder-on.svg` is a red dot that fixes this; it must be installed under your **current** icon theme (not hicolor):

```sh
THEME=$(gsettings get org.gnome.desktop.interface icon-theme | tr -d "'")
mkdir -p ~/.local/share/icons/$THEME/scalable/status
cp tray/audio-recorder-on.svg ~/.local/share/icons/$THEME/scalable/status/
```

Then restart Audio Recorder. Delete the copied file to go back to the default icon.

## Development

```sh
python3 -m pytest      # unit tests
./dev.sh               # copy into Ulauncher's extensions dir and restart on change
```

`recorder.py` wraps `audio-recorder -c start|stop|status|hide` and reads Audio Recorder's gsettings (`folder-name`, `last-file-name`); `main.py` is the Ulauncher UI.

## License

MIT
