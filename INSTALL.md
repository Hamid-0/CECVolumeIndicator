# Installation Instructions

## Option 1: Development Install (Easy - No Build Required)

Decky can load plugins in development mode without pre-building. This is the fastest way to test:

### 1. Check if Decky homebrew directory exists

```bash
ls ~/homebrew/plugins
```

If it doesn't exist, Decky isn't installed or uses a different path.

### 2. Copy plugin to Decky's plugins directory

```bash
# Create a symlink so changes are reflected immediately
ln -s /home/deck/Workspace/CECVolumeIndicator-decky ~/homebrew/plugins/cec-volume-osd

# OR copy it if you prefer
# cp -r /home/deck/Workspace/CECVolumeIndicator-decky ~/homebrew/plugins/cec-volume-osd
```

### 3. Restart Decky Loader

```bash
sudo systemctl restart plugin_loader
```

Or go to Decky settings in Gaming Mode and choose "Reload plugins"

### 4. Check the plugin loaded

- Open Quick Access Menu (... button)
- Look for the volume icon in the Decky plugin list
- Open "CEC Volume OSD"

### 5. Monitor logs for debugging

```bash
# Watch Decky's main log
journalctl -u plugin_loader -f

# Watch our plugin's log
tail -f /tmp/decky-cec-volume.log
```

## Option 2: Build and Install (Requires Node.js)

If you want a production build:

### 1. Install Node.js and pnpm

On SteamOS, you'll need to disable read-only mode first:

```bash
sudo steamos-readonly disable
sudo pacman -S nodejs npm
sudo npm install -g pnpm
sudo steamos-readonly enable
```

### 2. Build the plugin

```bash
cd /home/deck/Workspace/CECVolumeIndicator-decky
pnpm install
pnpm run build
```

### 3. Install to Decky

```bash
cp -r /home/deck/Workspace/CECVolumeIndicator-decky ~/homebrew/plugins/cec-volume-osd
sudo systemctl restart plugin_loader
```

## Testing

Once installed:

1. **Check the plugin appears** in Quick Access Menu
2. **Press volume up/down** on your TV/AVR remote
3. **You should see**:
   - A floating volume bar appear at the top center of the screen
   - The volume percentage in the Decky panel update
   - Log entries in `/tmp/decky-cec-volume.log`

## Troubleshooting

### Plugin doesn't appear in Decky

Check Decky logs:
```bash
journalctl -u plugin_loader -f
```

Look for errors mentioning cec-volume-osd

### No volume changes detected

1. Check the plugin log:
   ```bash
   tail -f /tmp/decky-cec-volume.log
   ```

2. Test CEC manually in desktop mode:
   ```bash
   sudo cec-ctl -M
   ```
   Press volume buttons - you should see USER_CONTROL_PRESSED messages

3. Test audio status query:
   ```bash
   sudo cec-ctl -t 5 --give-audio-status -r
   ```
   Should return REPORT_AUDIO_STATUS with volume level

### "cec-ctl not found"

Install v4l-utils:
```bash
sudo steamos-readonly disable
sudo pacman -S v4l-utils
sudo steamos-readonly enable
sudo systemctl restart plugin_loader
```

### Permission errors

Decky should run as root. Check:
```bash
sudo systemctl status plugin_loader
```

Look for "User: root" in the service info.
