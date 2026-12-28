# -*- coding: utf-8 -*-
"""The user's messages from the chat journals of Claude Code and Codex, with keys hidden and private chats left out.

Journals are read as data. Nothing in them is run, nothing leaves this computer.
"""
import glob
import json
import os
import re
import time

import store

PART = 40000      # characters in one part for a reader
MACHINE = ("<task-notification", "<agent-message", "<system-reminder", "<command-", "<local-command", "[SYSTEM NOTIFICATION",
           "Another Claude session", "This session is being continued", "Base directory for this skill", "Stop hook feedback",
           "Caveat:", "[Request interrupted", "<side-sessions-event", "<ci-monitor-event", "<scheduled-task", "<bash-",
           "<project_claude_message", "<environment_context", "<user_instructions", "# AGENTS.md instructions", "<permissions",
           "<turn_aborted", "<skill>", "<subagent_notification", "<collaboration_mode", "<INSTRUCTIONS",
           "<relay ", "<wake ", "<cross-session", "<artifact-view")
# whole keys, known by their own shape. The Russian words are here because people name their secrets in their own language
KEY = re.compile(
    r"(?s:-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z))"
    r"|(?<!\S)((?:-[A-Za-z]*[uU]\s*|--(?:proxy-)?user(?:\s+|=))['\"]?)(?=[^\s:'\"]+:)[^\s'\"]+"
    r"|(?i:(\bкод(?:[ \t]+из[ \t]+\w+)?[ \t]*[:—–-]?[ \t]*))\d{4,8}\b"
    r"|(?<!\S)([^\s@/|]+@[^\s@/|]+\.[a-zа-я]{2,}[ \t]*[/|:][ \t]*)[^\s/|]+"
    r"|\b(?=[A-Za-z_]*\d)(?=\d*[A-Za-z_])\w{32,}"
    r"|(?i:(\b(?:bearer|basic)\s+))(?=\S*\d)[^\s'\",]{6,}"
    r"|\b(?:sk[-_]|gh[pousr]_|github_pat_|glpat-|xox[abps]-|AKIA|AIza|eyJ)[A-Za-z0-9_.-]{12,}|(?<!\d)\d{8,10}:[A-Za-z0-9_-]{30,}")
# a word that names a secret, also inside a variable name
WORD = re.compile(u"(?i)passw(?:or)?d|(?<![a-z])pass(?=['\"]?\\s*[:=])|cookie|passphrase|pwd|парол|(?<![а-яё])пасс(?:ворд)?(?![а-яё])|кодов\\w+ слов|токен|token|secret|credential|authorization|api[ _-]?key|access[ _-]?key|"
                  u"private[ _-]?key|(?<![а-яё])ключ(?:а|и|ом|у)?(?![а-яё])")
SEPARATOR = u":=\u2014\u2013-"
QUOTES = u"\"'`*_()[]{}<>,"
REACH = 8  # how many words after the name of a secret may hold its value


def named_values(s):
    """Spans of the values after a word that names a secret. A plain walk over the words: hiding too much does no harm here."""
    tokens = [m.span() for m in re.finditer(r"\S+", s)]
    out, n = [], -1
    for w in WORD.finditer(s):
        if n >= 0 and w.end() <= tokens[n][1]:
            continue  # the same token again: its first name has settled it
        while tokens[n][1] < w.end() or n < 0:
            n += 1
        a, b = tokens[n]
        m = re.compile(u"[%s]" % SEPARATOR).search(s, w.end(), b)
        if m and s[m.end():b].strip(QUOTES + SEPARATOR):
            out.append((m.end(), b))  # password=value, password-value
        after = s[a:b].strip(QUOTES)[-1:] in tuple(SEPARATOR)
        spoken = re.match(u"(?i)пар|пасс|код", w.group())  # in Russian text a Latin word after it is likely the value
        # all REACH words are looked at: a word that only resembles the value must not end the search
        for a, b in tokens[n + 1:n + 1 + REACH]:
            core = s[a:b].strip(QUOTES)
            if core.lower() == u"is" or not core.strip(SEPARATOR):
                after = after or bool(core)
                continue
            if after or re.search(u"[:=].|^[%s]" % SEPARATOR, core) or (len(core) >= 6 and re.search(r"\d", core)) \
                    or (spoken and len(core) >= 6 and re.search(r"[A-Za-z]{4}", core)):
                out.append((a, b))
            after = core[-1] in u":="
    return out


# \n, \r or \t written out right before a key hides where the key starts
GLUED = re.compile(r"(\\[nrt])(?=(?i:sk[-_]|gh[pousr]_|github_pat_|glpat-|xox[abps]-|akia|aiza|eyj|pass|bearer|basic|-u))")


# words joined by underscores and an ending: a file name, not a key
FILE = re.compile(r"[a-z]{2,}(?:_(?:[a-z]+|v?\d{1,4})){2,}\.[a-z]{1,4}(?!\w|\S*@)")


def mask(s, named=True):
    """Hide keys known by shape and the values after a word that names a secret, all found on the original text.
    named=False leaves the second kind alone: it would spoil a file name such as token-check.py. A long file name is no key either."""
    s = GLUED.sub(r"\1 ", s)
    spans = [(next((m.end(n) for n in range(1, KEY.groups + 1) if m.group(n)), m.start()), m.end()) for m in KEY.finditer(s)
             if named or not FILE.match(s, m.start())]
    for m in re.finditer(r"\S+", s) if u"://" in s else ():  # scheme://name:password@host, whatever the password holds
        word = m.group()
        end = word.rfind(u"@")
        login = re.search(r"://[^\s/:@]*:", word[:max(end, 0)])
        if login:
            spans.append((m.start() + login.end(), m.start() + end))
    spans = [(a, re.compile(u"[^\\s'\"`,]*").match(s, b).end()) for a, b in spans]  # a key goes to the end of its word
    out, at = [], 0
    for a, b in sorted(spans + (named_values(s) if named else [])):
        if a >= at:
            out.append(s[at:a] + u"***")
        at = max(at, b)
    return u"".join(out) + s[at:]



# ---------- journals ----------

def text_of(content):
    if isinstance(content, str):
        return content
    return "\n".join(c.get("text") or "" for c in content or []
                     if isinstance(c, dict) and c.get("type") in ("text", "input_text", "output_text"))


def short(s, n):
    s = " ".join(mask(s).split())
    return s if len(s) <= n else s[:n] + "…"


def tail(s, n):
    s = " ".join(mask(s).split())
    return s if len(s) <= n else "…" + s[-n:]


def journals():
    """(tool, path, project folder name or None) of every chat journal."""
    for p in sorted(glob.glob(os.path.join(store.claude_dir(), "projects", "*", "*.jsonl"))):
        yield "claude", p, os.path.basename(os.path.dirname(p))
    for p in sorted(glob.glob(os.path.join(store.codex_dir(), "sessions", "**", "*.jsonl"), recursive=True)):
        yield "codex", p, None


def chat_id(path):
    name = os.path.basename(path)[:-6]
    m = re.search(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", name)
    return m.group() if m else name


SKILL_FILE = re.compile(r"([^/\\\s\"']{1,100})[/\\]+SKILL\.md")


def calls(d):
    """(skills, connectors) that one journal line shows at work."""
    skills, servers = set(), set()
    m = d.get("message") if isinstance(d.get("message"), dict) else {}
    p = d.get("payload") if isinstance(d.get("payload"), dict) else {}
    items = m.get("content") if isinstance(m.get("content"), list) else []
    for c in [c for c in items if isinstance(c, dict) and c.get("type") == "tool_use"] + [p]:
        name, given = c.get("name"), c.get("input") or c.get("arguments") or c.get("action")
        if not isinstance(name, str) and not given:
            continue
        if name == "Skill" and isinstance(given, dict):
            skills.update(str(given.get("skill") or given.get("command") or "").lstrip("/").split(":"))
        if str(name).startswith("mcp__"):
            servers.add(name.split("__")[1])
        given = given if isinstance(given, str) else json.dumps(given or "", ensure_ascii=False)
        if "SKILL.md" in given:
            skills.update(m.group(1) for m in SKILL_FILE.finditer(given))
    said = text_of(m.get("content") if m else p.get("content"))
    if (d.get("type") == "user" or p.get("role") == "user") and said:
        for n in re.findall(r"<command-name>/?([^<\s]+)", said) + re.findall(r"<skill>\s*<name>([^<]+)", said):
            skills.update(n.split(":"))
    return skills - {""}, servers


def _helpers(path, private):
    """Did an agent that this chat started reach a private zone? Its answer has come back into the chat."""
    for p in glob.glob(os.path.join(glob.escape(path[:-6]), "subagents", "**", "*.jsonl"), recursive=True):
        with open(p, encoding="utf-8", errors="replace") as f:
            if any(private.line(raw) for raw in f):
                return True
    return False


def read(tool, path, private, since):
    """One journal: {"rows", "title", "folder", "use", "first"}, or None when the chat touches a private zone."""
    rows, before, seen, title, folder, first, opening = [], "", set(), "", "", "", ""
    use = {"skills": {}, "connectors": {}}
    chat = chat_id(path)
    with open(path, encoding="utf-8", errors="replace") as f:
        for raw in f:
            if private.line(raw):
                return None  # nothing of this chat is kept
            if not ('"user"' in raw or '"assistant"' in raw or "queued_command" in raw or '"cwd"' in raw or "itle\"" in raw
                    or "tool_call" in raw or "function_call" in raw):
                continue
            try:
                d = json.loads(raw)
            except ValueError:
                continue
            if not isinstance(d, dict):
                continue
            p = d.get("payload") if isinstance(d.get("payload"), dict) else {}
            m = d.get("message") if isinstance(d.get("message"), dict) else {}
            if d.get("type") == "session_meta" and isinstance(p.get("source"), dict) and "subagent" in p["source"]:
                return {}  # an agent wrote the brief of this chat, not the user
            title = d.get("customTitle") or d.get("aiTitle") or title
            if not folder:
                folder = d.get("cwd") or p.get("cwd") or ""
                if folder and private.path(folder):
                    return None
            ts = str(d.get("timestamp") or "")
            first = first or ts
            for name, found in zip(("skills", "connectors"), calls(d)):
                for x in found:
                    use[name][x] = max(ts[:10], use[name].get(x, ""))
            role = d.get("type") if m else p.get("role") if p.get("type") == "message" else None
            body = text_of(m.get("content") if m else p.get("content"))
            queued = d.get("attachment") if isinstance(d.get("attachment"), dict) else {}
            if queued.get("type") == "queued_command":
                role, body = "user", text_of(queued.get("prompt"))
            body = re.sub(r"<system-reminder>.*?</system-reminder>", "", body, flags=re.S).strip()
            if role in ("user", "assistant") and not d.get("isMeta") and not body.startswith(INSTRUCTIONS) and private.word(body):
                return None  # the talk itself names a private topic
            if d.get("isSidechain") or d.get("isMeta") or d.get("isCompactSummary"):
                continue
            if role == "assistant":
                before = body or before
            if role != "user":
                continue
            if not body or body.startswith(MACHINE):
                continue
            opens, opening = not opening and not before, opening or short(body, 80)
            if ts < since or body in seen:
                continue
            seen.add(body)
            rows.append({"chat": chat, "ts": ts[:16], "before": tail(before, 350), "said": short(body, 900), "opens": opens})
    if rows and _helpers(path, private):  # last, because these journals are many: without rows nothing of the chat is kept
        return None
    return {"rows": rows, "title": mask(title) if title else opening, "folder": folder, "use": use, "first": first[:10]}


INSTRUCTIONS = ("# AGENTS.md instructions", "<user_instructions", "<INSTRUCTIONS", "<environment_context", "<permissions", "<skill>",
                "Base directory for this skill")


def raw_dir(run):
    return os.path.join(run, "raw")


def collect(run, days):
    """Write what the readers need into RUN/raw. Changes nothing outside the run folder."""
    private = store.Private()
    dropped = store.read_json(store.dropped_path(), {})
    clear(run)  # nothing of an earlier collection may outlive a new private zone
    now = time.time()
    since = time.strftime("%Y-%m-%dT%H:%M", time.gmtime(now - days * 86400))
    out = {"checked": 0, "private_not_opened": 0, "private_found_inside": 0, "dropped_before": 0, "unreadable": 0,
           "repeated_openings": 0}
    rows, chats, paths, history = [], [], [], {}
    use = {"skills": {}, "connectors": {}}
    for tool, path, project in journals():
        if project and private.unopened(project):
            out["private_not_opened"] += 1
            continue
        if chat_id(path) in dropped:
            out["dropped_before"] += 1
            continue
        try:
            got = read(tool, path, private, since)
        except OSError:
            out["unreadable"] += 1
            continue
        if got is None:
            out["private_found_inside"] += 1
            continue
        out["checked"] += 1
        if not got:
            continue
        paths.append(path)
        seen = history.setdefault(tool, {"first": "", "chats": 0})
        seen["chats"] += 1
        seen["first"] = min([x for x in (seen["first"], got["first"]) if x] or [""])
        for name in use:
            for k, ts in got["use"][name].items():
                use[name][k] = max(ts, use[name].get(k, ""))
        if got["rows"]:
            rows.extend(got["rows"])
            chats.append({"chat": got["rows"][0]["chat"], "tool": tool, "title": got["title"], "folder": got["folder"],
                          "messages": len(got["rows"])})
    # a scheduled task or an agent brief opens many chats with the same text: it is not the user speaking
    same, kept = {}, []
    for r in rows:
        if r["opens"]:
            same.setdefault(r["said"][:80], set()).add(r["chat"])
    for r in rows:
        if r.pop("opens") and len(r["said"]) >= 80 and len(same[r["said"][:80]]) >= 3:
            out["repeated_openings"] += 1
        else:
            kept.append(r)
    rows = kept
    rows.sort(key=lambda r: (r["ts"], r["chat"]))
    for n, r in enumerate(rows, 1):
        r["id"] = "m%d" % n
    raw = raw_dir(run)
    store.write_text(os.path.join(raw, "messages.jsonl"), "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in rows))
    store.write_json(os.path.join(raw, "chats.json"), chats)
    store.write_json(os.path.join(raw, "journals.json"), paths)
    use.update(history=history, since=since, left_out=out["private_not_opened"] + out["private_found_inside"] + out["dropped_before"])
    store.write_json(os.path.join(raw, "usage.json"), use)
    parts, buf = [], ""
    for r in rows:
        line = "%s [%s %s]\n  agent: %s\n  user: %s\n" % (r["id"], r["ts"], r["chat"][:8], r["before"], r["said"])
        if buf and len(buf) + len(line) > PART:
            parts.append(buf)
            buf = ""
        buf += line
    for n, text in enumerate(parts + ([buf] if buf else []), 1):
        store.write_text(os.path.join(raw, "part-%02d.txt" % n), text)
    out.update(messages=len(rows), chats=len(set(r["chat"] for r in rows)), parts=len(parts) + bool(buf), days=days,
               journals_since=dict((k, v["first"]) for k, v in history.items()))
    return out


def clear(run):
    """Remove what an earlier collect of this run wrote, and what the readers took from it."""
    for d, names in (("raw", ("part-*.txt", "messages.jsonl", "chats.json", "journals.json", "usage.json", "replay.jsonl")),
                     ("model", ("corrections-*.json",))):
        for f in [f for n in names for f in glob.glob(os.path.join(glob.escape(run), d, n))]:
            os.remove(f)


def replay(run):
    """What the agent said and called in the collected chats, with keys hidden: the material to test a check on."""
    private, since = store.Private(), store.read_json(os.path.join(raw_dir(run), "usage.json"))["since"]
    out, chats = [], 0
    for path in store.read_json(os.path.join(raw_dir(run), "journals.json")):
        got = _replay(path, private, since) if os.path.isfile(path) else None
        if got:
            out += got
            chats += 1
    target = os.path.join(raw_dir(run), "replay.jsonl")
    store.write_text(target, "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in out))
    kinds = dict((k, sum(r["kind"] == k for r in out)) for k in ("user", "answer", "call"))
    return dict(kinds, chats=chats, file=target)


BREAK = re.compile(r"(\\\\)|\\[nrt]")  # a line break written as a code hides the start of a key


def _replay(path, private, since):
    rows, chat = [], chat_id(path)
    with open(path, encoding="utf-8", errors="replace") as f:
        for raw in f:
            if private.line(raw):
                return None  # the chat has reached a private zone since it was collected
            try:
                d = json.loads(raw)
            except ValueError:
                continue
            if not isinstance(d, dict) or d.get("isSidechain") or d.get("isMeta") or d.get("isCompactSummary"):
                continue
            ts = str(d.get("timestamp") or "")
            m = d.get("message") if isinstance(d.get("message"), dict) else {}
            p = d.get("payload") if isinstance(d.get("payload"), dict) else {}
            role = d.get("type") if m else p.get("role") if p.get("type") == "message" else None
            content = m.get("content") if m else p.get("content")
            found = []
            if role in ("user", "assistant"):
                body = re.sub(r"<system-reminder>.*?</system-reminder>", "", text_of(content), flags=re.S).strip()
                if body and not body.startswith(MACHINE):
                    if private.word(body):
                        return None
                    found.append(("user" if role == "user" else "answer", "", body))
            for c in [c for c in content if isinstance(c, dict) and c.get("type") == "tool_use"] if isinstance(content, list) else []:
                found.append(("call", c.get("name"), c.get("input")))
            if p.get("type") in store.CALLS:
                found.append(("call", p.get("name") or p["type"], p.get("arguments") or p.get("input") or p.get("action")))
            for kind, name, text in found if ts >= since else ():
                text = text if isinstance(text, str) else json.dumps(text, ensure_ascii=False)
                rows.append({"chat": chat, "ts": ts[:19], "kind": kind, "tool": name or "", "text": mask(BREAK.sub(lambda m: m.group(1) or "\n", text) if kind == "call" else text)[:2000]})
    return None if rows and _helpers(path, private) else rows


def messages(run):
    path = os.path.join(raw_dir(run), "messages.jsonl")
    if not os.path.isfile(path):
        raise store.Stop("this run holds no collected messages: run collect again")
    return [json.loads(x) for x in store.read_text(path).splitlines() if x]


def find(run, pattern):
    rx = re.compile(pattern, re.I)
    hits = [r for r in messages(run) if rx.search(r["said"])]
    return {"messages": len(hits), "chats": len(set(h["chat"] for h in hits)), "hits": hits[:60]}


# ---------- mistakes ----------

def _plain(s):
    return " ".join(s.replace("ё", "е").replace("…", " ").split()).lower().strip(" .")


def _keyless(x):
    """The same data with keys known by their shape hidden in every string."""
    if isinstance(x, dict):
        return dict((k, _keyless(v)) for k, v in x.items())
    return [_keyless(v) for v in x] if isinstance(x, list) else mask(x, named=False) if isinstance(x, str) else x


def ledger():
    return store.read_json(store.ledger_path(), {})


def count(run):
    """Corrections by mistake, by chats. A quote the user never wrote is dropped."""
    msgs, groups, dropped = dict((r["id"], r) for r in messages(run)), {}, []
    known = ledger()
    for p in sorted(glob.glob(os.path.join(glob.escape(run), "model", "corrections-*.json"))):
        for c in store.read_json(p):
            m = msgs.get(c.get("id"))
            if not m or not c.get("quote") or not c.get("mistake") or _plain(c["quote"]) not in _plain(m["said"]):
                dropped.append(c.get("id"))
                continue
            g = groups.setdefault(_keyless(c["mistake"].strip()), {"chats": set(), "items": [], "high": 0})
            g["chats"].add(m["chat"])
            g["high"] += c.get("cost") == "high"
            g["items"].append({"id": m["id"], "ts": m["ts"], "chat": m["chat"][:8], "quote": c["quote"]})
    out = []
    for name, g in groups.items():
        row = {"mistake": name, "times": len(g["items"]), "chats": len(g["chats"]), "high": g["high"], "items": g["items"]}
        old = known.get(name)
        if old:
            row["before"] = dict((k, old.get(k)) for k in ("form", "cure", "why", "tried", "waiting", "refused", "undo"))
            if old.get("cured"):
                row["cured"] = old["cured"]
                row["after_cure"] = sum(1 for i in g["items"] if i["ts"][:10] > old["cured"])
        out.append(row)
    out.sort(key=lambda r: (-r["chats"], -r["times"], r["mistake"]))
    path = os.path.join(run, "model", "corrections-count.json")
    store.write_json(path, out)
    return {"corrections": sum(r["times"] for r in out), "mistakes": len(out), "repeated": sum(r["chats"] > 1 for r in out),
            "waiting": [{"mistake": k, "cure": v.get("cure"), "why": v.get("why")} for k, v in sorted(known.items()) if v.get("waiting")],
            "dropped_false_quotes": dropped, "file": path}


FORMS = ("check", "script", "runbook", "text", "none")


def record(run):
    """Keep the mistakes of this run in the ledger. A cure keeps its first date unless it was changed."""
    known, path = ledger(), os.path.join(run, "model", "mistakes.json")
    found = _keyless(store.read_json(path))
    store.write_json(path, found)
    for m in found:
        old = known.get(str(m.get("mistake") or "").strip())
        if m.get("removed"):
            if not old:
                raise store.Stop("no such mistake in the ledger: %r" % m.get("mistake"))
            old.update(cured=None, cured_run=None, waiting=False, refused=mask(m.get("why") or "the user took the cure back"))
            continue
        if not m.get("mistake") or m.get("form") not in FORMS or not m.get("why"):
            raise store.Stop("a mistake needs \"mistake\", \"form\" (%s) and \"why\": %r" % (", ".join(FORMS), m.get("mistake")))
        if m["form"] == "none" and not m.get("tried") and not m.get("refused"):
            raise store.Stop("the form none needs \"tried\" or \"refused\": %r" % m["mistake"])
        if m.get("installed") and not m.get("undo"):
            raise store.Stop("an installed cure needs \"undo\", how the user takes it back: %r" % m["mistake"])
        name = m["mistake"].strip()
        old = known.get(name, {})
        new = {"form": m["form"], "cure": m.get("cure") or "", "why": mask(m["why"]), "times": m.get("times"), "chats": m.get("chats"),
               "undo": m.get("undo") or old.get("undo"), "tried": sorted(set(old.get("tried") or []) | set(mask(t) for t in m.get("tried") or [])),
               "last_run": os.path.basename(run), "cured": old.get("cured") if m["form"] != "none" else None,
               "cured_run": old.get("cured_run") if m["form"] != "none" else None}
        # built and proven, but nobody has switched it on: count offers it until a yes or a no
        new["waiting"] = m["form"] != "none" and not m.get("installed")
        if m.get("refused") or (m["form"] == "none" and old.get("refused")):
            new["refused"] = mask(m.get("refused") or old["refused"])
        if m.get("installed") and (m.get("repaired") or not old.get("cured") or old.get("cure") != new["cure"]):
            new["cured"], new["cured_run"] = time.strftime("%Y-%m-%d"), os.path.basename(run)
        known[name] = new
    store.write_json(store.ledger_path(), known)
    return {"mistakes": len(known), "ledger": store.ledger_path()}
