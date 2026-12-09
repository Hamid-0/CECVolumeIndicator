#!/usr/bin/env python3
"""
Standalone test for the CEC volume parsing logic.

Usage:
  python test_parse.py              # run with mock cec-ctl output
  python test_parse.py --live       # pipe real cec-ctl -M output
  python -m pdb test_parse.py       # step through with debugger
"""

import asyncio
import re
import sys


# -- Parsing logic (copied from main.py for isolation) ----------------------

last_volume = None
last_muted = None
staged_volume = None
staged_muted = None
has_staged_update = False
emit_log: list[tuple[int, bool]] = []
event_log: list[str] = []


def parse_audio_block(lines: list[str]) -> tuple[int | None, bool]:
    global staged_volume, staged_muted, has_staged_update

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
        staged_volume = volume
        staged_muted = muted
        has_staged_update = True
        event_log.append(f"STAGE   volume={volume} muted={muted}")
        print(f"  STAGE -> volume={volume} muted={muted} (waiting for POLL)")


def handle_pending(source: str):
    event_log.append(f"PENDING ({source})")
    print(f"  PENDING ({source})")


def handle_update():
    global staged_volume, staged_muted, has_staged_update, last_volume, last_muted

    if not has_staged_update:
        return

    has_staged_update = False
    volume, muted = staged_volume, staged_muted

    if volume != last_volume or muted != last_muted:
        last_volume = volume
        last_muted = muted
        emit_log.append((volume, muted))
        event_log.append(f"UPDATE  volume={volume} muted={muted}")
        print(f"  EMIT -> volume={volume} muted={muted}")
    else:
        print(f"  (unchanged, skipped)")


# -- Monitor loop (mirrors main.py _start_monitor) --------------------------

VOLUME_CMDS = ("volume-up", "volume-down", "mute", "0x41", "0x42", "0x43")


async def run_monitor(input_stream):
    in_audio_report = False
    in_user_control = False
    block: list[str] = []

    async for raw_line in input_stream:
        line = raw_line.decode(errors="ignore").rstrip()

        if "REPORT_AUDIO_STATUS" in line:
            if in_audio_report:
                parse_audio_block(block)
            in_audio_report = True
            block = [line]
            print(f"\n>>> {line}")
            continue

        if in_audio_report:
            if line.startswith("\t"):
                block.append(line)
                print(f"    {line}")
                continue
            parse_audio_block(block)
            in_audio_report = False
            block = []

        if "USER_CONTROL_PRESSED" in line:
            in_user_control = True
            print(f"\n>>> {line}")
            continue

        if in_user_control and line.startswith("\t"):
            if any(cmd in line for cmd in VOLUME_CMDS):
                handle_pending("USER_CONTROL_PRESSED")
            in_user_control = False
            continue

        in_user_control = False

        if "POLL" in line and has_staged_update:
            print(f"\n>>> {line}")
            handle_update()
            continue

    # flush trailing block
    if in_audio_report and block:
        parse_audio_block(block)


# -- Mock data ---------------------------------------------------------------

# Normal flow: UCP -> REPORT_AUDIO_STATUS -> POLL
MOCK_FULL_FLOW = b"""\
USER_CONTROL_PRESSED (0x44), from 'Playback Device 2' (4), to 'Audio System' (5)
\tui-cmd: volume-up (0x41)
REPORT_AUDIO_STATUS (0x7a), from 'Audio System' (5), to 'Broadcast' (0)
\taud-mute-status: off (0)
\taud-vol-status: 61
Received from TV to Playback Device 2 (0 to 8): POLL
"""

# Multiple rapid presses
MOCK_RAPID = b"""\
USER_CONTROL_PRESSED (0x44), from 'Playback Device 2' (4), to 'Audio System' (5)
\tui-cmd: volume-up (0x41)
REPORT_AUDIO_STATUS (0x7a), from 'Audio System' (5), to 'Broadcast' (0)
\taud-mute-status: off (0)
\taud-vol-status: 50
USER_CONTROL_PRESSED (0x44), from 'Playback Device 2' (4), to 'Audio System' (5)
\tui-cmd: volume-up (0x41)
REPORT_AUDIO_STATUS (0x7a), from 'Audio System' (5), to 'Broadcast' (0)
\taud-mute-status: off (0)
\taud-vol-status: 51
Received from TV to Playback Device 2 (0 to 8): POLL
"""

# Mute toggle
MOCK_MUTE = b"""\
USER_CONTROL_PRESSED (0x44), from 'Playback Device 2' (4), to 'Audio System' (5)
\tui-cmd: mute (0x43)
REPORT_AUDIO_STATUS (0x7a), from 'Audio System' (5), to 'Broadcast' (0)
\taud-mute-status: on (1)
\taud-vol-status: 52
Received from TV to Playback Device 2 (0 to 8): POLL
"""

# Non-volume UCP (should NOT trigger pending)
MOCK_NON_VOLUME = b"""\
USER_CONTROL_PRESSED (0x44), from 'Playback Device 2' (4), to 'Audio System' (5)
\tui-cmd: play (0x44)
REPORT_AUDIO_STATUS (0x7a), from 'Audio System' (5), to 'Broadcast' (0)
\taud-mute-status: off (0)
\taud-vol-status: 52
Received from TV to Playback Device 2 (0 to 8): POLL
"""

# REPORT_AUDIO_STATUS without POLL (no update should fire)
MOCK_NO_POLL = b"""\
USER_CONTROL_PRESSED (0x44), from 'Playback Device 2' (4), to 'Audio System' (5)
\tui-cmd: volume-up (0x41)
REPORT_AUDIO_STATUS (0x7a), from 'Audio System' (5), to 'Broadcast' (0)
\taud-mute-status: off (0)
\taud-vol-status: 55
"""


async def run_mock(data: bytes):
    lines = data.split(b"\n")

    async def gen():
        for line in lines:
            if line:
                yield line + b"\n"

    await run_monitor(gen())


async def run_live():
    proc = await asyncio.create_subprocess_exec(
        "stdbuf", "-oL", "cec-ctl", "-M",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    print("Listening to live cec-ctl -M output. Press Ctrl+C to stop.\n")
    try:
        await run_monitor(proc.stdout)
    except KeyboardInterrupt:
        pass
    finally:
        proc.terminate()


async def main():
    global last_volume, last_muted, staged_volume, staged_muted
    global has_staged_update, emit_log, event_log

    if "--live" in sys.argv:
        await run_live()
        return

    # -- Test 1: full flow: UCP -> REPORT -> POLL --
    print("=" * 60)
    print("TEST 1: Full flow (UCP volume-up -> REPORT -> POLL)")
    print("=" * 60)
    last_volume = None
    last_muted = None
    staged_volume = None
    staged_muted = None
    has_staged_update = False
    emit_log.clear()
    event_log.clear()
    await run_mock(MOCK_FULL_FLOW)
    print(f"\nEvent order:")
    for i, ev in enumerate(event_log):
        print(f"  [{i}] {ev}")
    print(f"Expected: PENDING from UCP, STAGE from report, UPDATE from POLL")

    # -- Test 2: rapid presses (only last POLL emits) --
    print("\n" + "=" * 60)
    print("TEST 2: Rapid presses (two UCP+REPORT, one POLL)")
    print("=" * 60)
    last_volume = None
    last_muted = None
    staged_volume = None
    staged_muted = None
    has_staged_update = False
    emit_log.clear()
    event_log.clear()
    await run_mock(MOCK_RAPID)
    print(f"\nEvent order:")
    for i, ev in enumerate(event_log):
        print(f"  [{i}] {ev}")
    print(f"Expected: 2x PENDING, 2x STAGE, 1x UPDATE (volume=51)")

    # -- Test 3: mute toggle --
    print("\n" + "=" * 60)
    print("TEST 3: Mute toggle (UCP mute -> REPORT -> POLL)")
    print("=" * 60)
    last_volume = None
    last_muted = None
    staged_volume = None
    staged_muted = None
    has_staged_update = False
    emit_log.clear()
    event_log.clear()
    await run_mock(MOCK_MUTE)
    print(f"\nEvent order:")
    for i, ev in enumerate(event_log):
        print(f"  [{i}] {ev}")
    print(f"Expected: PENDING, STAGE, UPDATE (muted=True)")

    # -- Test 4: non-volume UCP (no pending) --
    print("\n" + "=" * 60)
    print("TEST 4: Non-volume UCP (play command, no glow)")
    print("=" * 60)
    last_volume = None
    last_muted = None
    staged_volume = None
    staged_muted = None
    has_staged_update = False
    emit_log.clear()
    event_log.clear()
    await run_mock(MOCK_NON_VOLUME)
    print(f"\nEvent order:")
    for i, ev in enumerate(event_log):
        print(f"  [{i}] {ev}")
    print(f"Expected: STAGE from report, UPDATE from POLL (no PENDING)")

    # -- Test 5: REPORT without POLL (stays staged, no update) --
    print("\n" + "=" * 60)
    print("TEST 5: REPORT without POLL (no update fires)")
    print("=" * 60)
    last_volume = None
    last_muted = None
    staged_volume = None
    staged_muted = None
    has_staged_update = False
    emit_log.clear()
    event_log.clear()
    await run_mock(MOCK_NO_POLL)
    print(f"\nEvent order:")
    for i, ev in enumerate(event_log):
        print(f"  [{i}] {ev}")
    print(f"Expected: PENDING, STAGE only (no UPDATE, no POLL)")


if __name__ == "__main__":
    asyncio.run(main())
