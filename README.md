# The follow-up agent

You flag a sent email. Every morning at 8am you get one email listing the subject lines
you still need to chase. That is the whole idea.

**Red** means chase now. **Orange** means chase in a few days. **Grey** means parked. An
item leaves the list when the person replies, when you tell the agent you have chased it,
or when you unflag it.

**The flag you set wins.** Age never moves an email out of the group you put it in — it
only raises a suggestion to re-flag a stale one grey, which you can accept or ignore. Grey
means parked: something you flagged grey yourself.

⚠ This was the other way round at first: anything over thirty days was forced into grey.
It meant all nine red flags on the test mailbox disappeared into "over a month old", because
the mail you most need to chase is usually the mail that has waited longest. Changed
2026-12-07.

It does not write emails and it does not read them. To see the list without waiting for
8am, ask Claude Code: *"what do I need to follow up on?"*

**To install it:** open Claude Code on the Mac and say *"clone
https://github.com/Sidhatescode/followup-agent and follow its SETUP.md"*. Takes about ten
minutes. See [SETUP.md](SETUP.md).

**To update it later:** `cd ~/followup-agent && git pull`. Your `memory.md` is untracked, so
a pull never touches it.

## The files

| File | What it does |
|---|---|
| `scan-flagged.applescript` | Reads flagged messages in Mail's Sent box. Five fields each, no body. |
| `check-replies.applescript` | Takes addresses, says yes or no to "has this person written back". |
| `followups.py` | Collapses threads, applies memory, checks replies, groups by colour. |
| `set-flag.sh` | Changes or clears the flag on one thread. |
| `memory.md` | What you have told the agent. Plain text, yours to read and edit. Created from `memory.example.md`, and not tracked, so an update never clobbers it. |
| `replies-cache.tsv` | Remembered reply answers, so the list is fast. Safe to delete. |
| `run.sh` | The 8am job: scan, triage, email it to you. |
| `com.aiplusfrnds.followups.plist` | Schedules `run.sh` at 8am. |
| `followups-agent.md` | The agent definition, installed to `~/.claude/agents/`. |
| `permissions.json` | The rules that stop the agent doing anything else. **The real lock.** |

## Running it by hand

```bash
cd ~/followup-agent && osascript scan-flagged.applescript | ./followups.py
```

`./run.sh` does the same and prints it. `./run.sh --send` emails it to `$FOLLOWUP_TO`.

`$FOLLOWUP_FROM` picks the account it sends from. Leave it unset and the first **enabled**
account is used. ⚠️ **Do not leave the sender to Mail.** If Mail's default account is
disabled — and a dormant iCloud account at the top of the list is the common case — an
outgoing message with no sender set is parked in the Outbox and never leaves, with no error
anywhere. That cost half an hour to find.

⚠️ **`send` only queues.** Mail flushes the Outbox on its next send/receive cycle, which
may be hours away. `run.sh` calls `check for new mail` straight after sending to force it.

## What it reads, and the proof

Per flagged message: date sent, flag colour, first recipient, subject. Then, for the few
threads that survive triage, whether that person has written to you since — read off the
sender field of incoming mail, counted, nothing else kept.

No message body, anywhere. The property that would return one is `content of`:

```bash
cd ~/followup-agent && grep -n "content of" *.applescript *.sh *.py ; echo "exit $? (1 means nothing found)"
```

⚠️ **What not to claim.** These scripts do not read bodies, and `permissions.json` stops
this agent doing so. But Claude Code has shell access, so on any Mac where it is installed
a body is reachable in one line by anyone who asks it directly. Say "here are the five
fields these scripts read, and here are the rules that stop this agent doing more" — not
"it cannot read your email."

## Speed

Reply detection costs a full inbox scan per address, around 18 seconds on a 64,000-message
mailbox. So it runs last, only on threads that survived triage, and the answers are cached:
a "yes" for good, a "no" until the end of that day. The 8am job pays the cost; asking
during the day is a few seconds.

Delete `replies-cache.tsv` to force a recheck.

## ⚠ Two traps if you edit this

- **Never pass the email body through an environment variable into osascript.**
  `system attribute` mangles non-ASCII: the flag emoji came out as `üü†` in a real email.
  `run.sh` writes the body to a temp file and reads it `as «class utf8»`.
- **The item counter in `run.log` is tied to the `Subject line:` label** that `render()`
  writes. Change the layout and you must change the counter, or the log quietly reads
  "0 to chase" while the email goes out fine.

## Known limits

- **The flag colour numbers are read from Mail and assumed to be red 0, orange 1, grey 6.**
  Verified on one Mac. Step 4 of `SETUP.md` checks it on yours; do not skip it.
- **Threads are identified by recipient plus subject**, with `Re:`/`Fwd:` stripped. Two
  live threads to the same person with the same subject collapse into one. The cost is one
  missed nudge.
- **A reply from a different address is not detected**, so the item keeps appearing. Tell
  the agent you have dealt with it.
- **Replies are matched per address, not per thread.** If someone writes to you about
  anything at all, every thread you have flagged to them counts as answered.
- **The Mac has to be awake** at some point for the 8am job to fire. launchd runs it on
  wake if it was asleep.
- **If an account's outgoing mail is broken, the reminder silently sits in the Outbox.**
  The script cannot tell the difference between sent and queued. Check the Outbox is empty
  the first few mornings.
