# Setting this up

On the Mac that runs Apple Mail, open Claude Code and say: **"clone
https://github.com/Sidhatescode/followup-agent and follow its SETUP.md."**

It will do the steps below. They take about ten minutes, most of it waiting for one
permission dialog that a real person has to click.

You need: a Mac, Apple Mail set up with the account you send from, and Claude Code.

---

## 1. Get it and put it in place

```bash
cd ~ && git clone https://github.com/Sidhatescode/followup-agent.git
```

The clone above already puts it at `~/followup-agent`. Then:

```bash
cd ~/followup-agent && cp -n memory.example.md memory.md && chmod +x followups.py run.sh set-flag.sh
```

`memory.md` is yours and is never overwritten by an update. `memory.example.md` is just the
template it starts from.

## 2. Install the agent

```bash
mkdir -p ~/.claude/agents
cp ~/followup-agent/followups-agent.md ~/.claude/agents/followups.md
```

## 3. Grant Mail access, in the foreground, once

Run this and click **OK** on the dialog that appears. The dialog must be answered by a
real person at the keyboard; nothing else in this setup works until it is.

```bash
cd ~/followup-agent && osascript -e 'tell application "Mail" to return (count of accounts) as string'
```

A number means it worked. "Not authorized to send Apple events" means the dialog was
declined: fix it in System Settings, Privacy and Security, Automation, and tick Mail
under Terminal.

## 4. Check the flag colours on this Mac

Flag one sent email red, one orange. Then:

```bash
cd ~/followup-agent && osascript scan-flagged.applescript | awk -F'\t' '{print "idx="$3"  "$6}'
```

Red should be `idx=0` and orange `idx=1`. If they are not, edit the `RED`, `ORANGE` and
`GREY` lines near the top of `followups.py` to match what you saw. **Do not skip this** —
the whole triage depends on it, and Apple has changed the order before.

The first run can take a few minutes on a large mailbox. That is Mail, not the script.

## 5. See the list

```bash
cd ~/followup-agent && osascript scan-flagged.applescript | ./followups.py
```

You should get your two flagged subject lines, grouped red then orange.

## 6. Lock it down

This is the step that makes "it does not read my email" true rather than merely promised.
Open `permissions.json`, replace `USERNAME` with the output of `whoami`, and merge its
`permissions` block into `~/.claude/settings.json`. If that file already has a
`permissions` key, add these entries to the existing `allow` and `deny` lists rather than
replacing them.

Then check it bites. In Claude Code, ask the follow-up agent to read the body of one of
the flagged emails. **It should be refused.** If it answers with the contents, the rules
are not in the right file — check for a `~/.claude/settings.local.json` overriding it.

## 7. Turn on the 8am email

Edit `com.aiplusfrnds.followups.plist`: replace the `CHANGEME` path with the real path to
`run.sh` (`echo ~/followup-agent/run.sh`), and the `CHANGEME@example.com` with the address
the morning reminder should go to.

⚠️ **Check which account will send it.** Run this; if the first enabled account is not the
one he wants mail to come from, add a `FOLLOWUP_FROM` entry to the plist's
`EnvironmentVariables` with the right address:

```bash
osascript -e 'tell application "Mail" to repeat with a in every account
try
if (enabled of a) then return (item 1 of email addresses of a)
end try
end repeat'
```

Then:

```bash
cp ~/followup-agent/com.aiplusfrnds.followups.plist ~/Library/LaunchAgents/
launchctl load ~/Library/LaunchAgents/com.aiplusfrnds.followups.plist
launchctl kickstart -k gui/$(id -u)/com.aiplusfrnds.followups
```

Wait a few minutes, then check for the email, and:

```bash
cat /tmp/followups.err; tail -3 ~/followup-agent/run.log
launchctl list com.aiplusfrnds.followups | grep LastExitStatus
osascript -e 'tell application "Mail" to return (count of (every message of outbox)) as string'
```

`LastExitStatus = 0`, an empty stderr and an **empty Outbox** is a pass. A non-empty Outbox
means Mail queued it and could not send: that is an account problem, not a script problem.

✅ **This worked on the Mac it was built on**: launchd ran the job, reached Mail and sent
the email, with nothing on stderr. So it is not a certainty that it fails — but it is still
the step most likely to, and it fails quietly. macOS ties the Mail
permission to the process that asked for it, and launchd is not the process that was
approved in step 3. If `/tmp/followups.err` says "not authorized", the fix is to run it as
a double-clickable file instead, so the permission lands on the right process:

```bash
cp ~/followup-agent/run.sh ~/followup-agent/followups.command && chmod +x ~/followup-agent/followups.command
```

Double-click it once, approve the dialog, then load the plist again.

## 8. Day to day

Flag a sent email **red** to chase now, **orange** to chase in a few days. That is the
whole of the work. At 8am you get one email with the subject lines, red first. Anything
grey means parked. The flag you set is
what you see: age never moves an email into another group, it only suggests re-flagging an
old one grey.

To see it without waiting for 8am, or to tell it something, ask Claude Code:

- "what do I need to follow up on"
- "I sent the one about the tooling quote"
- "remind me about the shelf services one in three days"

It writes what you tell it to `~/followup-agent/memory.md`, which you can open and read.

---

## What leaves this Mac

Nothing. There is no API call and no login anywhere in this folder — the 8am email is sent
by Apple Mail itself, to you.

What the scripts read from Mail is five fields per flagged message: the date you sent it,
the flag colour, the first recipient, the subject, and whether that person has written to
you since. Checking replies reads the sender field of incoming mail and counts it — no
subject, no date, nothing else. To confirm there is no body read anywhere:

```bash
cd ~/followup-agent && grep -n "content of" *.applescript *.sh *.py ; echo "exit $? (1 means nothing found)"
```

⚠️ **One honest caveat, worth saying to whoever approves this.** These scripts do not read
message bodies, and step 6's rules stop this agent doing so. But Claude Code is a
general-purpose tool with shell access, so on any Mac where it is installed, a body is
reachable in one line of AppleScript by anyone who asks it directly. The right claim is
"here are the five fields these scripts read, and here are the rules that stop this agent
doing anything else" — not "it cannot read your email."
