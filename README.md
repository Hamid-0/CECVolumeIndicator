# CEC Volume OSD — Decky Plugin

Shows a floating volume OSD (on-screen display) for your Steam Machine by
reading HDMI-CEC audio status from your speaker/AVR — just like Apple TV does.

## Prerequisites

### 1. Confirm CEC hardware support

```bash
ls /dev/cec*
sudo cec-ctl -S
```

You should see `/dev/cec0` (or similar) and `cec-ctl -S` should show your
Steam Machine and connected devices (TV, Audio System, etc.).

**Note:** You need `sudo` for testing in desktop mode, but the plugin doesn't
need it — Decky Loader runs as root via systemd, so plugins automatically have
the necessary permissions.

### 2. Verify CEC communication works

Test that you can query your audio system's volume:

```bash
sudo cec-ctl -t 5 --give-audio-status -r
```

You should see output like:

```
REPORT_AUDIO_STATUS (0x7a):
        aud-mute-status: off (0x00)
        aud-vol-status: 51 (0x33)
```

If you get `FEATURE_ABORT` or `Timeout`, your audio system may not support
CEC audio status reporting. Not all speakers/AVRs implement this feature.

### 3. Install v4l-utils (if not already installed)

```bash
sudo pacman -S v4l-utils  # on SteamOS/Arch
```

## Installation

### Option A: Install from Decky Store (when published)

1. Open Decky Loader on your Steam Deck/Machine
2. Browse to CEC Volume OSD
3. Install

### Option B: Manual installation (for development)

1. Clone the Decky plugin template:

```bash
cd ~/homebrew/plugins
git clone https://github.com/SteamDeckHomebrew/decky-plugin-template cec-volume-osd
cd cec-volume-osd
```

2. Copy the plugin files:

```bash
# Copy from your CECVolumeIndicator workspace
cp ~/Workspace/CECVolumeIndicator/main.py .
cp ~/Workspace/CECVolumeIndicator/src/index.tsx src/
cp ~/Workspace/CECVolumeIndicator/plugin.json .
```

3. Install dependencies and build:

```bash
pnpm install
pnpm run build
```

4. Restart Decky Loader or reload plugins from the Decky settings.

## How it works

1. **Monitor CEC traffic**: Runs `sudo cec-ctl -M` in the background to watch
   for `USER_CONTROL_PRESSED` messages with volume-up/down/mute commands.

2. **Query audio status**: When a volume key is detected, sends
   `GIVE_AUDIO_STATUS` to your audio system (logical address 5) and waits
   for the `REPORT_AUDIO_STATUS` reply containing the actual volume level.

3. **Show OSD**: Pushes the volume percentage to the frontend, which displays
   a floating bar over your game/video (like a TV's native volume indicator)
   that auto-hides after 1.5 seconds.

## Troubleshooting

### "cec-ctl not found"

Install v4l-utils:

```bash
sudo pacman -S v4l-utils  # on SteamOS/Arch
```

Then restart Decky Loader:

```bash
sudo systemctl restart plugin_loader
```

### "Monitor All mode is not supported, falling back to regular monitoring"

This is expected — the plugin still works in regular monitoring mode.

### No volume changes detected

1. Check the plugin log: `tail -f /tmp/decky-cec-volume.log`
2. Manually test monitoring in desktop mode:
   ```bash
   sudo cec-ctl -M
   ```
   Press volume keys on your remote — you should see `USER_CONTROL_PRESSED`
   messages. If not, your remote might be controlling the TV or speaker
   directly without sending CEC commands visible on the bus.

### Volume queries return FEATURE_ABORT

Your audio system doesn't support CEC audio status reporting. Unfortunately
this means the plugin won't work with your hardware — this is a speaker/AVR
limitation, not a plugin bug.

### Permission errors / "Operation not permitted"

Decky Loader should be running as root via systemd. Check the service status:

```bash
sudo systemctl status plugin_loader
```

If it's not running as root, reinstall Decky Loader using the official installer.

## Configuration

If your audio system uses a different logical address than 5, edit `main.py`:

```python
self.audio_addr = "5"  # Change this to your audio system's address
```

Run `cec-ctl -S` to see all logical addresses on your CEC bus.

## Credits

Built using:
- [Decky Loader](https://github.com/SteamDeckHomebrew/decky-loader)
- cec-ctl from [v4l-utils](https://git.linuxtv.org/v4l-utils.git)
