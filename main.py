"""
Decky plugin backend: CEC Volume OSD

Strategy:
  1. Start `cec-ctl -M` in monitor mode to passively watch all CEC traffic.
  2. Parse REPORT_AUDIO_STATUS messages (aud-vol-status, aud-mute-status)
     as they appear on the bus and push updates to the frontend.
  3. The frontend Refresh button triggers a one-shot `--give-audio-status`
     query for an immediate update.
  4. Only emit when the value actually changes to avoid flooding the frontend.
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
        self._staged_volume = None
        self._staged_muted = None
        self._has_staged_update = False
        decky.logger.info("Starting CEC Volume OSD plugin")
        self.monitor_task = asyncio.create_task(self._start_monitor())

    async def _start_monitor(self):
        """Launch cec-ctl -M and read its output line by line."""
        try:
            self.monitor_proc = await asyncio.create_subprocess_exec(
                "stdbuf", "-oL", "cec-ctl", "-M",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            decky.logger.info("cec-ctl monitor started")

            asyncio.create_task(self._log_stderr())

            in_audio_report = False
            in_user_control = False
            block: list[str] = []

            async for raw_line in self.monitor_proc.stdout:
                line = raw_line.decode(errors="ignore").rstrip()
                decky.logger.info(line)

               
                if "REPORT_AUDIO_STATUS" in line:
                    if in_audio_report:
                        self._parse_audio_block(block)
                    in_audio_report = True
                    block = [line]
                    continue

                if in_audio_report:
                    if line.startswith("\t"):
                        block.append(line)
                        continue
                    self._parse_audio_block(block)
                    in_audio_report = False
                    block = []

                if "USER_CONTROL_PRESSED" in line:
                    in_user_control = True
                    continue

                if in_user_control:
                    asyncio.get_event_loop().create_task(
                        self._emit_pending()
                    )
                    in_user_control = False

                if "POLL" in line and self._has_staged_update:
                    self._has_staged_update = False
                    asyncio.get_event_loop().create_task(
                        self._emit_volume(
                            self._staged_volume, self._staged_muted
                        )
                    )
                    continue

        except asyncio.CancelledError:
            raise
        except FileNotFoundError:
            decky.logger.error("cec-ctl not found — is cec-utils installed?")
        except Exception as e:
            decky.logger.error(f"Monitor error: {e}")

    async def _log_stderr(self):
        """Log stderr from cec-ctl."""
        try:
            async for raw_line in self.monitor_proc.stderr:
                line = raw_line.decode(errors="ignore").rstrip()
                if line:
                    decky.logger.warning(f"cec-ctl: {line}")
        except Exception:
            pass

    def _parse_audio_block(self, lines: list[str]):
        """Parse REPORT_AUDIO_STATUS and stage values for emission on POLL."""
        volume = None
        muted = False

        for line in lines:
            vol_match = re.search(r'aud-vol-status:\s*(\d+)', line)
            if vol_match:
                volume = int(vol_match.group(1))

            mute_match = re.search(r'aud-mute-status:\s*(on|off)', line)
            if mute_match:
                muted = (mute_match.group(1) == "on")

        if volume is not None:
            self._staged_volume = volumex``
            self._staged_muted = muted
            self._has_staged_update = True
            decky.logger.info(
                f"Staged volume={volume} muted={muted} (waiting for POLL)"
            )

    async def _emit_pending(self):
        """Emit immediately when USER_CONTROL_PRESSED (volume) is seen."""
        try:
            await decky.emit("cec_volume_pending")
        except Exception as e:
            decky.logger.error(f"Failed to emit pending event: {e}")

    async def _emit_volume(self, volume: int, muted: bool):
        """Emit volume update to frontend."""
        try:
            await decky.emit("cec_volume_update", volume, muted)
        except Exception as e:
            decky.logger.error(f"Failed to emit event: {e}")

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
