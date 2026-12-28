# -*- coding: utf-8 -*-
"""Rows about order: one object, one row, one action, and how to undo it. Building the rows changes nothing."""
import datetime
import glob
import json
import os
import re
import time

import chats
import store

# what may be done without asking once the user has allowed it. Archiving a chat is not here: the app can remove its worktree
UNDOABLE = ("index_drop", "note_move")
UNDO = {
    "index_drop": "rollback", "note_move": "rollback", "skill_move": "rollback", "skill_manual": "rollback",
    "task_move": "rollback", "edit": "rollback",
    "app_chat_archive": "in the app: restore the chat from the archive. Files git ignores in its worktree may be gone", "app_connector_off": "in the app: switch the connector on",
    "app_task_pause": "in the app: switch the task on",
}
WHAT = {
    "index_drop": "remove the dead lines from the index", "note_move": "move the note to the reserve",
    "skill_move": "move the skill to the reserve", "skill_manual": "keep the skill, only the user can call it",
    "task_move": "move the task folder to the reserve", "edit": "edit the file as described",
    "app_chat_archive": "archive in the app", "app_connector_off": "switch the connector off", "app_task_pause": "pause the task",
}
DONE = ("done", "for the agent")
MODEL_KINDS = ("skill_move", "skill_manual", "note_move", "edit")
TOOLS = {"claude": "Claude Code", "codex": "Codex"}
COMPANIONS = ("agent-hygiene", "session-to-runbook")


def frontmatter(text):
    m = re.match(r"---\s*\n(.*?)\n---", text, re.S)
    return m.group(1) if m else ""


def _days_since(day):
    try:
        return (datetime.date.today() - datetime.date.fromisoformat(str(day)[:10])).days
    except ValueError:
        return None


def _app(run, name):
    """A saved answer of an app tool, or None when it was not collected."""
    p = os.path.join(run, "raw", "app-%s.json" % name)
    if not os.path.isfile(p):
        return None
    text = store.read_text(p)
    at = re.search(r"(?m)^\s*[\[{]", text)
    try:
        data = json.JSONDecoder().raw_decode(text[at.start():].lstrip())[0] if at else None
    except ValueError:
        data = None
    if isinstance(data, list) and data and all(isinstance(x, dict) and x.get("type") == "text" for x in data):
        data = json.loads("".join(x["text"] for x in data))
    if isinstance(data, dict):
        data = data.get("servers") if name == "connectors" else data.get(name)
    if not isinstance(data, list) or not all(isinstance(x, dict) for x in data):
        raise store.Stop("raw/app-%s.json is not the list the app returns: save the answer as it came" % name)
    return data


def _need(item, fields, name):
    lost = [f for f in fields if f not in item]
    if lost:
        raise store.Stop("raw/app-%s.json: an item has no %s. The app's answer has changed: leave this part out" % (name, ", ".join(lost)))


# ---------- what lies on the disk ----------

def skills(private):
    """{name: [folder, ...]} of the skills in the user's own folders."""
    out = {}
    for root in (os.path.join(store.claude_dir(), "skills"), os.path.expanduser("~/.agents/skills"), os.path.join(store.codex_dir(), "skills")):
        for f in sorted(glob.glob(os.path.join(glob.escape(root), "*", "SKILL.md"))):
            folder = os.path.dirname(f)
            if private.path(folder) or private.path(f):
                continue
            m = re.search(r"(?m)^name:\s*[\"']?([^\"'\n]+?)[\"']?\s*$", frontmatter(store.read_text(f)))
            out.setdefault(m.group(1) if m else os.path.basename(folder), []).append(folder)
    return out


def memories(private):
    """Memory folders of the Claude Code projects outside the private zones."""
    return [d for d in sorted(glob.glob(os.path.join(glob.escape(store.claude_dir()), "projects", "*", "memory")))
            if not private.unopened(os.path.basename(os.path.dirname(d))) and not private.path(d) and not _ambiguous(d, private)]


def _ambiguous(memory, private):
    """A folder name with letters outside ASCII can belong to a private project: then the notes stay unread."""
    project = os.path.basename(os.path.dirname(memory))
    return any(not plain and (project == s or project.startswith(s + "-")) for s, plain in private.slugs)


def notes(memory, private):
    return [os.path.join(memory, n) for n in sorted(os.listdir(memory))
            if n.endswith(".md") and n != "MEMORY.md" and os.path.isfile(os.path.join(memory, n))
            and not os.path.islink(os.path.join(memory, n)) and not private.path(os.path.join(memory, n))]


def tasks(private):
    return [os.path.dirname(f) for f in sorted(glob.glob(os.path.join(glob.escape(store.claude_dir()), "scheduled-tasks", "*", "SKILL.md")))
            if not private.path(os.path.dirname(f))]


# ---------- rows from code ----------

def skill_rows(run, private, notes_out):
    use = store.read_json(os.path.join(run, "raw", "usage.json"))
    limit, short, home = store.config()["unused_days"], {}, os.path.join(store.claude_dir(), "skills")
    history = use["history"]
    span = dict((t, (_days_since(history[t]["first"]) or 0) if t in history else 0) for t in ("claude", "codex"))
    named = " ".join(store.read_text(f) for f in [os.path.join(d, "SKILL.md") for d in tasks(private)]
                     + [os.path.join(store.claude_dir(), "CLAUDE.md"), os.path.join(store.codex_dir(), "AGENTS.md")] if os.path.isfile(f))
    out = []
    for name, folders in skills(private).items():
        if name in COMPANIONS or re.search(r"(?<![\w-])%s(?![\w-])" % re.escape(name), named):
            continue
        last = max([use["skills"].get(n, "") for n in [name] + [os.path.basename(f) for f in folders]])
        idle = _days_since(last) if last else None
        if last and (idle is None or idle <= limit):
            continue
        for folder in folders:
            tool = "claude" if os.path.dirname(folder) == home else "codex"
            if span[tool] < limit:
                short[tool] = "Idle skills were not judged for %s: its chats cover %d days, %d are needed" % (TOOLS[tool], span[tool], limit)
                continue
            text = ("last used %d days ago" % idle if last else "no use found") + " in %d %s chats over %d days" % (
                history[tool]["chats"], TOOLS[tool], span[tool])
            if use["left_out"]:
                text += ". %d private chats were not looked at" % use["left_out"]
            young = max(os.path.getmtime(folder), os.path.getmtime(os.path.join(folder, "SKILL.md")))
            if os.path.islink(folder) or (time.time() - young) / 86400 <= limit:
                continue  # a link belongs to another place, a new skill had no time to be used
            out.append({"key": "skill:" + folder, "title": name, "text": text, "fp": "unused", "action": {"kind": "skill_move", "path": folder}})
    notes_out += [short[t] for t in sorted(short)]
    return out


def links(line):
    """The notes an index line points to, with %20 and the like read as the letters they stand for."""
    return [re.sub(r"(?:%[0-9A-Fa-f]{2})+", lambda m: bytes.fromhex(m.group().replace("%", "")).decode("utf-8", "replace"), x)
            for x in LINK.findall(line)]


LINK = re.compile(r"\]\(([^)#:]+\.md)\)")


def memory_rows(run, private, notes_out):
    out = []
    for memory in memories(private):
        index = os.path.join(memory, "MEMORY.md")
        text = store.read_text(index) if os.path.isfile(index) and not os.path.islink(index) else ""
        dead = []
        for l in text.splitlines():
            to = [os.path.join(memory, os.path.expanduser(x)) for x in links(l)]
            if re.match(r"\s*[-*] ", l) and len(to) == 1 and not os.path.lexists(to[0]) and not private.word(l) and not private.path(to[0]):
                dead.append(l)
        listed = text + "\n" + "\n".join(x for l in text.splitlines() for x in links(l))
        if dead:
            out.append({"key": "index:" + index, "title": index, "text": "%d lines point to notes that do not exist" % len(dead),
                        "fp": store.sha("\n".join(dead))[:12], "details": dead, "action": {"kind": "index_drop", "path": index, "lines": [store.sha(l) for l in dead]}})
        same, lost = {}, []
        for p in notes(memory, private):
            body = store.read_text(p)
            body = " ".join(body[len(frontmatter(body)) + 8:].split() if frontmatter(body) else body.split())
            if body:
                same.setdefault(body, []).append(p)
            if text and os.path.basename(p) not in listed:
                lost.append(os.path.basename(p))
        for group in same.values():
            group.sort(key=lambda p: (os.path.basename(p) not in listed, os.path.getmtime(p), p))
            for p in group[1:]:
                out.append({"key": "note:" + p, "title": os.path.basename(p), "text": "the same text as " + os.path.basename(group[0]),
                            "fp": "copy", "action": {"kind": "note_move", "path": p}})
        if lost:
            out.append({"key": "unlisted:" + memory, "title": memory, "text": "%d notes are missing from the index, so the agent may never open them" % len(lost),
                        "fp": store.sha(",".join(lost))[:12], "details": lost, "action": None})
        if len(text.splitlines()) > 200 or len(text.encode("utf-8")) > 25000:
            out.append({"key": "long:" + index, "title": index, "text": "the index is over 200 lines or 25 KB: Claude Code loads only its beginning",
                        "fp": "long", "action": None})
    return out


def app_rows(run, private, notes_out):
    limit, out = store.config()["unused_days"], []
    sessions = _app(run, "sessions")
    if sessions is None:
        notes_out.append("Idle chats were not checked: no list from the app")
    else:
        idle, dropped = [], set(store.read_json(store.dropped_path(), {}).values())
        for s in sessions:
            _need(s, ("sessionId", "title", "lastActivityAt", "isArchived"), "sessions")
            busy = s["isArchived"] or s.get("pinned") or s.get("group") or s.get("isRunning") or s.get("state") in ("working", "needs_input", "unread")
            hidden = private.word(str(s["title"])) or store.sha(chats.mask(str(s["title"]))) in dropped or (s.get("cwd") and private.path(s["cwd"]))
            if not busy and not hidden and (_days_since(s["lastActivityAt"]) or 0) > limit:
                idle.append(s)
        if idle:
            ids = sorted(s["sessionId"] for s in idle)
            out.append({"key": "chats:idle", "title": "Idle chats", "text": "%d chats without activity for over %d days" % (len(ids), limit),
                        "fp": store.sha(",".join(ids))[:12], "details": sorted(str(s["title"]) for s in idle),
                        "action": {"kind": "app_chat_archive", "ids": ids}})
    listed = _app(run, "scheduled")
    if listed is None:
        notes_out.append("Scheduled tasks were not checked: no list from the app")
    else:
        for t in listed:
            _need(t, ("taskId", "enabled"), "scheduled")
            passed = _days_since(t["fireAt"]) if t.get("fireAt") else None
            if t["enabled"] and passed and passed > 0 and not private.word(t["taskId"]):
                out.append({"key": "task:" + t["taskId"], "title": t["taskId"], "text": "a one-time task whose date has passed", "fp": "passed",
                            "action": {"kind": "app_task_pause", "id": t["taskId"]}})
        known, folders = set(t["taskId"] for t in listed), tasks(private)
        orphans = [d for d in folders if os.path.basename(d) not in known]
        if len(orphans) == len(folders) and folders:
            notes_out.append("Task folders were not judged: the app's list names none of them")
        else:
            out += [{"key": "task:" + os.path.basename(d), "title": os.path.basename(d), "text": "a task folder the app does not list", "fp": "orphan",
                     "action": {"kind": "task_move", "path": d}} for d in orphans if not os.path.islink(d)]
    servers = _app(run, "connectors")
    if servers is None:
        notes_out.append("Connectors were not checked: no list from the app")
    else:
        use = store.read_json(os.path.join(run, "raw", "usage.json"))
        span = _days_since(use["history"].get("claude", {}).get("first") or datetime.date.today()) or 0
        norm = lambda n: re.sub(r"[^a-z0-9]+", "-", str(n).lower()).strip("-")  # noqa: E731
        seen = dict((norm(k), v) for k, v in use["connectors"].items())
        for c in servers:
            _need(c, ("name", "kind", "status"), "connectors")
            if c["kind"] != "connector" or c["status"] == "disabled" or private.word(str(c["name"])):
                continue
            last = max(seen.get(norm(c["name"]), ""), seen.get(norm(c.get("id") or c["name"]), ""))
            idle = _days_since(last) if last else span
            why = []
            if c["status"] in ("failed", "needs_auth"):
                why.append("does not work: " + ("needs a sign-in" if c["status"] == "needs_auth" else "failed"))
            if span >= limit and idle is not None and idle > limit:
                why.append("no calls in the last %d days" % idle)
            if why:
                out.append({"key": "connector:" + str(c.get("id") or c["name"]), "title": c["name"], "text": ", ".join(why), "fp": ",".join(w.split(":")[0][:8] for w in why),
                            "action": {"kind": "app_connector_off", "id": c.get("id"), "name": c["name"]}})
    return out


def reserve_rows(run, private, notes_out):
    base, out = os.path.join(store.state_dir(), "reserve"), []
    for n in sorted(os.listdir(base)) if os.path.isdir(base) else []:
        d = os.path.join(base, n)
        if (_days_since(n) or 0) > store.config()["unused_days"]:
            out.append({"key": "reserve:" + n, "title": d, "text": "a reserve over %d days old. Delete it by hand if nothing in it is needed: rollback of that run stops working"
                        % store.config()["unused_days"], "fp": "old", "action": None})
    return out


# ---------- rows from judgement ----------

def model_rows(run, private):
    """Findings of the agent or of an add-on. They name an object, code decides which paths it may touch."""
    out = []
    own = dict((f, n) for n, fs in skills(private).items() for f in fs if not os.path.islink(f))
    allowed_notes = set(p for m in memories(private) for p in notes(m, private))
    for f in store.read_json(os.path.join(run, "model", "findings.json"), []):
        if not f.get("path") or not f.get("text"):
            raise store.Stop("a finding needs \"path\" and \"text\": %r" % (f,))
        path, kind = os.path.abspath(os.path.expanduser(f["path"])), f.get("do")
        if private.path(path):
            continue
        action = None
        if kind:
            if kind not in MODEL_KINDS:
                raise store.Stop("unknown \"do\" %r: use one of %s" % (kind, ", ".join(MODEL_KINDS)))
            if kind.startswith("skill_") and path not in own:
                raise store.Stop("not a skill folder this skill may touch: " + path)
            if kind == "note_move" and path not in allowed_notes:
                raise store.Stop("not a memory note this skill may touch: " + path)
            if kind == "edit" and (not os.path.isfile(path) or not f.get("change")):
                raise store.Stop("an edit needs an existing file and \"change\", what will be different: " + path)
            action = {"kind": kind, "path": path}
            if kind == "edit":
                action["change"] = chats.mask(f["change"])
        what = "skill" if path in own else "note" if path in allowed_notes else "file"
        out.append({"key": "%s:%s" % (what, path), "title": f.get("title") or own.get(path) or os.path.basename(path), "text": f["text"],
                    "fp": store.sha(f["text"])[:12], "action": action, "judged": True})
    return out


def current(action):
    """The state of what the action would touch."""
    if not action or not action.get("path"):
        return ""
    path = action["path"]
    return store.fingerprint(os.path.realpath(path) if os.path.isfile(path) else path)


def decided(run):
    out = {}
    if os.path.isfile(store.decisions_path()):
        for line in store.read_text(store.decisions_path()).splitlines():
            if line.strip():
                d = json.loads(line)
                out[d["key"]] = {} if d["decision"] == "undone" and d["run"] == os.path.basename(run) else d  # a new yes in the same run
    return out


def build(run):
    if not os.path.isfile(os.path.join(run, "raw", "usage.json")):
        raise store.Stop("this run is finished or nothing was collected: start a new run, then collect" if os.path.isfile(os.path.join(run, "finished.json"))
                         else "run collect first")
    private = store.Private()
    cfg, unchecked, rows = store.config(), [], {}
    for fn in (skill_rows, memory_rows, app_rows, reserve_rows):
        for r in fn(run, private, unchecked):
            rows[r["key"]] = r
    for r in model_rows(run, private):
        old = rows.get(r["key"])
        if old and old.get("judged"):
            raise store.Stop("two findings about one object, make them one: " + r["key"])
        if old:  # one object, one row: judgement adds to what code found, and its action wins
            r = dict(old, text=old["text"] + ". " + r["text"], fp=old["fp"] + "+" + r["fp"], action=r["action"] or old["action"], judged=True)
        rows[r["key"]] = r
    old = store.read_json(os.path.join(run, "rows.json"), {})
    numbers = old.get("numbers") or {}  # an id belongs to one object in one state for the whole run, so an old yes cannot reach another
    settled = set((r["key"], r["fp"]) for r in store.read_json(os.path.join(run, "results.json"), {}).values() if r["result"] in DONE)
    past, out, hidden = decided(run), [], 0
    for key in sorted(rows):
        r = rows[key]
        if key in cfg["keep"] or (past.get(key) or {}).get("fp") == r["fp"] or (key, r["fp"]) in settled:
            hidden += 1
            continue
        kind = r["action"]["kind"] if r["action"] else None
        judged = r.pop("judged", False)
        state = current(r["action"])
        mark = store.sha(json.dumps([key, r["fp"], state, r["action"]], sort_keys=True))[:16]
        r.update(id=numbers.setdefault(mark, "r%d" % (len(numbers) + 1)), title=chats.mask(str(r["title"])), text=chats.mask(r["text"]),
                 details=[chats.mask(str(d)) for d in r.get("details") or []], undo=UNDO.get(kind), what=WHAT.get(kind),
                 needs_yes=bool(kind) and (judged or kind not in UNDOABLE), state=state)
        out.append(r)
    store.write_json(os.path.join(run, "rows.json"), {"rows": out, "not_checked": unchecked, "numbers": numbers})
    store.write_text(os.path.join(run, "plan.md"), plan_text(run, out, unchecked, hidden))
    return {"plan": os.path.join(run, "plan.md"), "rows": len(out), "undoable": [r["id"] for r in out if r["action"] and not r["needs_yes"]],
            "needs_yes": [r["id"] for r in out if r["needs_yes"]], "for_information": [r["id"] for r in out if not r["action"]],
            "decided_before": hidden, "not_checked": unchecked, "auto": cfg["auto"]}


def plan_text(run, rows, unchecked, hidden):
    out = ["# What this cleanup would change", "", "Nothing below has been changed.", ""]
    for head, pick in (("Small and undoable", lambda r: r["action"] and not r["needs_yes"]), ("Only with your yes", lambda r: r["needs_yes"]),
                       ("For information", lambda r: not r["action"])):
        some = [r for r in rows if pick(r)]
        if not some:
            continue
        out += ["## " + head, ""]
        for r in some:
            out.append("- **%s** %s: %s." % (r["id"], r["title"], r["text"].rstrip(".")))
            if r["action"]:
                out.append("  - Will do: %s%s" % (r["what"], ". " + r["action"]["change"] if r["action"].get("change") else ""))
                if r["action"].get("path"):
                    out.append("  - Where: `%s`" % r["action"]["path"])
                out.append("  - Undo: %s" % ("`hygiene.py rollback %s`" % run if r["undo"] == "rollback" else r["undo"]))
            out += ["  - %s" % d for d in r["details"]]  # all of them: the yes covers them all
        out.append("")
    if unchecked:
        out += ["## Not checked", ""] + ["- %s." % u for u in unchecked] + [""]
    if hidden:
        out += ["%d rows were left out: they were decided earlier." % hidden, ""]
    return "\n".join(out)


# ---------- apply ----------

def _index_drop(ch, index, lines):
    """Remove the lines with these checksums: a plan never repeats the text of the user's files."""
    text = store.read_text(index)
    ch.keep(index)
    store.write_text(index, "\n".join(l for l in text.split("\n") if store.sha(l.rstrip("\r")) not in lines))


def _do(ch, a):
    kind, path = a["kind"], a.get("path")
    if kind in ("skill_move", "skill_manual", "note_move", "task_move", "index_drop", "edit"):
        if store.Private().path(path):
            raise store.Stop("the path is private now: " + path)
        beside = {"note_move": os.path.join(os.path.dirname(path), "MEMORY.md"), "skill_manual": os.path.join(path, "SKILL.md")}.get(kind)
        if beside and store.Private().path(beside):
            raise store.Stop("it leads into a private folder: " + beside)
    if kind in ("skill_move", "task_move"):
        ch.move(path)
    elif kind == "note_move":
        index = os.path.join(os.path.dirname(path), "MEMORY.md")
        ch.move(path)
        if os.path.isfile(index):
            mine = [store.sha(l.rstrip("\r")) for l in store.read_text(index).split("\n") if links(l) == [os.path.basename(path)]]
            if mine:
                _index_drop(ch, index, mine)
    elif kind == "index_drop":
        _index_drop(ch, path, a["lines"])
    elif kind == "skill_manual":
        f = os.path.join(path, "SKILL.md")
        text = store.read_text(f)
        head = frontmatter(text)
        if not head:
            raise store.Stop("no frontmatter in " + f)
        if not re.search(r"(?m)^disable-model-invocation:\s*true", head):
            ch.keep(f)
            head_new = re.sub(r"(?m)^disable-model-invocation:.*\n?", "", head).rstrip("\n") + "\ndisable-model-invocation: true"
            store.write_text(f, text.replace(head, head_new, 1))
    elif kind == "edit":
        ch.keep(path)
        return "for the agent"
    else:
        return "for the agent"
    return "done"


def apply(run, yes, auto):
    """Do the rows the user agreed to. Each row stands alone: one that fails does not stop the others."""
    rows = dict((r["id"], r) for r in store.read_json(os.path.join(run, "rows.json"))["rows"])
    unknown = [i for i in yes if i not in rows or not rows[i]["action"]]
    if unknown:
        raise store.Stop("no such row with an action in the last plan: %s. Start a new run and show its plan" % ", ".join(unknown))
    if auto and not store.config()["auto"]:
        raise store.Stop("the user has not allowed changes without asking. Show plan.md and pass the agreed rows with --yes")
    if not yes and not auto:
        raise store.Stop("nothing was agreed: pass the rows with --yes")
    picked = [r for r in rows.values() if r["id"] in yes or (auto and r["action"] and not r["needs_yes"])]
    path = os.path.join(run, "results.json")
    results, ch = store.read_json(path, {}), store.Changes(run)
    for r in sorted(picked, key=lambda r: int(r["id"][1:])):
        if results.get(r["id"], {}).get("result") in DONE:
            continue
        try:
            if current(r["action"]) != r["state"]:
                raise store.Stop("it changed after the plan was shown: start a new run for a fresh plan")
            end = _do(ch, r["action"])
        except (store.Stop, OSError) as e:
            end = "failed: %s" % e
        results[r["id"]] = {"result": end, "key": r["key"], "fp": r["fp"], "kind": r["action"]["kind"]}
        if r["action"]["kind"].startswith("app_"):
            results[r["id"]]["action"] = r["action"]
        store.write_json(path, results)
    mine = [dict(r["action"], id=r["id"], title=r["title"]) for r in picked if results[r["id"]]["result"] == "for the agent"]
    return {"results": dict((r["id"], results[r["id"]]["result"]) for r in picked), "for_the_agent": mine,
            "undo": "hygiene.py rollback %s" % run if ch.entries else "no file was changed", "reserve": ch.reserve}


def finish(run, left, done):
    """Write what was decided, and remove the collected chat text of this run."""
    rows = store.read_json(os.path.join(run, "rows.json"), {}).get("rows") or []
    results = store.read_json(os.path.join(run, "results.json"), {})
    rows += [dict(r, id=i) for i, r in results.items() if i not in set(r["id"] for r in rows)]  # done before the plan was built again
    results = dict((i, r["result"]) for i, r in results.items())
    ids = set(r["id"] for r in rows)
    bad = [i for i in left + done if i not in ids] + [i for i in done if results.get(i) not in DONE]
    if bad:
        raise store.Stop("rows that were not shown or not applied: " + ", ".join(sorted(set(bad))))
    out, lines = {"applied": [], "left": [], "failed": [], "comes_back": []}, []
    for r in rows:
        res = results.get(r["id"], "")
        if res == "done" or r["id"] in done:
            end = "applied"
        elif r["id"] in left:
            end = "left"
        else:
            out["failed" if res else "comes_back"].append(r["id"])
            continue
        out[end].append(r["id"])
        lines.append(json.dumps({"key": r["key"], "fp": r["fp"], "decision": end, "run": os.path.basename(run)}, ensure_ascii=False))
    _decide(lines)
    forget(run)
    store.write_json(os.path.join(run, "finished.json"), out)
    return out


def _decide(lines):
    if lines:
        os.makedirs(store.state_dir(), exist_ok=True)
        with open(store.decisions_path(), "a", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")


def installed(run):
    """The cures switched on in this run and not taken back."""
    return [{"mistake": k, "cure": v.get("cure"), "undo": v.get("undo")} for k, v in sorted(chats.ledger().items())
            if v.get("cured") and v.get("cured_run") == os.path.basename(run)]


def undo(run):
    """Undo the file changes, name what the agent must undo, and forget that these rows were done: a new yes works again."""
    path = os.path.join(run, "results.json")
    results, out = store.read_json(path, {}), store.rollback(run)
    back, cures = dict((i, r) for i, r in results.items() if r["result"] in DONE), installed(run)
    app = [dict(r["action"], undo=UNDO[r["kind"]]) for r in back.values() if r.get("action")]
    out["for_the_agent"] = {"app": app, "cures": cures}
    if not back:
        return out
    store.write_json(path, dict((i, r) for i, r in results.items() if i not in back))
    _decide([json.dumps({"key": r["key"], "fp": r["fp"], "decision": "undone", "run": os.path.basename(run)}, ensure_ascii=False) for r in back.values()])
    return dict(out, rows=sorted(back))


def withdraw(run, titles):
    """Take the titles of dropped chats out of a plan and out of the app's list. The numbers stay, so an old yes cannot reach another row."""
    app, path = os.path.join(run, "raw", "app-sessions.json"), os.path.join(run, "rows.json")
    if os.path.isfile(app):
        os.remove(app)
    old = store.read_json(path, {})
    if titles & set(d for r in old.get("rows") or [] for d in r.get("details") or []):
        store.write_json(path, dict(old, rows=[]))
        store.write_text(os.path.join(run, "plan.md"), "A chat of this plan was dropped. Build the plan again.\n")


def forget(run):
    """Remove the chat text collected into this run folder: files this skill wrote itself."""
    for d, pattern in (("raw", "*"), ("model", "corrections-*")):
        for f in glob.glob(os.path.join(glob.escape(run), d, pattern)):
            if os.path.isfile(f):
                os.remove(f)
