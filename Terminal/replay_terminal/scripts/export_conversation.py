"""Copy a conversation (the person's messages and the closing replies) from a Claude Code transcript into a study collection.

    python Terminal/replay_terminal/scripts/export_conversation.py TRANSCRIPT.jsonl Terminal/replay_terminal/studies/squeeze/conversation.json

Kept, word for word: what the person typed or clicked, and the last text of each finished turn. Left out: tool calls and their output, system text, automatic notes, summaries made when the conversation was
compacted, and the short progress lines written while working. Private details are replaced by a [marker] and counted by kind. A gap is listed as a gap, nothing is filled in."""
import json
import re
import sys
from collections import Counter

REDACT = [("email address", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")),
          ("home folder", re.compile(r"(?i)(?:[a-z]:)?[\\/]+(?:users|home)[\\/]+(?:[^\\/\s\"'`<>|]+(?: [^\\/\s\"'`<>|]+)?)(?=[\\/])")),
          ("token", re.compile(r"\b(?:sk-[\w-]{16,}|gh[pousr]_\w{20,}|github_pat_\w{20,}|AKIA[A-Z0-9]{16}|xox[abpr]-[\w-]{10,}|eyJ[\w-]{20,}\.[\w-]+\.[\w-]+)\b|(?i:bearer)\s+[\w.-]{16,}")),
          ("phone number", re.compile(r"(?<![\d.,])\+?1?[ .-]?\(?\d{3}\)?[ .-]\d{3}[ .-]\d{4}(?!\d)"))]


def redact(t: str, seen: Counter) -> str:
    for kind, rx in REDACT:
        t, k = rx.subn(f"[{kind} removed]", t)
        seen[kind] += k
    return t


def convert(lines) -> dict:
    seen, msgs, gaps, waiting = Counter(), [], [], None
    skipped = Counter()

    def add(who, t, text, **kw):
        msgs.append({"n": len(msgs) + 1, "who": who, "time": t, "text": redact(text.strip(), seen), **kw})
        return msgs[-1]["n"]

    def person(t, text):
        nonlocal waiting
        text = re.sub(r"<system-reminder>.*?</system-reminder>", "", text, flags=re.S)       # a note the app added to the message, not the person's words
        if not text.strip():
            skipped["automatic messages"] += 1
            return
        if waiting:
            gaps.append(f"Message {waiting} has no closing reply of its own in the transcript: the next message arrived while it was being worked on.")
        if text.lstrip().startswith("<create-pr-command>"):
            waiting = add("Cooper", t, "[Pressed the app's \"Create PR\" button. The button's own standard instructions are not repeated here.]", note=True)
            return
        text = re.sub(r"</?pasted_content[^>]*>", "", text)
        pasted = bool(re.search(r"^PS [A-Z]:\\", text.strip()))
        waiting = add("Cooper", t, ("```\n" + text.strip() + "\n```") if pasted else text, **({"pasted": True} if pasted else {}))

    for line in lines:
        o = json.loads(line)
        if o.get("isSidechain") or o.get("isMeta"):
            continue
        typ = o.get("type")
        if typ == "user":
            c = o["message"]["content"]
            text = c if isinstance(c, str) else "\n".join(x["text"] for x in c if x.get("type") == "text")
            if o.get("isCompactSummary"):
                skipped["automatic summaries"] += 1
            elif text.strip() and (o.get("origin") or {}).get("kind") == "human":
                person(o["timestamp"], text)
            elif text.strip():
                skipped["automatic messages"] += 1
        elif typ == "attachment" and o["attachment"].get("type") == "queued_command":
            a = o["attachment"]
            if (a.get("origin") or {}).get("kind") == "human":
                person(o["timestamp"], a["prompt"] if isinstance(a["prompt"], str) else "\n".join(x.get("text", "") for x in a["prompt"]))
            else:
                skipped["automatic messages"] += 1
        elif typ == "assistant":
            text = "\n\n".join(x["text"] for x in o["message"]["content"] if x.get("type") == "text" and x["text"].strip())
            if text and o["message"].get("stop_reason") == "end_turn":
                add("Claude", o["timestamp"], text)
                waiting = None
            elif text:
                skipped["progress lines written while working"] += 1
    if waiting:
        gaps.append(f"Message {waiting} was still being worked on when this copy was made.")
    return {"messages": msgs, "gaps": gaps, "left_out": dict(skipped), "removed": {k: v for k, v in seen.items() if v}}


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as f:
        d = convert(f)
    with open(sys.argv[2], "w", encoding="utf-8", newline="\n") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
        f.write("\n")
    print({k: v for k, v in d.items() if k != "messages"}, "messages:", len(d["messages"]))
