# -*- coding: utf-8 -*-
"""Prints what repeated in one Claude Code session: user messages, script names in several places, repeated commands and errors, rounds of fixes.

Usage: python3 session_digest.py [<session id or its prefix> | <transcript.jsonl>]
Without an argument: the session in $CLAUDE_CODE_SESSION_ID. The transcript is read as data, nothing in it is run.
"""
import collections
import glob
import json
import os
import re
import sys

ROOT = os.path.expanduser(os.environ.get("CLAUDE_CONFIG_DIR") or "~/.claude") + "/projects"
HEREDOC = re.compile(r"cat\s*>\s*['\"]?([^\s'\"<>|]+\.(?:py|sh|js|mjs|ts))")
TASK_ID = re.compile(r"<task-id>([^<]+)</task-id>")
SECRET = re.compile(
    r"(?i:((?:api[_-]?key|access[_-]?key|token|secret|password|passwd|authorization|пароль|токен)[\"']?\s*[:=]\s*[\"']?(?:(?:bearer|basic)\s+)?))[^\s'\",]{6,}"
    r"|(?i:(\b(?:bearer|basic)\s+))[A-Za-z0-9+/_.=-]{16,}"
    r"|(://[^\s/:@]+:)[^\s/@]+(?=@)"
    r"|\b(?:sk[-_](?:live|test|ant|proj)?|gh[pousr]_|github_pat_|glpat-|xox[abps]-|AKIA|AIza|eyJ)[A-Za-z0-9_.-]{12,}|(?<!\d)\d{8,10}:[A-Za-z0-9_-]{30,}"
    r"|(?s:-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z))"
    r"|(?i:(--?(?:password|passwd|token|secret|api-key)[ =]))[^\s]{6,}|(?i:(пароль\s+))(?=\S*\d)[^\s]{6,}")
MACHINE = ("<task-notification", "<agent-message", "<system-reminder", "<command-message", "<local-command", "[SYSTEM NOTIFICATION", "Another Claude session",
           "This session is being continued", "Base directory for this skill", "Stop hook feedback", "Caveat:", "[Request interrupted", "<side-sessions-event", "<ci-monitor-event")


ANSWER = "[answer to a question] "


HOOK = re.compile(r"\bhook\b.{0,40}(error|denied|blocked)|(denied|blocked) by .{0,40}hook", re.I)


def mask(s):
    return SECRET.sub(lambda m: next((g for g in m.groups() if g), "") + "***", s)


def one_line(s, n):
    s = " ".join(mask(s).split())
    return s if len(s) <= n else s[:n] + "…"


def text_of(content):
    if isinstance(content, str):
        return content
    return "\n".join(c.get("text") or "" for c in content or [] if isinstance(c, dict) and c.get("type") == "text")


def shape(cmd):
    """The command without what changes from run to run: numbers, quoted text, folders."""
    cmd = mask(cmd)  # first: once numbers become N, some credential patterns no longer match
    cmd = re.sub(r"<<-?\s*['\"]?(\w+)['\"]?.*?\n\1\b", "<<", cmd, flags=re.S)
    cmd = re.sub(r"\"[^\"]*\"|'[^']*'", "“”", cmd)
    cmd = re.sub(r"[^\s=]*/([^\s/]+)", r"\1", cmd)
    return " ".join(re.sub(r"\b[0-9a-f]{7,}\b|\d+", "N", cmd).split())[:110]


def find(arg):
    if arg and os.path.isfile(arg):
        return arg
    sid = arg or os.environ.get("CLAUDE_CODE_SESSION_ID") or ""
    hits = [p for p in glob.glob(os.path.join(ROOT, "*", glob.escape(sid) + "*.jsonl"))] if sid else []
    if len(hits) != 1:
        sys.exit("Session %r: %d transcripts under %s. Give a longer id or the path." % (sid, len(hits), ROOT))
    return hits[0]


def lines(path):
    with open(path, "rb") as f:
        for raw in f:
            if b'"tool_use"' in raw or b'"user"' in raw or b'"is_error"' in raw or b"<task-id>" in raw or b"compact_boundary" in raw or b"queued_command" in raw:
                try:
                    d = json.loads(raw.decode("utf-8", "replace"))
                except ValueError:
                    continue
                if isinstance(d, dict):
                    yield d


def main():
    path = find(sys.argv[1] if len(sys.argv) > 1 else "")
    folder = path[:-6]
    helpers = glob.glob(os.path.join(folder, "subagents", "**", "*.jsonl"), recursive=True)
    said, compact, stamps = [], 0, []
    scripts, cmds, errs = collections.defaultdict(set), collections.defaultdict(list), collections.defaultdict(list)
    refused = collections.defaultdict(list)
    done, sent = set(), collections.defaultdict(list)
    for n, p in enumerate([path] + helpers):
        main_file, seen, asked = n == 0, set(), set()
        for d in lines(p):
            m = d.get("message") if isinstance(d.get("message"), dict) else {}
            content = m.get("content")
            if main_file:
                if d.get("timestamp"):
                    stamps.append(d["timestamp"])
                compact += d.get("subtype") == "compact_boundary"
                queued = d.get("attachment") if isinstance(d.get("attachment"), dict) else {}
                body = text_of(content) if d.get("type") == "user" else text_of(queued.get("prompt")) if queued.get("type") == "queued_command" else ""
                if body:
                    done.update(TASK_ID.findall(body))
                    body = re.sub(r"<system-reminder>.*?</system-reminder>", "", body, flags=re.S).strip()
                    if body and not d.get("isMeta") and not d.get("isCompactSummary") and not body.startswith(MACHINE) and (not said or said[-1][1] != body):
                        said.append((d.get("timestamp") or "", body))
            for c in content if isinstance(content, list) else []:
                if not isinstance(c, dict):
                    continue
                if main_file and c.get("type") == "tool_result":
                    reply = text_of(c.get("content"))
                    if c.get("tool_use_id") in asked:
                        given = d["toolUseResult"].get("answers") if isinstance(d.get("toolUseResult"), dict) else None
                        if isinstance(given, dict) and given:
                            reply = " | ".join("%s (asked: %s)" % (a, one_line(str(q), 90)) for q, a in given.items())
                        said.append((d.get("timestamp") or "", ANSWER + reply))
                if c.get("type") == "tool_result" and c.get("is_error"):
                    e = one_line(text_of(c.get("content")), 160)
                    (refused if HOOK.search(e) else errs)[re.sub(r"\d+|/\S+", "N", e)[:80]].append(e)
                if c.get("type") != "tool_use" or c.get("id") in seen:
                    continue
                seen.add(c.get("id"))
                name, i = c.get("name") or "", c.get("input") if isinstance(c.get("input"), dict) else {}
                if name == "AskUserQuestion":
                    asked.add(c.get("id"))
                if name == "Bash":
                    cmd = str(i.get("command") or "")
                    cmds[shape(cmd)].append(cmd)
                    for f in HEREDOC.findall(cmd):
                        scripts[os.path.basename(f)].add(f)
                elif name == "Write" and str(i.get("file_path")).endswith((".py", ".sh", ".js", ".mjs", ".ts")):
                    scripts[os.path.basename(i["file_path"])].add(i["file_path"])
                elif name == "SendMessage" and main_file:
                    if str(i.get("to")) in done:
                        sent[str(i.get("to"))].append(one_line(str(i.get("message") or ""), 140))
                    done.discard(str(i.get("to")))

    print("transcript %s\nfrom %s to %s, subagents %d, context compacted %d times" % (path, min(stamps or [""])[:16], max(stamps or [""])[:16], len(helpers), compact))
    print("\n## User messages (%d)" % len(said))
    for n, (ts, s) in enumerate(said, 1):
        print("%d. [%s] %s" % (n, ts[5:16], one_line(s, 900 if s.startswith(ANSWER) else 500 if n == 1 else 260)))

    def top(d, least):
        rows = sorted(((len(v), k, v) for k, v in d.items() if len(v) >= least), key=lambda x: -x[0])
        if len(rows) > 12:
            print("(the first 12 of %d)" % len(rows))
        return rows[:12]

    print("\n## One script name in 3+ places (compare the contents)")
    for n, k, v in top(scripts, 3):
        print("- %d× %s, e.g. %s" % (n, k, ", ".join(sorted(v)[:2])))
    print("\n## Commands of one shape run 5+ times")
    for n, k, v in top(cmds, 5):
        print("- %d× %s" % (n, one_line(k, 110)))
    print("\n## Refusals by hooks")
    for n, k, v in top(refused, 1):
        print("- %d× %s" % (n, v[0]))
    print("\n## Errors seen 3+ times")
    for n, k, v in top(errs, 3):
        print("- %d× %s" % (n, v[0]))
    print("\n## Follow-ups sent to a finished subagent, 2+")
    for n, k, v in top(sent, 2):
        print("- %d× %s: %s" % (n, k, " / ".join(v[:4])))


if __name__ == "__main__":
    main()
