#!/bin/bash
# set-flag.sh - change or clear the flag on one flagged message in Apple Mail's Sent box.
#
# Usage:
#   ./set-flag.sh clear  <recipient-address> <subject>
#   ./set-flag.sh red    <recipient-address> <subject>
#   ./set-flag.sh orange <recipient-address> <subject>
#   ./set-flag.sh grey   <recipient-address> <subject>
#
# The subject is matched with any leading Re:/Fwd: ignored, so a whole thread is
# handled in one call. It writes a flag and nothing else. It reads subject,
# recipient and flag state to find the message. It never reads a message body:
# there is no body-reading property anywhere in this file.
set -euo pipefail

COLOUR="${1:-}"
ADDR="${2:-}"
SUBJ="${3:-}"

if [ -z "$COLOUR" ] || [ -z "$ADDR" ] || [ -z "$SUBJ" ]; then
  echo "usage: $0 clear|red|orange|grey <address> <subject>" >&2
  exit 2
fi

case "$COLOUR" in
  clear)  IDX=-1 ;;
  red)    IDX=0 ;;
  orange) IDX=1 ;;
  grey)   IDX=6 ;;
  *) echo "unknown colour: $COLOUR (use clear, red, orange or grey)" >&2; exit 2 ;;
esac

# Strip Re:/Fwd: so the key matches the one followups.py uses.
BARE="$(printf '%s' "$SUBJ" | sed -E 's/^([Rr][Ee]|[Ff][Ww][Dd]?)[[:space:]]*:[[:space:]]*//g')"

COUNT="$(IDX="$IDX" ADDR="$ADDR" BARE="$BARE" osascript <<'OSA'
set theIdx to (system attribute "IDX") as integer
set theAddr to system attribute "ADDR"
set theBare to system attribute "BARE"

tell application "Mail"
	set hits to 0
	-- Candidates are matched on subject, not on flag state, so a message that was
	-- unflagged can be flagged again. Subject is a header field, never a body.
	set candidates to (every message of sent mailbox whose subject contains theBare)
	repeat with m in candidates
		try
			set s to subject of m
			-- same bare-subject comparison, done in AppleScript
			repeat 3 times
				if s starts with "Re: " then
					set s to text 5 thru -1 of s
				else if s starts with "RE: " then
					set s to text 5 thru -1 of s
				else if s starts with "Fwd: " then
					set s to text 6 thru -1 of s
				else if s starts with "FW: " then
					set s to text 5 thru -1 of s
				end if
			end repeat

			set matchAddr to false
			try
				set rcps to to recipients of m
				if (count of rcps) > 0 then
					if (address of item 1 of rcps) is theAddr then set matchAddr to true
				end if
			end try

			if matchAddr and s is theBare then
				if theIdx is -1 then
					set flagged status of m to false
				else
					set flag index of m to theIdx
				end if
				set hits to hits + 1
			end if
		end try
	end repeat
	return hits as string
end tell
OSA
)"

echo "$COLOUR: $COUNT message(s) updated for $ADDR / $BARE"
[ "$COUNT" -gt 0 ] || exit 1
