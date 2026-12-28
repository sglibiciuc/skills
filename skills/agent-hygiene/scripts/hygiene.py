#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Command line of the agent-hygiene skill. Prints JSON. Python 3.8 or newer, no other packages.

  setup [--private-folder PATH]... [--private-word WORD]... [--no-private] [--auto on|off] [--keep KEY]...
                               settings; without arguments shows them
  start                        make a run folder and print it as RUN
  collect RUN [--days N]       read the chat journals into RUN/raw
  drop RUN CHAT...             leave these chats out for good and remove what was collected
  known                        mistakes of earlier runs
  count RUN                    corrections by mistake, from RUN/model/corrections-*.json
  find RUN REGEX               the user's messages that match
  replay RUN                   write RUN/raw/replay.jsonl: answers and calls of the collected chats, keys hidden
  record RUN                   keep RUN/model/mistakes.json in the ledger
  rows RUN                     what would be tidied: RUN/rows.json and RUN/plan.md
  apply RUN --yes r1,r2        do the rows the user agreed to
  apply RUN --auto             do the undoable rows, when the user has allowed it
  keep RUN FILE...             copy files to the reserve before you change or create them
  finish RUN [--left r3] [--done r4]
                               write the decisions and remove the collected chat text
  rollback RUN                 undo the file changes of a run
  runs                         earlier runs, and which can be undone

Only apply, keep, finish and rollback touch files outside RUN and this skill's own folder:
apply and rollback change them, keep only copies them.
"""
import argparse
import glob
import json
import os
import re
import sys
import time

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import chats  # noqa: E402
import store  # noqa: E402
import tidy  # noqa: E402


def runs():
    return os.path.join(store.state_dir(), "runs")


def setup(a):
    cfg = store.read_json(store.config_path(), {})
    if a.private_folder or a.private_word or a.no_private:
        old = cfg.get("private") or {}
        if a.no_private and (a.private_folder or a.private_word):
            raise store.Stop("--no-private goes alone")
        lost = [f for f in a.private_folder if not os.path.isdir(os.path.expanduser(f))]
        if lost:
            raise store.Stop("no such folder: " + ", ".join(lost))
        cfg["private"] = {"folders": [], "words": []} if a.no_private else {
            "folders": sorted(set(old.get("folders") or []) | set(os.path.abspath(os.path.expanduser(f)) for f in a.private_folder)),
            "words": sorted(set(old.get("words") or []) | set(a.private_word))}
    if a.auto == "on" and not glob.glob(os.path.join(glob.escape(runs()), "*", "finished.json")):
        raise store.Stop("the first run only shows the plan: finish one run before you allow changes without asking")
    if a.auto:
        cfg["auto"] = a.auto == "on"
    if a.keep:
        cfg["keep"] = sorted(set(cfg.get("keep") or []) | set(a.keep))
    if cfg:
        store.write_json(store.config_path(), cfg)
    return store.config()


def start(a):
    store.Private()  # stops when the user was not asked about private zones
    base = time.strftime("%Y-%m-%d")
    name, n = base, 1
    while os.path.exists(os.path.join(runs(), name)):
        n += 1
        name = "%s-%d" % (base, n)
    first = not glob.glob(os.path.join(glob.escape(runs()), "*", "finished.json"))
    os.makedirs(os.path.join(runs(), name, "model"))
    if os.name == "posix":
        os.chmod(store.state_dir(), 0o700)
    return {"run": os.path.join(runs(), name), "first_run": first, "auto": store.config()["auto"]}


def drop(a):
    known = dict((c["chat"], c["title"]) for c in store.read_json(os.path.join(a.run, "raw", "chats.json")))
    ids = set(i for c in a.items for i in known if len(c) >= 8 and i.startswith(c))
    if len(ids) < len(set(a.items)):
        raise store.Stop("some of these chats are not in raw/chats.json")
    # the title only as a checksum: enough to keep the chat out of the app's list too
    store.write_json(store.dropped_path(), dict(store.read_json(store.dropped_path(), {}), **dict((i, store.sha(known[i])) for i in ids)))
    for d in glob.glob(os.path.join(glob.escape(runs()), "*")):
        here = dict((c["chat"], c["title"]) for c in store.read_json(os.path.join(d, "raw", "chats.json"), []))
        if d == a.run or ids & set(here):
            chats.clear(d)
        tidy.withdraw(d, set(t[i] for t in (known, here) for i in ids if i in t))  # it may have been renamed between the runs
    return {"dropped": len(ids), "next": "run collect again"}


def listed():
    out = []
    for d in sorted(glob.glob(os.path.join(glob.escape(runs()), "*")), key=os.path.getmtime, reverse=True):
        done = store.read_json(os.path.join(d, "results.json"), {})
        changed, cures = sorted(r["key"] for r in done.values() if r["result"] in tidy.DONE), [c["mistake"] for c in tidy.installed(d)]
        out.append({"run": d, "finished": os.path.isfile(os.path.join(d, "finished.json")), "changed": changed, "cures": cures,
                    "can_undo": bool(changed or cures or os.path.isfile(os.path.join(d, "rollback.json")))})
    return out


def keep(a):
    private, ch = store.Private(), store.Changes(a.run)
    hidden = [p for p in a.items if private.path(p)]
    if hidden:
        raise store.Stop("private: " + ", ".join(hidden))
    for p in a.items:
        ch.keep(p)
    return {"kept": len(a.items), "undo": "hygiene.py rollback %s" % a.run}


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("setup")
    p.add_argument("--private-folder", action="append", default=[], help="chats of this folder, and chats that opened something in it, are left out")
    p.add_argument("--private-word", action="append", default=[],
                   help="a chat is left out when its title, messages, paths or calls contain this, in any case, also inside a longer word")
    p.add_argument("--no-private", action="store_true", help="the user said that nothing is private")
    p.add_argument("--auto", choices=("on", "off"))
    p.add_argument("--keep", action="append", default=[])
    sub.add_parser("start")
    sub.add_parser("known")
    sub.add_parser("runs")
    for name in ("collect", "count", "record", "rows", "apply", "finish", "rollback", "find", "replay", "drop", "keep"):
        p = sub.add_parser(name)
        p.add_argument("run")
        if name == "collect":
            p.add_argument("--days", type=int)
        if name in ("drop", "keep"):
            p.add_argument("items", nargs="+")
        if name == "find":
            p.add_argument("regex")
        if name == "apply":
            p.add_argument("--yes", default="")
            p.add_argument("--auto", action="store_true")
        if name == "finish":
            p.add_argument("--left", default="")
            p.add_argument("--done", default="")
    a = ap.parse_args(argv)
    if hasattr(a, "run"):
        a.run = os.path.realpath(a.run)
        if os.path.dirname(a.run) != os.path.realpath(runs()) or not os.path.isdir(a.run):
            raise store.Stop("not a run folder of this skill: " + a.run)
    ids = lambda s: [x for x in re.split(r"[,\s]+", s) if x]  # noqa: E731
    return {
        "setup": lambda: setup(a), "start": lambda: start(a), "known": lambda: sorted(chats.ledger()), "runs": listed,
        "collect": lambda: chats.collect(a.run, a.days or store.config()["days"]), "drop": lambda: drop(a),
        "count": lambda: chats.count(a.run), "find": lambda: chats.find(a.run, a.regex), "record": lambda: chats.record(a.run),
        "rows": lambda: tidy.build(a.run), "apply": lambda: tidy.apply(a.run, ids(a.yes), a.auto), "keep": lambda: keep(a),
        "finish": lambda: tidy.finish(a.run, ids(a.left), ids(a.done)), "rollback": lambda: tidy.undo(a.run),
        "replay": lambda: chats.replay(a.run),
    }[a.cmd]()


if __name__ == "__main__":
    try:
        print(json.dumps(main(sys.argv[1:]), ensure_ascii=False, indent=1, sort_keys=True))
    except store.Stop as e:
        print("STOP: %s" % e, file=sys.stderr)
        sys.exit(2)
