#!/usr/bin/env python3
"""Turn the flagged-mail scan into today's follow-up list.

Reads the TSV from scan-flagged.applescript on stdin. Collapses threads, applies
memory.md, then checks for replies on only what is left, and groups by flag colour.

Reply detection costs a full inbox scan per address, so it runs last, on the few
threads that survive triage, and its answers are cached in replies-cache.tsv.

Nothing here ever sees a message body. The input does not contain one, and the reply
check returns one yes or no per address and nothing else.

Usage:
    osascript scan-flagged.applescript | ./followups.py            # plain text
    osascript scan-flagged.applescript | ./followups.py --tsv      # machine readable
    osascript scan-flagged.applescript | ./followups.py --regrade   # also list what
                                                                    # should turn grey
"""
import os
import re
import subprocess
import sys
from datetime import date, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
MEMORY = os.path.join(HERE, "memory.md")
CACHE = os.path.join(HERE, "replies-cache.tsv")
CHECK_REPLIES = os.path.join(HERE, "check-replies.applescript")

GREY_AFTER_DAYS = 30

# Apple Mail's flag indices, in the order the flag menu shows them.
# VERIFY ON THE TARGET MAC: flag one email in each colour and read the indices back.
RED, ORANGE, YELLOW, GREEN, BLUE, PURPLE, GREY = range(7)

# Which bucket each flag index lands in. Anything unmapped is treated as red,
# so a stray colour is over-reported rather than silently dropped.
BUCKET = {
    RED: "RED",
    ORANGE: "ORANGE",
    GREY: "GREY",
}
ORDER = ["RED", "ORANGE", "GREY"]
# Most important first. The marker is the flag colour he set in Mail, so the email and
# the mailbox read the same way.
HEADINGS = {
    "RED": "\U0001F534 CHASE NOW",
    "ORANGE": "\U0001F7E0 CHASE SOON",
    "GREY": "\u26AA PARKED",
}


def subject_line(today=None):
    """The subject of the morning email. Carries the date so a week of them is readable."""
    return f"Follow ups - {(today or date.today()):%-d %B}"


def thread_key(addr, subject):
    """Identify a conversation by who it went to and the subject without Re:/Fwd:.

    Used for both thread dedupe and matching against memory.md, so the two can
    never disagree about what counts as the same thread.
    """
    subj = subject.strip().lower()
    while True:
        stripped = re.sub(r"^(re|fwd|fw)\s*:\s*", "", subj)
        if stripped == subj:
            break
        subj = stripped
    return (addr.strip().lower(), subj)


def load_memory(path=MEMORY):
    """Parse memory.md into {thread_key: {"status":..., "until": date|None}}.

    Format, two lines per entry:

        - someone@example.com | subject without the Re
          status: sent | on: 2026-12-07

        - someone@example.com | another subject
          status: snoozed | until: 2026-12-10

    Anything it cannot parse is ignored rather than raising, so a hand-edit that
    goes slightly wrong degrades into "no memory for that item" instead of
    breaking the morning email.
    """
    out = {}
    if not os.path.exists(path):
        return out

    pending = None
    with open(path, encoding="utf-8") as fh:
        for raw in fh:
            line = raw.strip()
            if line.startswith("- ") and "|" in line:
                addr, _, subject = line[2:].partition("|")
                pending = thread_key(addr, subject)
                continue
            if pending and line.lower().startswith("status:"):
                status = ""
                until = None
                for field in line.split("|"):
                    name, _, value = field.partition(":")
                    name, value = name.strip().lower(), value.strip()
                    if name == "status":
                        status = value.lower()
                    elif name == "until":
                        try:
                            until = datetime.strptime(value, "%Y-%m-%d").date()
                        except ValueError:
                            until = None
                out[pending] = {"status": status, "until": until}
                pending = None
    return out


def parse_rows(stream):
    rows = []
    for raw in stream:
        parts = raw.rstrip("\n").split("\t")
        if len(parts) < 6:
            continue
        sent, days, idx, addr, name, subject = parts[:6]
        try:
            days, idx = int(days), int(idx)
        except ValueError:
            continue
        rows.append({
            "sent": sent,
            "days": days,
            "idx": idx,
            "addr": addr,
            "name": name,
            "subject": subject.strip(),
        })
    return rows


def collapse_threads(rows):
    """Flagging a thread in Mail flags every message in it. Keep the newest send."""
    newest = {}
    for r in rows:
        k = thread_key(r["addr"], r["subject"])
        if k not in newest or r["days"] < newest[k]["days"]:
            newest[k] = r
    return list(newest.values())


def reply_key(row):
    """Cache and query key: who we wrote to, and when we wrote.

    The date is part of the key because the answer depends on it. "Has Verma written since
    the 1st" and "has Verma written since the 6th" are different questions with different
    answers, and keying on the address alone silently conflates them.
    """
    return f"{row['addr'].strip().lower()}|{row['sent']}"


def load_cache(path=CACHE, today=None):
    """Remembered reply answers: {"address|date": "yes"|"no"}.

    A "yes" is kept for good, because a reply that arrived does not un-arrive. A "no"
    is kept only for the day it was recorded, so a reply that lands this afternoon is
    noticed tomorrow morning.
    """
    today = today or date.today()
    out = {}
    if not os.path.exists(path):
        return out
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            parts = line.rstrip("\n").split("\t")
            if len(parts) != 3:
                continue
            key, verdict, on = parts
            if verdict == "yes" or on == today.isoformat():
                out[key.strip().lower()] = verdict
    return out


def save_cache(cache, path=CACHE, today=None):
    today = today or date.today()
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("# address|sent-on\treplied\tchecked on. "
                 "Delete this file to force a recheck.\n")
        for key, verdict in sorted(cache.items()):
            fh.write(f"{key}\t{verdict}\t{today.isoformat()}\n")


def check_replies(keys, cache):
    """Ask Mail which of these threads have had a reply. Cached answers are reused."""
    unknown = sorted({k for k in keys if k and k not in cache})
    if unknown and os.path.exists(CHECK_REPLIES):
        try:
            res = subprocess.run(["osascript", CHECK_REPLIES] + unknown,
                                 capture_output=True, text=True, timeout=1800)
            for line in res.stdout.splitlines():
                parts = line.split("\t")
                if len(parts) == 2:
                    cache[parts[0].strip().lower()] = parts[1].strip()
        except Exception:
            pass  # Mail unreachable: treat as no reply rather than hiding the item
    return cache


def triage(rows, memory, today=None):
    """Split into what to show and why the rest was skipped."""
    today = today or date.today()
    show, skipped = [], {"replied": 0, "sent": 0, "snoozed": 0}

    # Memory and thread collapse first: both are free, and every item they remove is an
    # inbox scan we do not have to pay for.
    candidates = []
    for r in collapse_threads(rows):
        note = memory.get(thread_key(r["addr"], r["subject"]))
        if note:
            if note["status"] == "sent":
                skipped["sent"] += 1
                continue
            if note["status"] == "snoozed":
                if note["until"] is None or note["until"] > today:
                    skipped["snoozed"] += 1
                    continue
        candidates.append(r)

    # Now the expensive bit, on the short list only.
    cache = check_replies([reply_key(r) for r in candidates], load_cache(today=today))
    save_cache(cache, today=today)

    for r in candidates:
        if cache.get(reply_key(r)) == "yes":
            skipped["replied"] += 1
            continue

        # The flag he set wins. Age does NOT override it.
        #
        # It used to: anything over 30 days was forced into the grey group. The effect was
        # that all nine of his red flags vanished into "over a month old", because the mail
        # you most need to chase is usually the mail that has been waiting longest. A red
        # flag is a statement about importance; age is only a guess at it.
        #
        # Age now only raises a suggestion to re-flag it grey, which --regrade lists and
        # set-flag.sh applies, so the mailbox and the list end up agreeing.
        r["bucket"] = BUCKET.get(r["idx"], "RED")
        r["needs_regrade"] = r["days"] >= GREY_AFTER_DAYS and r["idx"] != GREY

        r["who"] = r["name"] if r["name"] and r["name"] != "missing value" else r["addr"]
        show.append(r)

    show.sort(key=lambda r: (ORDER.index(r["bucket"]), -r["days"]))
    return show, skipped


def skipped_line(skipped):
    bits = []
    if skipped["replied"]:
        bits.append(f"{skipped['replied']} already replied")
    if skipped["sent"]:
        bits.append(f"{skipped['sent']} you said you had chased")
    if skipped["snoozed"]:
        bits.append(f"{skipped['snoozed']} snoozed for later")
    return "Not shown: " + ", ".join(bits) + "." if bits else ""


def render(show, skipped):
    lines = [subject_line(), ""]
    if not show:
        lines.append("Nothing to chase. Everything flagged has had a reply or been dealt with.")
    else:
        n = 0
        for bucket in ORDER:
            items = [r for r in show if r["bucket"] == bucket]
            if not items:
                continue
            lines.append(HEADINGS[bucket])
            lines.append("")
            for r in items:
                n += 1
                ago = "today" if r["days"] == 0 else (
                    "yesterday" if r["days"] == 1 else f"{r['days']} days ago")
                subject = r["subject"]
                if len(subject) > 70:
                    subject = subject[:69].rstrip() + "\u2026"
                # Numbered straight through, not per section, so "number 3" is unambiguous.
                lines.append(f"{n}. Subject line: {subject}")
                lines.append(f"   Sent to {r['who']}, {ago}")
                lines.append("")

    tail = skipped_line(skipped)
    if tail:
        lines.append("--")
        lines.append(tail)
    return "\n".join(lines).rstrip() + "\n"


def main():
    args = set(sys.argv[1:])

    if "--subject" in args:
        print(subject_line())
        return 0

    rows = parse_rows(sys.stdin)
    show, skipped = triage(rows, load_memory())

    if "--regrade" in args:
        # Message ids are not in the scan output, so match on address and subject.
        for r in show:
            if r["needs_regrade"]:
                print(f"{r['addr']}\t{r['subject']}", end="\n")
        return 0

    if "--tsv" in args:
        for r in show:
            print(f"{r['bucket']}\t{r['days']}\t{r['addr']}\t{r['who']}\t{r['subject']}")
        print(f"#skipped\treplied={skipped['replied']}\tsent={skipped['sent']}"
              f"\tsnoozed={skipped['snoozed']}")
        return 0

    sys.stdout.write(render(show, skipped))
    return 0 if show else 1  # 1 means nothing to chase, so the runner can stay quiet


if __name__ == "__main__":
    sys.exit(main())
