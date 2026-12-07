-- check-replies.applescript
-- Takes "address|YYYY-MM-DD" pairs as arguments, where the date is when you sent to that
-- person. For each, prints "address|date<TAB>yes" if they have written to you SINCE that
-- date, or "...<TAB>no" if they have not.
--
--   osascript check-replies.applescript "someone@example.com|2026-12-01"
--
-- ⚠️ The date matters and is not optional. Without it, anyone you have ever exchanged mail
-- with counts as having replied, so every thread to a known contact is silently hidden.
-- That bug existed here briefly on 2026-12-07.
--
-- It reads the SENDER and DATE RECEIVED of incoming messages and counts them. It never
-- reads a message body, and never reports a subject or anything else about an incoming
-- mail. One yes or no per pair you asked about is all that leaves it.

on isoToDate(iso)
	set y to (text 1 thru 4 of iso) as integer
	set m to (text 6 thru 7 of iso) as integer
	set d to (text 9 thru 10 of iso) as integer
	set theDate to current date
	set time of theDate to 0
	set day of theDate to 1
	set year of theDate to y
	set month of theDate to m
	set day of theDate to d
	return theDate
end isoToDate

on run argv
	set TAB to ASCII character 9
	set outLines to {}

	with timeout of 1800 seconds
		tell application "Mail"
			repeat with a in argv
				set pair to a as string
				if pair is not "" then
					set verdict to "no"
					try
						set AppleScript's text item delimiters to "|"
						set bits to text items of pair
						set theAddr to item 1 of bits
						set sentOn to my isoToDate(item 2 of bits)
						if (count of (every message of inbox whose sender contains theAddr and date received > sentOn)) > 0 then
							set verdict to "yes"
						end if
					end try
					set end of outLines to pair & TAB & verdict
				end if
			end repeat
		end tell
	end timeout

	set AppleScript's text item delimiters to linefeed
	return outLines as string
end run
