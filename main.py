"""
Decky plugin backend: CEC Volume OSD

Strategy:
  1. Start `cec-ctl -M` in monitor mode to passively watch all CEC traffic.
  2. Parse REPORT_AUDIO_STATUS messages (aud-vol-status, aud-mute-status)
     as they appear on the bus and push updates to the frontend.
  3. The frontend Refresh button triggers a one-shot `--give-audio-status`
     query for an immediate update.
  4. Only emit when the value actually changes to avoid flooding the frontend.

Decky plugins run as root, so cec-ctl -M access is fine.
"""

import asyncio
import re
import decky


class Plugin:
    async def _main(self):
        self.monitor_task = None
        self.monitor_proc = None
        self.last_volume = None
        self.last_muted = None
        import os
        import pwd
        uid = os.getuid()
        username = pwd.getpwuid(uid).pw_name
        decky.logger.info(f"Starting CEC Volume OSD plugin as user: {username} (uid={uid})")
        self.monitor_task = asyncio.create_task(self._start_monitor())

    async def _start_monitor(self):
        """Launch cec-ctl -M and read its output line by line."""
        try:
            # Use stdbuf to force line buffering on cec-ctl's stdout
            # Plugin runs as root (via "root" flag in plugin.json), so cec-ctl -M has permission
            self.monitor_proc = await asyncio.create_subprocess_exec(
                "stdbuf", "-oL", "cec-ctl", "-M",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            decky.logger.info("cec-ctl monitor started")
            
            # Start a task to log stderr
            asyncio.create_task(self._log_stderr())

            # Accumulate lines for multi-line REPORT_AUDIO_STATUS blocks
            in_audio_report = False
            block: list[str] = []
            line_count = 0
            
            decky.logger.info("Starting to read stdout lines...")
            async for raw_line in self.monitor_proc.stdout:
                line_count += 1
                if line_count % 10 == 0:
                    decky.logger.info(f"Read {line_count} lines so far...")
                    
                line = raw_line.decode(errors="ignore").rstrip()
                
                # Only log non-empty lines that aren't part of the header
                if line and not line.startswith("\t"):
                    decky.logger.info(f"cec-ctl: {line}")

                if "REPORT_AUDIO_STATUS" in line:
                    decky.logger.info("Found REPORT_AUDIO_STATUS")
                    in_audio_report = True
                    block = [line]
                    continue

                if in_audio_report:
                    # Field lines are indented
                    if line.startswith("\t"):
                        decky.logger.info(f"Field: {line.strip()}")
                        block.append(line)
                        continue
                    # Non-indented line or empty line = block ended, parse it
                    decky.logger.info(f"Block ended, next line: {repr(line)}")
                    decky.logger.info(f"Parsing audio block with {len(block)} lines")
                    self._parse_audio_block(block)
                    in_audio_report = False
                    block = []
                    # Don't continue - let this line be processed normally
            
            decky.logger.info("stdout loop ended (EOF)")

        except asyncio.CancelledError:
            decky.logger.info("Monitor cancelled")
            raise
        except FileNotFoundError:
            decky.logger.error("cec-ctl not found — is cec-utils installed?")
        except Exception as e:
            decky.logger.error(f"Monitor error: {e}", exc_info=True)
    
    async def _log_stderr(self):
        """Log stderr from cec-ctl."""
        try:
            async for raw_line in self.monitor_proc.stderr:
                line = raw_line.decode(errors="ignore").rstrip()
                if line:
                    decky.logger.warning(f"cec-ctl stderr: {line}")
        except Exception as e:
            decky.logger.error(f"Error reading stderr: {e}")

    def _parse_audio_block(self, lines: list[str]):
        """Parse a REPORT_AUDIO_STATUS block from cec-ctl -M output."""
        decky.logger.debug(f"Parsing block: {lines}")
        volume = None
        muted = False

        for line in lines:
            vol_match = re.search(r'aud-vol-status:\s*(\d+)', line)
            if vol_match:
                volume = int(vol_match.group(1))
                decky.logger.debug(f"Extracted volume: {volume}")

            mute_match = re.search(r'aud-mute-status:\s*(on|off)', line)
            if mute_match:
                muted = (mute_match.group(1) == "on")
                decky.logger.debug(f"Extracted muted: {muted}")

        if volume is not None:
            if volume != self.last_volume or muted != self.last_muted:
                self.last_volume = volume
                self.last_muted = muted
                decky.logger.info(f"Audio status: volume={volume} muted={muted}")
                try:
                    asyncio.get_event_loop().create_task(
                        decky.emit("cec_volume_update", volume, muted)
                    )
                except Exception as e:
                    decky.logger.error(f"Failed to emit event: {e}")
        else:
            decky.logger.warning(f"No volume found in block: {lines}")

    async def get_current_volume(self):
        """Frontend-callable: one-shot query for immediate volume status."""
        try:
            proc = await asyncio.create_subprocess_exec(
                "cec-ctl", "-t", "5", "--give-audio-status", "-r",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL,
            )
            stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=5)
            output = stdout.decode(errors="ignore")

            vol_match = re.search(r'aud-vol-status:\s*(\d+)', output)
            mute_match = re.search(r'aud-mute-status:\s*(on|off)', output)

            if vol_match:
                volume = int(vol_match.group(1))
                muted = mute_match.group(1) == "on" if mute_match else False
                self.last_volume = volume
                self.last_muted = muted
                decky.logger.info(f"Manual query: volume={volume} muted={muted}")
                asyncio.create_task(
                    decky.emit("cec_volume_update", volume, muted)
                )
        except Exception as e:
            decky.logger.error(f"Manual query failed: {e}")

        return True

    async def _unload(self):
        decky.logger.info("Unloading CEC Volume OSD plugin")

        if self.monitor_proc and self.monitor_proc.returncode is None:
            self.monitor_proc.terminate()
            try:
                await asyncio.wait_for(self.monitor_proc.wait(), timeout=3)
            except asyncio.TimeoutError:
                self.monitor_proc.kill()

        if self.monitor_task and not self.monitor_task.done():
            self.monitor_task.cancel()
            try:
                await self.monitor_task
            except asyncio.CancelledError:
                pass
