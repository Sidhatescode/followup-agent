-- scan-flagged.applescript
-- Reads FLAGGED messages in Apple Mail's Sent mailbox and prints one TSV row each.
-- It reads: date sent, days since, flag colour index, first recipient, subject.
-- It NEVER reads a message body. Verify with the check in README.md, which greps the
-- scripts in this folder for the AppleScript property that would return one. It finds
-- nothing.
--
-- Reply detection is NOT done here. It is the expensive part, so it runs separately in
-- check-replies.applescript, against only the few threads that survive triage.

on isoDate(d)
	set y to year of d as integer
	set m to (month of d as integer)
	set dd to day of d as integer
	set mm to text -2 thru -1 of ("0" & m)
	set ddd to text -2 thru -1 of ("0" & dd)
	return (y as string) & "-" & mm & "-" & ddd
end isoDate

with timeout of 1800 seconds
tell application "Mail"
	set TAB to ASCII character 9
	set outLines to {}
	set flaggedSent to (every message of sent mailbox whose flagged status is true)

	repeat with m in flaggedSent
		try
			set theSubject to subject of m
			set theDateSent to date sent of m
			set theIdx to flag index of m

			-- first recipient only; that is all the chase needs
			set theAddr to ""
			set theName to ""
			try
				set rcps to to recipients of m
				if (count of rcps) > 0 then
					set theAddr to address of item 1 of rcps
					try
						set theName to name of item 1 of rcps
					end try
				end if
			end try

			set daysAgo to (((current date) - theDateSent) / days) as integer

			set end of outLines to my isoDate(theDateSent) & TAB & (daysAgo as string) & TAB & (theIdx as string) & TAB & theAddr & TAB & theName & TAB & theSubject
		end try
	end repeat

	set AppleScript's text item delimiters to linefeed
	return outLines as string
end tell
end timeout
