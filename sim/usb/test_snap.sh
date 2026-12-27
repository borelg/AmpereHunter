#!/bin/bash
# Tests the installed snap. /dev/ttyACM0 must be a (virtual) Ampere Hunter.
set -eux
dir=$(mktemp -d -p "$HOME" snap-test.XXXX)
cd "$dir"

amperehunter --version
amperehunter record 2s --demo -o demo.ampere
amperehunter report demo.ampere

# Without permission, the message says what to do
sudo snap disconnect amperehunter:raw-usb || true
if amperehunter info 2> message; then exit 1; fi
cat message
grep 'snap connect amperehunter:raw-usb' message
if amperehunter info --port /dev/ttyACM0 2> message; then exit 1; fi
cat message
grep 'snap connect amperehunter:raw-usb' message

sudo snap connect amperehunter:raw-usb
# The virtual device is not at the place of a real one, so it cannot be found without --port. Check the rule instead
sudo grep -F '/sys/devices/pci**/usb[0-9]** r,' /var/lib/snapd/apparmor/profiles/snap.amperehunter.amperehunter
amperehunter info --port /dev/ttyACM0
amperehunter record 5s --press 0 --port /dev/ttyACM0 -o usb.ampere
amperehunter report usb.ampere --json | tee report.json
python3 -c 'import json; r = json.load(open("report.json")); assert r["lost_time"] == 0 and r["total"]["time"] > 4.9'

# The terminal interface: record, stop, quit without saving
{ sleep 4; printf r; sleep 4; printf r; sleep 1; printf q; sleep 1; printf '\t\r'; sleep 2; } |
  TERM=xterm-256color timeout 40 script -qec 'stty rows 40 cols 134; amperehunter tui --port /dev/ttyACM0' screen > /dev/null
grep -a 'connected' screen > /dev/null
grep -a 'REC' screen > /dev/null
echo "all passed"
