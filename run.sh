#!/bin/bash
# run.sh - the 8am follow-up reminder.
#
# Reads flagged messages in Apple Mail's Sent box, works out what still needs
# chasing, and emails you the subject lines. Nothing else.
#
# Pass --send to have Apple Mail email it to you. Without it, the list is printed
# and nothing is sent, which is how you test it.
#
# No part of this reads a message body, and nothing here reaches the network.
set -euo pipefail
cd "$(dirname "$0")"

TO="${FOLLOWUP_TO:-}"
# Which account sends it. Leave FOLLOWUP_FROM unset and the first ENABLED account is
# used. This matters: if Mail's default account is disabled, an outgoing message with no
# sender set is parked in the Outbox and never leaves. Nothing warns you.
FROM="${FOLLOWUP_FROM:-}"

LIST="$(osascript scan-flagged.applescript | ./followups.py || true)"

# followups.py exits 1 when there is nothing to chase. Stay quiet on those days.
if [ -z "$LIST" ] || printf '%s' "$LIST" | grep -q "^Nothing to chase"; then
  echo "$(date '+%F %T') nothing to chase" >> run.log
  exit 0
fi

echo "$(date '+%F %T') $(printf '%s' "$LIST" | grep -cF 'Subject line:') to chase" >> run.log

if [ "${1:-}" != "--send" ]; then
  printf '%s\n' "$LIST"
  exit 0
fi

[ -n "$TO" ] || { echo "set FOLLOWUP_TO first" >&2; exit 1; }

# One source of truth for the subject, so the email and the list always agree.
SUBJ="$(./followups.py --subject)"

# ⚠ The body goes via a FILE, not an environment variable. AppleScript's
# `system attribute` mangles anything non-ASCII: the flag emoji came out as "üü†"
# in a real email on 2026-12-07. Reading the file `as «class utf8»` keeps them intact.
BODYFILE="$(mktemp -t followups)"
trap 'rm -f "$BODYFILE"' EXIT
printf '%s' "$LIST" > "$BODYFILE"

TO="$TO" FROM="$FROM" SUBJ="$SUBJ" BODYFILE="$BODYFILE" osascript <<'OSA'
set theBody to (read (POSIX file (system attribute "BODYFILE")) as «class utf8»)
set theTo to system attribute "TO"
set theFrom to system attribute "FROM"
set theSubj to system attribute "SUBJ"

with timeout of 600 seconds
	tell application "Mail"
		-- Resolve a sender that can actually send.
		if theFrom is "" then
			repeat with a in every account
				set isOn to false
				set addrList to {}
				try
					set isOn to ((enabled of a) as boolean)
				end try
				try
					set addrList to (email addresses of a)
				end try
				if isOn and theFrom is "" then
					if (count of addrList) > 0 then
						set theFrom to ((item 1 of addrList) as string)
					end if
				end if
			end repeat
		end if
		if theFrom is "" then error "no enabled Mail account to send from"

		set msg to make new outgoing message with properties {subject:theSubj, content:theBody, visible:false, sender:theFrom}
		tell msg to make new to recipient at end of to recipients with properties {address:theTo}
		send msg

		-- `send` only queues it. Mail flushes the Outbox on its next send/receive, which
		-- may be a long way off, so nudge it. Without this the 8am reminder can sit in the
		-- Outbox for hours and nothing warns you.
		try
			check for new mail
		end try
	end tell
end timeout
return ""
OSA

echo "$(date '+%F %T') sent to $TO" >> run.log
