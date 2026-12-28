# -*- coding: utf-8 -*-
"""Shared parts: folders, settings, private zones, and changes that can be undone.

  AGENT_HYGIENE_HOME  this skill's own folder (default: ~/.agent-hygiene)
  CLAUDE_CONFIG_DIR   the Claude Code folder (default: ~/.claude)
  CODEX_HOME          the Codex folder (default: ~/.codex)
"""
import hashlib
import json
import os
import re
import shutil
import time
import unicodedata


class Stop(Exception):
    """A stop the agent must report."""


def state_dir():
    return os.path.abspath(os.environ.get("AGENT_HYGIENE_HOME") or os.path.expanduser("~/.agent-hygiene"))


def claude_dir():
    return os.path.abspath(os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude"))


def codex_dir():
    return os.path.abspath(os.environ.get("CODEX_HOME") or os.path.expanduser("~/.codex"))


def read_text(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def write_text(path, text):
    path = os.path.realpath(path)  # a linked file stays a link, its target changes
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".hygiene-tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    if os.path.exists(path):
        shutil.copymode(path, tmp)
    os.replace(tmp, path)


def read_json(path, default=None):
    if not os.path.isfile(path):
        if default is not None:
            return default
        raise Stop("missing file: " + path)
    try:
        return json.loads(read_text(path))
    except ValueError as e:
        raise Stop("%s is not valid JSON: %s" % (path, e))


def write_json(path, data):
    write_text(path, json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True) + "\n")


def sha(text):
    return hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()


def fingerprint(path):
    """What is on the disk at path now: a yes holds only while this stays the same."""
    if os.path.islink(path):
        return "link:" + os.readlink(path)
    if os.path.isfile(path):
        with open(path, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()
    if not os.path.isdir(path):
        return "missing"
    seen = []
    for d, dirs, files in os.walk(path):
        dirs.sort()
        for n in sorted(files):
            p = os.path.join(d, n)
            s = os.stat(p) if os.path.exists(p) else os.lstat(p)
            seen.append("%s %d %d" % (os.path.relpath(p, path), s.st_size, s.st_mtime_ns))
    return sha("\n".join(seen))


# ---------- settings ----------

DEFAULTS = {
    "private": None,        # {"folders": [], "words": []}. None: the user was not asked yet
    "days": 28,             # the period of the user's messages
    "unused_days": 30,      # when a skill, a connector or a chat counts as idle
    "auto": False,          # may a run apply the undoable rows without asking
    "keep": [],             # row keys that never get a row, such as "skill:name"
}


def config_path():
    return os.path.join(state_dir(), "config.json")


def config():
    cfg = dict(DEFAULTS)
    cfg.update(read_json(config_path(), {}))
    return cfg


def dropped_path():
    return os.path.join(state_dir(), "dropped-chats.json")


def decisions_path():
    return os.path.join(state_dir(), "decisions.jsonl")


def ledger_path():
    return os.path.join(state_dir(), "mistakes.json")


# ---------- private zones ----------

def fold(text):
    """One spelling for names a disk may treat as one: composed Unicode, no letter case, forward slashes."""
    if not text.isascii():
        text = unicodedata.normalize("NFC", text)
    return text.replace("\\\\", "/").replace("\\", "/").casefold()


def slug(path):
    """The folder name Claude Code gives to the chats of a project."""
    return re.sub(r"[^A-Za-z0-9]", "-", path)


WORD_KEYS = ("cwd", "title", "customTitle", "aiTitle", "summary", "agentName", "path", "file_path", "filePath", "filename",
             "displayPath", "notebook_path", "skill")
WRITTEN = ("content", "old_string", "new_string", "new_source")  # text a call writes into a file
CALLS = ("tool_use", "function_call", "custom_tool_call", "local_shell_call")
PLACES = ('"cwd":', '"workdir":', '"file_path":', '"filePath":', '"path":', '"notebook_path":', '"filename":')
WALKED = (re.compile(r"/(?<![\w.:/~-]/)[^\s\"'`\\;|&<>()*$]+"), re.compile(r"~/[^\s\"'`\\;|&<>()*$]+"))  # full paths inside a command
ESCAPED = re.compile(r"\\u[0-9a-fA-F]{4}")  # a letter written as a code: the line must be parsed to be compared


class Private(object):
    """What the user keeps out of the cleanup. In doubt a chat is left out."""

    def __init__(self, zones=None):
        zones = config()["private"] if zones is None else zones
        if zones is None:
            raise Stop("private zones are not set. Ask the user which folders and topics are private, then run: "
                       "hygiene.py setup --private-folder PATH --private-word WORD, or setup --no-private")
        self.folders, self.slugs, bases = [], [], []
        self.led, self.real = {}, {}  # path: does it lead into a private folder; folder: where it really is
        for f in zones.get("folders") or []:
            full = os.path.abspath(os.path.expanduser(f))
            for p in {full, os.path.realpath(full)}:
                self.folders.append(fold(p).rstrip("/"))
                self.slugs.append((slug(p), p.isascii()))
                bases.append(fold(os.path.basename(p)))
        self.words = [fold(w) for w in zones.get("words") or [] if w.strip()]
        self.marks = [m for m in set(self.words + bases) if m]
        names = "|".join(re.escape(b) for b in bases if b)
        edge = r"(?:^|[\s\"'`=:(/])"
        # a file inside the folder, anywhere in a chat. The bare folder name is not enough there: instructions name it too
        self.inside = re.compile(edge + "(?:%s)/[^\\s\"'`][^\"'`\\n]{0,80}?\\.\\w{1,8}" % names) if names else None
        self.named = re.compile(edge + "(?:%s)(?:$|[\\s\"'`/)|;&*])" % names) if names else None  # the folder itself, in a call

    def word(self, text):
        t = fold(text)
        return any(w in t for w in self.words)

    def path(self, path):
        """Is this path private, by its written form or by where it leads?"""
        for p in {os.path.abspath(path), os.path.realpath(path)}:
            t = fold(p)
            if self._under(t) or any(w in t for w in self.words):
                return True
        return False

    def _under(self, t):
        return any(t == f or t.startswith(f + "/") for f in self.folders)

    def unopened(self, project):
        """Can a project's chats be left out by the folder name alone, before a file is opened?"""
        if self.word(project):
            return True
        # letters outside ASCII all become "-", so such a name proves nothing: the chat's own folder field decides
        return any(plain and (project == s or project.startswith(s + "-")) for s, plain in self.slugs)

    def line(self, raw):
        """Does this journal line touch a private zone? Reads the line as data."""
        if self.folders and self._linked(raw):
            return True
        low = fold(raw).replace("/ ", " ")  # a space escaped in a shell command
        if not any(m in low for m in self.marks) and not ESCAPED.search(raw):
            return False
        try:
            data = json.loads(raw)
        except ValueError:
            return any(m in low for m in self.marks)  # it names the zone and cannot be checked
        return self._walk(data, False)

    def _real(self, path):
        """os.path.realpath that remembers folders: journals name the same ones thousands of times."""
        if len(path) > 1000:
            return os.path.realpath(path) if len(path) < 4096 else path  # longer than any path a system opens
        head, name = os.path.split(path)
        if not name or head == path:
            return path
        if head not in self.real:
            self.real[head] = self._real(head)
        full = os.path.join(self.real[head], name)
        return os.path.realpath(full) if os.path.islink(full) else full

    def _linked(self, raw):
        """Does a full path of this line lead into a private folder through a link?"""
        found = set()
        for key in PLACES:  # plain search: journals run to gigabytes
            at = raw.find(key)
            while at >= 0:
                start = raw.find('"', at + len(key)) + 1
                end = raw.find('"', start)
                if start and end > 0 and not raw[at + len(key):start - 1].strip():
                    found.add(raw[start:end])
                at = raw.find(key, at + len(key))
        if any(c in raw for c in CALLS):
            text = raw.replace("${HOME}/", "~/").replace("$HOME/", "~/")
            for rx in WALKED:
                found.update(rx.findall(text))
        for p in found:
            if p not in self.led:
                try:
                    full = os.path.expanduser(json.loads('"%s"' % p) if "\\" in p else p)
                    self.led[p] = os.path.isabs(full) and self._under(fold(self._real(os.path.normpath(full))))
                except (ValueError, OSError):
                    self.led[p] = False
            if self.led[p]:
                return True
        return False

    def _said(self, given):
        """Does a call hold a private word, also in the text it writes?"""
        if isinstance(given, str) and ESCAPED.search(given):
            try:
                given = json.loads(given)
            except ValueError:
                pass
        return self.word(given if isinstance(given, str) else json.dumps(given, ensure_ascii=False))

    def _walk(self, value, call):
        if isinstance(value, dict):
            kind = value.get("type")
            for k, v in value.items():
                inside = call and k not in WRITTEN
                if kind in CALLS and k in ("input", "arguments", "action"):
                    inside = True
                    if self.words and self._said(v):
                        return True
                if k in WORD_KEYS and isinstance(v, str) and (self.word(v) or k == "cwd" and self._under(fold(v))):
                    return True
                if self._walk(v, inside):
                    return True
            return False
        if isinstance(value, list):
            return any(self._walk(v, call) for v in value)
        if not isinstance(value, str):
            return False
        t = fold(value.replace("\\ ", " "))
        if self.inside and self.inside.search(t):
            return True
        if call and (any(x in t for x in self.words + self.folders) or (self.named and self.named.search(t))):
            return True
        return any(self.word(m) for m in re.findall(r"<command-name>([^<]*)", value))


# ---------- changes that can be undone ----------

class Changes(object):
    """Copies and moves of one run. The manifest is written before each change, so a broken run can be undone."""

    def __init__(self, run):
        self.path = os.path.join(run, "rollback.json")
        old = read_json(self.path, {})
        self.reserve = old.get("reserve") or os.path.join(state_dir(), "reserve", os.path.basename(run))
        self.entries = old.get("entries") or []

    def _add(self, entry):
        self.entries.append(entry)
        write_json(self.path, {"reserve": self.reserve, "entries": self.entries})

    def _slot(self, path):
        n = len(self.entries) + 1
        while os.path.lexists(os.path.join(self.reserve, "%03d" % n)):
            n += 1  # left from changes of this run that were undone
        return os.path.join(self.reserve, "%03d" % n, os.path.basename(path))

    def keep(self, path):
        """Copy a file before its first change, or note that it is new."""
        path = os.path.abspath(path)
        if any(e["path"] == path and e["type"] in ("changed", "created") for e in self.entries):
            return
        if os.path.isdir(path):
            raise Stop("keep takes files, not folders: " + path)
        if not os.path.lexists(path):
            self._add({"type": "created", "path": path})
            return
        real = os.path.realpath(path)
        dst = self._slot(path)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(real, dst)
        self._add({"type": "changed", "path": real, "reserve": dst})

    def move(self, path):
        path = os.path.abspath(path)
        dst = self._slot(path)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        self._add({"type": "moved", "path": path, "reserve": dst})
        os.rename(path, dst)  # a rename never copies and removes: across disks it fails and nothing changes


def rollback(run):
    """Undo the file changes of a run, newest first. Safe to repeat after a break."""
    path = os.path.join(run, "rollback.json")
    man = read_json(path, {})
    if not man:
        return {"undone": [], "note": "already undone" if os.path.isfile(path + ".done") else "this run changed no files"}
    undone, saved = [], []
    after = os.path.join(man["reserve"], "after-" + time.strftime("%H%M%S"))
    for n, e in reversed(list(enumerate(man["entries"]))):
        p, copy = e["path"], e.get("reserve")
        if e["type"] == "moved":
            if not os.path.lexists(copy):
                continue
            if os.path.lexists(p):
                raise Stop("cannot move back, the place is taken: %s. Free it and run rollback again" % p)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            os.rename(copy, p)
        else:
            if os.path.isfile(p):
                if e["type"] == "changed" and fingerprint(p) == fingerprint(copy):
                    continue
                mine = os.path.join(after, str(n), os.path.basename(p))  # work done since the run is not lost
                os.makedirs(os.path.dirname(mine), exist_ok=True)
                shutil.copy2(p, mine)
                saved.append(mine)
                if e["type"] == "created":
                    os.remove(p)
            elif e["type"] == "created":
                continue
            if e["type"] == "changed":
                os.makedirs(os.path.dirname(p), exist_ok=True)
                shutil.copy2(copy, p)
        undone.append("%s %s" % (e["type"], p))
    os.replace(path, path + ".done")
    return {"undone": undone, "state_before_rollback": saved,
            "note": "actions made in the app are undone in the app"}
