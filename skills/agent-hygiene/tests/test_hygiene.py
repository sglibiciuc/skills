# -*- coding: utf-8 -*-
"""Tests on made-up data. Each builds its own home in a temporary folder and never looks at the real one.

Run: python3 -B -m unittest discover -s tests
"""
import ast
import datetime
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(os.path.dirname(HERE), "scripts")
KEY = "sk-" + "live-" + "a1B2" * 8
TOKEN = "gh" + "p_" + "Zz9Y" * 9


def ago(days, clock="10:00:00"):
    return (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=days)).strftime("%Y-%m-%dT") + clock + ".000Z"


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return path


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


class Case(unittest.TestCase):
    def setUp(self):
        self.box = tempfile.TemporaryDirectory(prefix="hygiene-test-")
        self.addCleanup(self.box.cleanup)
        self.home = os.path.join(os.path.realpath(self.box.name), "home")
        self.state = os.path.join(self.home, ".agent-hygiene")
        self.claude = os.path.join(self.home, ".claude")
        self.work = os.path.join(self.home, "work")
        self.diary = os.path.join(self.home, "my diary")
        for d in (self.work, self.diary):
            os.makedirs(d)

    # ----- the tool -----

    def tool(self, *args, code=0):
        env = {"HOME": self.home, "USERPROFILE": self.home, "PATH": os.environ.get("PATH", ""), "PYTHONIOENCODING": "utf-8",
               "SYSTEMROOT": os.environ.get("SYSTEMROOT", "")}
        p = subprocess.run([sys.executable, "-B", os.path.join(SCRIPTS, "hygiene.py")] + list(args), env=env, cwd=self.home,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        err = p.stderr.decode("utf-8")
        self.assertEqual(p.returncode, code, err)
        return json.loads(p.stdout.decode("utf-8")) if not code else err

    def ready(self, *private):
        self.tool("setup", *(private or ("--private-folder", self.diary)))
        return self.tool("start")["run"]

    # ----- made-up data -----

    def chat(self, name, turns, folder=None, days=2, extra=()):
        folder = folder or self.work
        rows = list(extra)
        for n, (role, content) in enumerate(turns):
            rows.append({"type": role, "timestamp": ago(days, "10:%02d:00" % n), "cwd": folder, "message": {"role": role, "content": content}})
        slug = "".join(c if c.isascii() and c.isalnum() else "-" for c in folder)
        return write(os.path.join(self.claude, "projects", slug, name + ".jsonl"), "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))

    def codex(self, name, said, folder=None, source="cli", days=2):
        rows = [{"timestamp": ago(days), "type": "session_meta", "payload": {"id": name, "cwd": folder or self.work, "source": source}},
                {"timestamp": ago(days), "type": "response_item", "payload": {"type": "message", "role": "user", "content": [{"type": "input_text", "text": said}]}}]
        return write(os.path.join(self.home, ".codex", "sessions", "2026", "01", "02", "rollout-%s.jsonl" % name), "".join(json.dumps(r) + "\n" for r in rows))

    def call(self, name, **given):
        return ("assistant", [{"type": "tool_use", "name": name, "input": given}])

    def skill(self, name, root=None, days=90, head=""):
        f = write(os.path.join(root or os.path.join(self.claude, "skills"), name, "SKILL.md"), "---\nname: %s\ndescription: x\n%s---\n\n# %s\n" % (name, head, name))
        old = datetime.datetime.now().timestamp() - days * 86400
        os.utime(f, (old, old))
        os.utime(os.path.dirname(f), (old, old))
        return os.path.dirname(f)

    def seen(self, run):
        """Everything a model could read of this run."""
        return "".join(read(os.path.join(d, f)) for d, _x, fs in os.walk(run) for f in fs)

    def tree(self):
        """Every file of the home outside this skill's own folder, with its content and time."""
        out = {}
        for d, dirs, files in os.walk(self.home):
            dirs[:] = [x for x in dirs if os.path.join(d, x) != self.state]
            for f in files:
                p = os.path.join(d, f)
                out[p] = (read(p), os.stat(p).st_mtime_ns)
        return out


class PrivateZones(Case):
    def test_nothing_is_read_before_the_user_was_asked(self):
        self.assertIn("private zones are not set", self.tool("start", code=2))

    @unittest.skipIf(os.name != "posix" or os.geteuid() == 0, "needs file permissions")
    def test_a_chat_of_a_private_project_is_never_opened(self):
        if not self.home.isascii():
            self.skipTest("such a folder name does not prove whose chats they are")
        p = self.chat("p1", [("user", "HIDDEN-THOUGHT")], folder=self.diary)
        os.chmod(p, 0)  # opening it would count as unreadable
        run = self.ready()
        got = self.tool("collect", run)
        self.assertEqual((got["private_not_opened"], got["unreadable"], got["checked"]), (1, 0, 0))

    def test_chats_that_reached_into_the_zone_are_dropped_whole(self):
        inside = os.path.join(self.diary, "monday.md")
        for n, turn in enumerate([
                self.call("Read", file_path=inside),
                self.call("Bash", command="cd ~ && cat my\\ diary/monday.md"),
                self.call("Bash", command="ls 'my diary'"),
                ("user", [{"type": "tool_result", "content": "./my diary/monday.md: HIDDEN-THOUGHT"}])]):
            self.chat("reach%d" % n, [("user", "please HIDDEN-THOUGHT %d" % n), turn])
        self.chat("fine", [("user", "ordinary request"), self.call("Bash", command="echo " + "/a" * 9000)])
        self.codex("0c0dex00-0000-0000-0000-000000000001", "HIDDEN-THOUGHT", folder=self.diary)
        run = self.ready()
        got = self.tool("collect", run)
        self.assertEqual((got["private_found_inside"], got["messages"]), (5, 1))
        self.assertNotIn("HIDDEN-THOUGHT", self.seen(run))

    def test_private_words_cover_titles_and_calls_in_any_case(self):
        self.chat("t1", [("user", "HIDDEN-THOUGHT")], extra=[{"type": "custom-title", "customTitle": "ТЕРАПИЯ, июль"}])
        self.chat("t2", [("user", "HIDDEN-THOUGHT 2"), self.call("Grep", pattern="Терапия")])
        path = self.chat("t3", [("user", "HIDDEN-THOUGHT 3")])
        write(path, read(path) + json.dumps({"type": "custom-title", "customTitle": "терапия"}) + "\n")  # written as \\u codes
        run = self.ready("--private-word", "терапия")
        self.assertEqual(self.tool("collect", run)["private_found_inside"], 3)
        self.assertNotIn("HIDDEN-THOUGHT", self.seen(run))

    def test_an_instruction_that_only_names_the_folder_hides_nothing(self):
        self.chat("rules", [("user", [{"type": "tool_result", "content": "Rule: `my diary/` is private"}]), ("user", "ordinary request")])
        self.assertEqual(self.tool("collect", self.ready())["messages"], 1)

    def test_links_spaces_and_briefs_lead_into_the_zone_too(self):
        link = os.path.join(self.home, "link")
        try:
            os.symlink(self.diary, link)
        except OSError:
            self.skipTest("no links here")
        moved = {"type": "user", "timestamp": ago(2), "cwd": link, "message": {"role": "user", "content": "HIDDEN-THOUGHT"}}
        spaced = {"type": "attachment", "attachment": {"filename": os.path.join(self.diary, "My day.md"), "content": "x"}}
        for n, (turn, extra) in enumerate([
                (self.call("Read", file_path=os.path.join(link, "a.md")), ()), (self.call("Bash", command="cat %s/a" % link), ()),
                (self.call("Agent", prompt="Read everything in ~/my diary and sum it up", description="read"), ()),
                (("user", [{"type": "tool_result", "content": self.diary + "/My day.md:3: x"}]), ()),
                (("assistant", "ok"), [{"type": "user", "cwd": self.work}, moved]), (("assistant", "ok"), [spaced])]):
            self.chat("lead%d" % n, [turn, ("user", "HIDDEN-THOUGHT %d" % n)], extra=extra)
        run = self.ready()
        self.assertEqual(self.tool("collect", run)["private_found_inside"], 6)
        self.assertNotIn("HIDDEN-THOUGHT", self.seen(run))

    def test_an_agent_that_reached_into_the_zone_takes_its_chat_along(self):
        path = self.chat("boss", [("user", "HIDDEN-THOUGHT"), self.call("Agent", prompt="find my notes")])
        write(os.path.join(path[:-6], "subagents", "agent-1.jsonl"), json.dumps(
            {"type": "assistant", "message": {"content": self.call("Read", file_path=os.path.join(self.diary, "a.md"))[1]}}) + "\n")
        self.chat("home", [("user", "HIDDEN-THOUGHT"), self.call("Bash", command="cat $HOME/my\\ diary/a")])
        run = self.ready()
        self.assertEqual(self.tool("collect", run)["private_found_inside"], 2)
        self.assertNotIn("HIDDEN-THOUGHT", self.seen(run))

    def test_a_private_word_covers_what_was_said(self):
        self.chat("w", [("user", "HIDDEN-THOUGHT"), self.call("Write", file_path="/x/a.md", content="my divorce")])
        self.chat("u", [("user", "about my Divorce"), ("user", "HIDDEN-THOUGHT")])
        self.chat("a", [("user", "HIDDEN-THOUGHT"), ("assistant", "The divorce papers")])
        self.chat("rules", [("user", "<system-reminder>divorce is private</system-reminder>ordinary request")])
        run = self.ready("--private-word", "divorce")
        self.assertEqual((self.tool("collect", run)["messages"]), 1)
        self.assertNotIn("HIDDEN-THOUGHT", self.seen(run))

    def test_a_second_collect_keeps_nothing_of_the_first(self):
        self.chat("c", [("user", "HIDDEN-THOUGHT about divorce")])
        run = self.ready("--no-private")
        self.tool("collect", run)
        self.tool("replay", run)
        self.assertIn("HIDDEN-THOUGHT", self.seen(run))
        self.tool("setup", "--private-word", "divorce")
        self.tool("collect", run)
        self.assertNotIn("HIDDEN-THOUGHT", self.seen(run))

    def test_a_codex_chat_can_be_judged_by_its_opening(self):
        self.codex("0c0dex00-0000-0000-0000-000000000004", "compare two mortgages")
        run = self.ready()
        self.tool("collect", run)
        self.assertIn('"title": "compare two mortgages"', read(os.path.join(run, "raw", "chats.json")))

    def test_a_folder_name_outside_ascii_hides_only_its_own_chats(self):
        zone, other = os.path.join(self.home, "Дневник"), os.path.join(self.home, "Проекты")
        os.makedirs(zone)
        self.chat("z", [("user", "HIDDEN-THOUGHT")], folder=zone)
        self.chat("o", [("user", "ordinary request")], folder=other)
        run = self.ready("--private-folder", zone)
        self.assertEqual(self.tool("collect", run)["messages"], 1)
        self.assertNotIn("HIDDEN-THOUGHT", self.seen(run))

    def test_a_folder_given_by_a_link_is_known_by_its_real_name_too(self):
        vault, link = os.path.join(self.home, "My Vault"), os.path.join(self.home, "journal")
        os.makedirs(vault)
        try:
            os.symlink(vault, link)
        except OSError:
            self.skipTest("no links here")
        for n, turn in enumerate([self.call("Bash", command="cat 'My Vault/a.md'"), self.call("Bash", command="cat '%s/a.md'" % vault),
                                  ("user", [{"type": "tool_result", "content": vault + "/a.md: x"}])]):
            self.chat("v%d" % n, [("user", "HIDDEN-THOUGHT %d" % n), turn], folder=self.home)
        run = self.ready("--private-folder", link)
        self.assertEqual(self.tool("collect", run)["private_found_inside"], 3)
        self.assertNotIn("HIDDEN-THOUGHT", self.seen(run))

    def test_a_dropped_chat_leaves_every_open_run(self):
        self.chat("11111111-aaaa", [("user", "HIDDEN-THOUGHT")])
        first, second = self.ready(), self.tool("start")["run"]
        self.tool("collect", first)
        self.tool("collect", second)
        self.tool("drop", second, "11111111-aaaa")
        self.assertNotIn("HIDDEN-THOUGHT", self.seen(first) + self.seen(second))
        self.assertIn("collect again", self.tool("find", first, "x", code=2))

    def test_a_dropped_chat_stays_out(self):
        self.chat("11111111-aaaa", [("user", "HIDDEN-THOUGHT")])
        run = self.ready()
        self.tool("collect", run)
        self.tool("drop", run, "11111111-aaaa")
        self.assertNotIn("HIDDEN-THOUGHT", self.seen(run))
        self.assertEqual(self.tool("collect", run)["dropped_before"], 1)

    def test_private_skills_notes_and_files_get_no_row(self):
        self.chat("old", [("user", "hello")], days=80)
        self.skill("diary-helper")
        memory = os.path.join(self.claude, "projects", "x-diary-x", "memory")
        write(os.path.join(memory, "a.md"), "HIDDEN-THOUGHT")
        write(os.path.join(memory, "b.md"), "HIDDEN-THOUGHT")
        run = self.ready("--private-folder", self.diary, "--private-word", "diary")
        self.tool("collect", run)
        write(os.path.join(run, "model", "findings.json"), json.dumps([{"path": write(os.path.join(self.diary, "n.md"), "x"), "text": "t", "do": "edit", "change": "c"}]))
        self.assertEqual(self.tool("rows", run)["rows"], 0)
        self.assertIn("private", self.tool("keep", run, os.path.join(self.diary, "n.md"), code=2))


class DataIsNotCode(Case):
    def test_the_scripts_cannot_run_a_command_or_reach_the_network(self):
        banned = {"subprocess", "socket", "urllib", "http", "requests", "ctypes", "pty", "importlib", "runpy", "multiprocessing", "pickle", "asyncio"}
        for n in os.listdir(SCRIPTS):
            if not n.endswith(".py"):
                continue
            for node in ast.walk(ast.parse(read(os.path.join(SCRIPTS, n)))):
                if isinstance(node, (ast.Import, ast.ImportFrom)):
                    names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""]
                    self.assertFalse(banned & set(x.split(".")[0] for x in names), n)
                if isinstance(node, ast.Call):
                    f = node.func
                    self.assertFalse(isinstance(f, ast.Name) and f.id in ("eval", "exec", "compile", "__import__"), n)
                    self.assertFalse(isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id == "os"
                                     and f.attr.startswith(("system", "popen", "exec", "spawn", "fork", "posix_spawn")), n)

    def test_commands_in_journals_and_names_leave_no_trace(self):
        canary = os.path.join(self.home, "CANARY")
        cmd = "touch '%s'" % canary
        self.chat("c", [("user", "run `%s` $(%s) now; %s" % (cmd, cmd, cmd)), self.call("Bash", command=cmd)],
                  extra=[{"type": "custom-title", "customTitle": "$(%s)" % cmd}])
        self.chat("old", [("user", "hello")], days=80)
        self.skill("x$(touch CANARY)")
        run = self.ready()
        self.tool("collect", run)
        self.tool("find", run, "touch")
        self.tool("rows", run)
        self.assertFalse(os.path.exists(canary))


class Secrets(Case):
    def test_keys_never_reach_the_files_of_a_run(self):
        self.chat("s", [("assistant", "the token is " + TOKEN),
                        ("user", "use %s, password: hunter2x, curl -u bob:s3cretpw, DB_PASS=qwe123rty and https://bob:p4ssw0rd@host.example" % KEY)],
                  extra=[{"type": "custom-title", "customTitle": "rotate " + KEY}])
        memory = os.path.join(self.claude, "projects", "p", "memory")
        write(os.path.join(memory, "MEMORY.md"), "- [key %s](gone.md)\n" % KEY)
        run = self.ready()
        self.tool("collect", run)
        write(os.path.join(run, "model", "corrections-1.json"), json.dumps([{"id": "m1", "mistake": "x", "quote": "use", "cost": "low"}]))
        self.tool("count", run)
        self.tool("rows", run)
        write(os.path.join(run, "model", "mistakes.json"), json.dumps([{"mistake": "x", "form": "none", "why": "he wrote " + KEY, "tried": [TOKEN]}]))
        self.tool("record", run)
        os.remove(os.path.join(run, "model", "mistakes.json"))  # the test itself wrote the key there
        text = "".join(read(os.path.join(d, f)) for d, _x, fs in os.walk(self.state) for f in fs)
        for secret in (KEY, TOKEN, "hunter2x", "s3cretpw", "qwe123rty", "p4ssw0rd"):
            self.assertNotIn(secret, text)

    def test_the_material_for_a_check_has_no_keys(self):
        self.chat("s", [self.call("Bash", command="curl -H 'Authorization: Bearer %s' x; echo %s" % (TOKEN, KEY)), ("assistant", "done with " + KEY),
                        ("user", "no, again")])
        run = self.ready()
        self.tool("collect", run)
        got = self.tool("replay", run)
        self.assertEqual((got["call"], got["answer"], got["user"]), (1, 1, 1))
        self.assertIn("curl", self.seen(run))
        for secret in (KEY, TOKEN):
            self.assertNotIn(secret, self.seen(run))

    def test_a_key_at_the_start_of_a_line_or_behind_a_long_call_is_hidden(self):
        lines = ["glpat-" + "x1Y2" * 6, "AKIA" + "Q7RS" * 4, "sk-" + "ant-" + "b3C4" * 5, "pass=" + "hunter" + "22", TOKEN]
        self.chat("s", [("user", "write it")] + [self.call("Bash", command="cat > .env <<X\n%s\nX" % x) for x in lines]
                  + [self.call("Bash", command=(TOKEN + " ") * 95 + "x" * 70 + " https://me:" + "Qw3rty" * 8 + "@host/x")])
        run = self.ready()
        self.tool("collect", run)
        self.tool("replay", run)
        for secret in lines + ["hunter" + "22", "Qw3rty"]:
            self.assertNotIn(secret, self.seen(run))
        self.assertIn("cat > .env", self.seen(run))

    def test_an_address_next_to_a_password_leaves_it_hidden(self):
        self.chat("s", [("user", "password: hunter" + "22 see https://example.com/a and go on"),
                        ("user", "it printed one\\n" + "glpat-" + "x1Y2" * 6),
                        self.call("Bash", command="printf 'one\\n%s'" % ("AKIA" + "Q7RS" * 4))])
        run = self.ready()
        self.tool("collect", run)
        self.tool("replay", run)
        for secret in ("hunter" + "22", "glpat-" + "x1Y2" * 6, "AKIA" + "Q7RS" * 4):
            self.assertNotIn(secret, self.seen(run))
        self.assertIn("and go on", self.seen(run))

    def test_the_ledger_hides_keys_and_leaves_file_names(self):
        self.chat("c", [("user", "again")])
        run = self.ready()
        self.tool("collect", run)
        write(os.path.join(run, "model", "corrections-1.json"), json.dumps([{"id": "m1", "mistake": "used " + KEY, "quote": "again"}]))
        write(os.path.join(run, "model", "mistakes.json"), json.dumps([{"mistake": "used " + KEY, "form": "check", "why": "w", "installed": True,
                                                                       "cure": "hooks/token-check.py hooks/block_production_database_commands_v2.py " + TOKEN, "undo": "remove hooks/token-check.py, " + TOKEN + ".py " + KEY + ".py first_middle_last.jr@example.com:hunter" + "22"}]))
        self.tool("record", run)
        self.tool("count", run)
        book = read(os.path.join(self.state, "mistakes.json"))
        self.assertIn("remove hooks/token-check.py", book)
        self.assertIn("hooks/block_production_database_commands_v2.py", book)
        with open(os.path.join(run, "model", "corrections-count.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)[0]["cured"], datetime.date.today().isoformat())
        for text in (book, read(os.path.join(run, "model", "mistakes.json")), read(os.path.join(run, "model", "corrections-count.json"))):
            self.assertFalse(KEY in text or TOKEN in text or "hunter" + "22" in text)

    def test_the_chat_text_is_removed_at_the_end(self):
        self.chat("s", [("user", "ORDINARY-WORDS")])
        run = self.ready()
        self.tool("collect", run)
        self.tool("rows", run)
        self.assertIn("ORDINARY-WORDS", self.seen(run))
        self.tool("finish", run)
        self.assertNotIn("ORDINARY-WORDS", self.seen(run))


class Mistakes(Case):
    def test_count_drops_invented_quotes_and_counts_chats(self):
        for n in range(3):
            self.chat("chat%d" % n, [("user", "I already told you number %d" % n)])
        self.codex("0c0dex00-0000-0000-0000-000000000002", "again you asked twice")
        self.codex("0c0dex00-0000-0000-0000-000000000003", "a brief from an agent", source={"subagent": {}})
        run = self.ready()
        self.assertEqual(self.tool("collect", run)["messages"], 4)
        rows = [{"id": "m%d" % n, "mistake": "asked again", "quote": q, "cost": "low"}
                for n, q in ((1, "already told you"), (2, "already told you"), (3, "never said this"))]
        write(os.path.join(run, "model", "corrections-1.json"), json.dumps(rows))
        got = self.tool("count", run)
        self.assertEqual((got["corrections"], got["repeated"], got["dropped_false_quotes"]), (2, 1, ["m3"]))

    def test_a_pasted_correction_counts_and_a_scheduled_brief_does_not(self):
        said = "I have told you this many times: never touch the production database, always take the staging one, please."
        for n in range(3):
            self.chat("p%d" % n, [("user", "task %d" % n), ("user", said)])
            self.chat("b%d" % n, [("user", "Nightly brief: " + said)])
        got = self.tool("collect", self.ready())
        self.assertEqual((got["messages"], got["repeated_openings"]), (6, 3))

    def test_the_ledger_shows_a_mistake_that_came_back(self):
        self.chat("chat1", [("user", "I already told you")], days=0)
        run = self.ready()
        self.tool("collect", run)
        cure = {"mistake": "asked again", "form": "check", "why": "caught 6 of 8", "cure": "hooks/ask.py"}
        write(os.path.join(run, "model", "corrections-1.json"), json.dumps([{"id": "m1", "mistake": "asked again", "quote": "already"}]))
        write(os.path.join(run, "model", "mistakes.json"), json.dumps([cure]))
        self.tool("record", run)
        self.assertEqual([w["mistake"] for w in self.tool("count", run)["waiting"]], ["asked again"])
        write(os.path.join(run, "model", "mistakes.json"), json.dumps([dict(cure, installed=True)]))
        self.assertIn("undo", self.tool("record", run, code=2))
        write(os.path.join(run, "model", "mistakes.json"), json.dumps([dict(cure, installed=True, undo="remove the hook")]))
        self.tool("record", run)
        book = os.path.join(self.state, "mistakes.json")
        write(book, read(book).replace(datetime.date.today().isoformat(), "2020-01-01"))
        self.assertEqual(self.tool("count", run)["waiting"], [])
        with open(os.path.join(run, "model", "corrections-count.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)[0]["after_cure"], 1)
        write(os.path.join(run, "model", "mistakes.json"), json.dumps([dict(cure, installed=True, undo="remove the hook", repaired=True)]))
        self.tool("record", run)
        self.assertNotIn("2020-01-01", read(book))


class Order(Case):
    def setUp(self):
        super().setUp()
        self.chat("old", [("user", "hello"), self.call("Skill", skill="busy")], days=80)
        self.chat("new", [("user", "again"), self.call("Skill", skill="tools:busy")])
        self.idle, self.busy = self.skill("idle"), self.skill("busy")
        self.skill("fresh", days=1)
        self.memory = os.path.join(self.claude, "projects", "p", "memory")
        self.index = write(os.path.join(self.memory, "MEMORY.md"), "# Memory\n- [One](one.md): a\n- [Two](two.md): b\n- [Gone](gone.md): c\n")
        write(os.path.join(self.memory, "one.md"), "same text\n")
        self.two = write(os.path.join(self.memory, "two.md"), "same text\n")
        self.doc = write(os.path.join(self.work, "guide.md"), "old\n")

    def plan(self, *findings):
        run = self.ready()
        self.tool("collect", run)
        if findings:
            write(os.path.join(run, "model", "findings.json"), json.dumps(findings))
        self.info = self.tool("rows", run)
        with open(os.path.join(run, "rows.json"), encoding="utf-8") as f:
            self.rows = dict((r["title"], r) for r in json.load(f)["rows"])
        return run

    def test_the_first_look_changes_nothing_and_says_what_would_change(self):
        before = self.tree()
        run = self.plan({"path": self.doc, "text": "out of date", "do": "edit", "change": "say new"})
        self.assertEqual(self.tree(), before)
        self.assertNotIn("busy", self.rows)
        self.assertNotIn("fresh", self.rows)
        plan = read(os.path.join(run, "plan.md"))
        for r in self.rows.values():
            if r["action"]:
                self.assertIn("- **%s** %s" % (r["id"], r["title"]), plan)
        self.assertEqual(plan.count("  - Undo: "), len([r for r in self.rows.values() if r["action"]]))
        self.assertIn(self.idle, plan)
        self.assertIn("nothing was agreed", self.tool("apply", run, code=2))
        self.assertIn("not allowed", self.tool("apply", run, "--auto", code=2))
        self.assertIn("first run only shows", self.tool("setup", "--auto", "on", code=2))
        self.assertEqual(self.tree(), before)

    def test_only_the_agreed_rows_change_and_rollback_restores_every_byte(self):
        before = self.tree()
        run = self.plan({"path": self.doc, "text": "out of date", "do": "edit", "change": "say new"},
                        {"path": self.busy, "text": "starts by accident", "do": "skill_manual"})
        got = self.tool("apply", run, "--yes", self.rows["idle"]["id"])
        self.assertFalse(os.path.exists(self.idle))
        self.assertEqual(dict((k, v) for k, v in self.tree().items()), dict((k, v) for k, v in before.items() if not k.startswith(self.idle + os.sep)))
        got = self.tool("apply", run, "--yes", ",".join(r["id"] for r in self.rows.values() if r["action"]))
        self.assertEqual([a["path"] for a in got["for_the_agent"]], [self.doc])
        write(self.doc, "new\n")
        made = os.path.join(self.work, "check.py")
        self.tool("keep", run, made)
        write(made, "print()\n")
        self.assertEqual(read(self.index), "# Memory\n- [One](one.md): a\n")
        self.assertFalse(os.path.exists(self.two))
        self.assertIn("disable-model-invocation: true", read(os.path.join(self.busy, "SKILL.md")))
        got = self.tool("rollback", run)
        self.assertEqual(self.tree(), before)
        self.assertEqual(len(got["state_before_rollback"]), 4)  # the work done since is still there
        self.assertEqual(self.tool("rollback", run)["undone"], [])

    def test_a_yes_does_not_hold_for_something_that_changed(self):
        run = self.plan()
        write(os.path.join(self.idle, "SKILL.md"), "---\nname: idle\n---\nnew work\n")
        got = self.tool("apply", run, "--yes", self.rows["idle"]["id"])
        self.assertIn("changed after the plan", list(got["results"].values())[0])
        self.assertTrue(os.path.exists(self.idle))

    def test_a_number_never_moves_to_another_object(self):
        self.skill("zeta")
        run = self.plan()
        first, second = self.rows["idle"]["id"], self.rows["zeta"]["id"]
        self.tool("apply", run, "--yes", first)
        self.tool("rows", run)
        self.assertIn('"id": "%s"' % second, read(os.path.join(run, "rows.json")))
        self.assertIn("last plan", self.tool("apply", run, "--yes", first, code=2))
        self.assertTrue(os.path.exists(os.path.join(self.claude, "skills", "zeta")))
        self.assertEqual(self.tool("finish", run)["applied"], [first])

    def test_a_new_yes_works_after_an_undo(self):
        run = self.plan()
        row = self.rows["idle"]["id"]
        for _ in range(2):
            self.tool("apply", run, "--yes", row)
            self.assertFalse(os.path.exists(self.idle))
            self.assertTrue(self.tool("runs")[0]["can_undo"])
            self.assertEqual(self.tool("rollback", run)["rows"], [row])
            self.assertTrue(os.path.exists(self.idle))
        self.assertEqual(self.tool("rollback", run)["note"], "already undone")

    def test_a_run_without_file_changes_can_be_undone_too(self):
        first = self.plan()
        self.tool("apply", first, "--yes", self.rows["idle"]["id"])
        self.tool("finish", first)
        run = self.ready()
        self.tool("collect", run)
        write(os.path.join(run, "raw", "app-sessions.json"), json.dumps([{"sessionId": "s1", "title": "Old", "lastActivityAt": ago(60), "isArchived": False}]))
        self.tool("rows", run)
        with open(os.path.join(run, "rows.json"), encoding="utf-8") as f:
            row = [r["id"] for r in json.load(f)["rows"] if r["key"] == "chats:idle"][0]
        self.tool("apply", run, "--yes", row)
        cure = {"mistake": "asked again", "form": "check", "why": "w", "cure": "c", "installed": True, "undo": "remove the hook"}
        write(os.path.join(run, "model", "mistakes.json"), json.dumps([cure]))
        self.tool("record", run)
        self.tool("finish", run, "--done", row)
        newest = self.tool("runs")[0]
        self.assertEqual((newest["run"], newest["can_undo"]), (run, True))
        todo = self.tool("rollback", run)["for_the_agent"]
        self.assertEqual((todo["app"][0]["ids"], todo["cures"][0]["undo"]), (["s1"], "remove the hook"))
        self.assertFalse(os.path.exists(self.idle))
        write(os.path.join(run, "model", "mistakes.json"), json.dumps([{"mistake": "asked again", "removed": True}]))
        self.tool("record", run)
        self.assertFalse(self.tool("runs")[0]["can_undo"])
        self.assertIn("start a new run", self.tool("rows", run, code=2))

    def test_linked_files_stay_links_and_come_back(self):
        real = write(os.path.join(self.home, "dotfiles", "MEMORY.md"), read(self.index))
        os.remove(self.index)
        try:
            os.symlink(real, self.index)
        except OSError:
            self.skipTest("no links here")
        before = self.tree()
        run = self.plan()
        self.tool("apply", run, "--yes", self.rows["two.md"]["id"])
        self.assertTrue(os.path.islink(self.index))
        self.assertNotIn("two.md", read(real))
        self.tool("rollback", run)
        self.assertEqual(self.tree(), before)

    def test_a_live_line_is_not_called_dead(self):
        write(os.path.join(self.memory, "my note.md"), "x")
        write(os.path.join(self.home, "notes", "y.md"), "y")
        write(self.index, "- [One](one.md)\n- [Two](two.md)\n- [a](my%20note.md)\n- [b](~/notes/y.md)\n- [lawyer](gone.md): divorce\n")
        self.ready("--private-word", "divorce")
        run = self.plan()
        self.assertFalse([r for r in self.rows.values() if r["key"].startswith(("index:", "unlisted:"))])
        self.assertNotIn("divorce", read(os.path.join(run, "plan.md")))

    def test_auto_does_only_the_undoable_rows(self):
        run = self.plan()
        self.tool("finish", run)
        self.tool("setup", "--auto", "on")
        run = self.plan()
        self.tool("apply", run, "--auto")
        self.assertTrue(os.path.exists(self.idle))
        self.assertFalse(os.path.exists(self.two))

    def test_auto_leaves_what_the_agent_judged_to_the_user(self):
        self.tool("finish", self.plan())
        self.tool("setup", "--auto", "on")
        one = write(os.path.join(self.memory, "three.md"), "the only one\n")
        run = self.plan({"path": one, "text": "looks old", "do": "note_move"}, {"path": self.two, "text": "keep it", "do": "note_move"})
        self.tool("apply", run, "--auto")
        self.assertTrue(os.path.exists(one) and os.path.exists(self.two))
        self.assertNotIn("gone.md", read(self.index))

    def test_a_link_into_the_zone_is_neither_read_nor_changed(self):
        index, head = os.path.join(self.diary, "MEMORY.md"), os.path.join(self.diary, "SKILL.md")
        write(index, "- [Two](two.md): HIDDEN-THOUGHT\n")
        write(head, "---\nname: HIDDEN-THOUGHT\ndescription: x\n---\n")
        os.remove(self.index)
        folder = self.skill("outer")
        os.remove(os.path.join(folder, "SKILL.md"))
        try:
            os.symlink(index, self.index)
            os.symlink(head, os.path.join(folder, "SKILL.md"))
            old = datetime.datetime.now().timestamp() - 90 * 86400
            for path in (head, folder):
                os.utime(path, (old, old))
        except OSError:
            self.skipTest("no links here")
        before = read(index), read(head)
        run = self.plan()
        self.assertNotIn("HIDDEN-THOUGHT", self.seen(run))
        self.assertNotIn("outer", self.rows)
        for row in self.rows.values():
            if row["title"] in ("one.md", "two.md"):
                self.tool("apply", run, "--yes", row["id"])
        self.assertEqual((read(index), read(head)), before)
        self.assertNotIn("HIDDEN-THOUGHT", self.seen(run))

    def test_a_row_the_user_left_does_not_come_back(self):
        run = self.plan()
        self.tool("finish", run, "--left", self.rows["idle"]["id"])
        self.plan()
        self.assertNotIn("idle", self.rows)
        self.assertIn("two.md", self.rows)

    def test_a_linked_skill_and_one_a_task_names_stay(self):
        real = self.skill("linked", root=os.path.join(self.home, "elsewhere"))
        os.symlink(real, os.path.join(self.claude, "skills", "linked"))
        self.skill("nightly")
        write(os.path.join(self.claude, "scheduled-tasks", "t", "SKILL.md"), "Run /nightly")
        self.plan()
        self.assertNotIn("linked", self.rows)
        self.assertNotIn("nightly", self.rows)

    def test_a_finding_cannot_point_outside_the_allowed_folders(self):
        run = self.ready()
        self.tool("collect", run)
        for path, do in ((self.work, "skill_move"), (self.doc, "note_move"), (self.claude, "skill_move"), (self.doc, "delete")):
            write(os.path.join(run, "model", "findings.json"), json.dumps([{"path": path, "text": "t", "do": do}]))
            self.tool("rows", run, code=2)
        self.assertIn("not a run folder", self.tool("rollback", self.work, code=2))

    def test_short_journals_are_no_proof_that_a_skill_is_idle(self):
        os.remove(os.path.join(self.claude, "projects", "".join(c if c.isascii() and c.isalnum() else "-" for c in self.work), "old.jsonl"))
        self.plan()
        self.codex("0c0dex00-0000-0000-0000-000000000005", "hello", days=90)  # Codex's history proves nothing about Claude Code
        self.plan()
        self.assertNotIn("idle", self.rows)
        self.assertTrue(any("Idle skills were not judged" in x for x in self.info["not_checked"]))


class Integrations(Case):
    def test_without_the_app_the_rest_works_and_the_gap_is_named(self):
        run = self.ready("--no-private")
        self.assertEqual(self.tool("collect", run)["checked"], 0)
        got = self.tool("rows", run)
        for part in ("chats", "tasks", "Connectors"):
            self.assertTrue(any(part in x for x in got["not_checked"]), part)
        self.assertIn("## Not checked", read(os.path.join(run, "plan.md")))

    def test_the_lists_of_the_app_become_rows(self):
        self.chat("old", [("user", "x")], days=80)
        run = self.ready("--private-word", "diary")
        self.tool("collect", run)
        chat = {"sessionId": "s1", "title": "Old chat", "lastActivityAt": ago(60), "isArchived": False}
        write(os.path.join(run, "raw", "app-sessions.json"), json.dumps([
            chat, dict(chat, sessionId="s2", pinned=True), dict(chat, sessionId="s3", title="My Diary"), dict(chat, sessionId="s4", lastActivityAt=ago(1))]))
        write(os.path.join(run, "raw", "app-scheduled.json"), json.dumps([{"taskId": "once", "enabled": True, "fireAt": ago(9)}]))
        write(os.path.join(run, "raw", "app-connectors.json"), json.dumps({"servers": [{"id": "c1", "name": "Mail", "kind": "connector", "status": "needs_auth"}]}))
        self.tool("rows", run)
        with open(os.path.join(run, "rows.json"), encoding="utf-8") as f:
            rows = dict((r["key"], r) for r in json.load(f)["rows"])
        self.assertEqual(rows["chats:idle"]["action"]["ids"], ["s1"])
        self.assertEqual((rows["task:once"]["needs_yes"], rows["connector:c1"]["needs_yes"]), (True, True))

    def test_the_plan_names_every_chat_and_no_dropped_one(self):
        self.chat("22222222-bbbb", [("user", "x")], extra=[{"type": "custom-title", "customTitle": "Smith matter"}])
        run = self.ready()
        self.tool("collect", run)
        self.tool("drop", run, "22222222-bbbb")
        self.tool("collect", run)
        write(os.path.join(run, "raw", "app-sessions.json"), json.dumps([
            {"sessionId": "s%d" % n, "title": "Chat %d." % n if n else "Smith matter", "lastActivityAt": ago(60), "isArchived": False} for n in range(41)]))
        self.tool("rows", run)
        plan = read(os.path.join(run, "plan.md"))
        self.assertNotIn("Smith", plan)
        self.assertTrue(all("Chat %d." % n in plan for n in range(1, 41)))

    def test_a_chat_dropped_later_leaves_the_plans_that_name_it(self):
        self.chat("22222222-bbbb", [("user", "x")], extra=[{"type": "custom-title", "customTitle": "Smith matter"}])
        first, second = self.ready(), self.tool("start")["run"]
        for run in (first, second):
            self.tool("collect", run)
        write(os.path.join(first, "raw", "app-sessions.json"), json.dumps([
            {"sessionId": "s1", "title": "Smith matter", "lastActivityAt": ago(60), "isArchived": False}]))
        self.tool("rows", first)
        self.chat("22222222-bbbb", [("user", "x")], extra=[{"type": "custom-title", "customTitle": "New name"}])
        self.tool("collect", second)
        self.assertIn("Smith", read(os.path.join(first, "plan.md")))
        self.tool("drop", second, "22222222-bbbb")
        self.assertNotIn("Smith", self.seen(first) + self.seen(second))
        self.assertIn("no such row", self.tool("apply", first, "--yes", "r1", code=2))

    def test_a_changed_answer_of_the_app_stops_with_a_reason(self):
        run = self.ready("--no-private")
        self.tool("collect", run)
        write(os.path.join(run, "raw", "app-sessions.json"), json.dumps([{"id": "s1"}]))
        self.assertIn("leave this part out", self.tool("rows", run, code=2))


if __name__ == "__main__":
    unittest.main()
