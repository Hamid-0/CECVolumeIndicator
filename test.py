#!/usr/bin/env python3
"""
Test script to verify CEC input device reading works
"""
import struct
import sys
import glob

def find_cec_device():
    """Find the CEC input device by searching /sys/class/input/"""
    try:
        # Look for input devices with "cec" in their name
        for event_path in glob.glob("/sys/class/input/event*/device/name"):
            with open(event_path, "r") as f:
                name = f.read().strip().lower()
                if "cec" in name:
                    # Extract event number from path like /sys/class/input/event7/device/name
                    event_num = event_path.split("/")[4]  # event7
                    device_path = f"/dev/input/{event_num}"
                    print(f"Found CEC device: {name} at {device_path}")
                    return device_path
    except Exception as e:
        print(f"Error finding CEC device: {e}")
    
    return None

# Linux input event codes
EV_KEY = 0x01
KEY_VOLUMEUP = 115
KEY_VOLUMEDOWN = 114
KEY_MUTE = 113

def main():
    device = find_cec_device()
    if not device:
        print("ERROR: Could not find CEC input device")
        return 1
    
    print(f"\nOpening {device}...")
    try:
        f = open(device, 'rb', buffering=0)
        print("Successfully opened!")
        print("\nWaiting for CEC remote button presses...")
        print("Press volume up/down or mute on your CEC remote")
        print("Press Ctrl+C to stop\n")
        
        event_format = "llHHi"
        event_size = struct.calcsize(event_format)
        
        while True:
            data = f.read(event_size)
            if not data or len(data) < event_size:
                continue
            
            tv_sec, tv_usec, ev_type, code, value = struct.unpack(event_format, data)
            
            # Only show key events
            if ev_type == EV_KEY:
                key_name = {
                    KEY_VOLUMEUP: "VOLUMEUP",
                    KEY_VOLUMEDOWN: "VOLUMEDOWN",
                    KEY_MUTE: "MUTE"
                }.get(code, f"KEY_{code}")
                
                action = {0: "release", 1: "press", 2: "repeat"}.get(value, f"value={value}")
                print(f"[{tv_sec}.{tv_usec:06d}] {key_name} {action}")
                
    except PermissionError:
        print("ERROR: Permission denied - may need to run as root or add user to input group")
        return 1
    except KeyboardInterrupt:
        print("\nStopped")
        return 0
    except Exception as e:
        print(f"ERROR: {e}")
        return 1

if __name__ == "__main__":
    sys.exit(main())
