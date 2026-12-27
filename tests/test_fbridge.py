#!/usr/bin/env python3
"""Unit and fixture tests for fbridge (stdlib only, zero Freebuff usage)."""
from __future__ import annotations

import argparse
from contextlib import redirect_stderr, redirect_stdout
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
FIX = Path(__file__).resolve().parent / "fixtures"


def load_fbridge():
    loader = importlib.machinery.SourceFileLoader("fbridge_mod", str(REPO / "fbridge"))
    spec = importlib.util.spec_from_loader("fbridge_mod", loader)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["fbridge_mod"] = mod
    loader.exec_module(mod)
    return mod


fb = load_fbridge()


def read_fix(name: str) -> str:
    return (FIX / name).read_text(encoding="utf-8")


class FakeClock:
    def __init__(self, start: float = 1000.0):
        self.now = start

    def time(self) -> float:
        return self.now

    def sleep(self, secs: float) -> None:
        self.now += secs


class StateOfTests(unittest.TestCase):
    def test_fixtures(self):
        self.assertEqual(fb.state_of(""), "empty")
        self.assertEqual(fb.state_of("   \n\n  "), "empty")
        self.assertEqual(fb.state_of(read_fix("working_simple.txt")), "working")
        self.assertEqual(fb.state_of(read_fix("working_with_ad.txt")), "working")
        self.assertEqual(fb.state_of(read_fix("working_scrolled_collapsed_prompt.txt")), "working")
        self.assertEqual(fb.state_of(read_fix("picker.txt")), "picker")
        self.assertEqual(fb.state_of(read_fix("idle_simple.txt")), "idle")
        self.assertEqual(fb.state_of(read_fix("idle_multiline_prompt.txt")), "idle")
        self.assertEqual(fb.state_of(read_fix("idle_reply_with_box.txt")), "idle")
        self.assertEqual(fb.state_of(read_fix("idle_scrolled_off.txt")), "idle")
        self.assertEqual(fb.state_of(read_fix("exited.txt")), "exited")
        self.assertEqual(fb.state_of("Pane is dead (status 0, Sun Dec 27)"), "exited")
        self.assertEqual(fb.state_of("just some loading text"), "unknown")


class ScrapingAndProgressTests(unittest.TestCase):
    def test_h1_scrolled_off_not_located(self):
        located, reply, _ = fb.locate_reply(read_fix("idle_scrolled_off.txt"))
        self.assertFalse(located)
        self.assertEqual(reply, [])

    def test_h3_multiline_prompt_does_not_leak(self):
        located, reply, _ = fb.locate_reply(read_fix("idle_multiline_prompt.txt"))
        self.assertTrue(located)
        joined = "\n".join(l.strip() for l in reply)
        self.assertNotIn("Second paragraph", joined)
        self.assertNotIn("Third paragraph", joined)
        self.assertEqual(joined, "Here is the actual answer.\nSecond line of the answer.")

    def test_h3_collapsed_prompt_box_does_not_leak(self):
        located, reply, _ = fb.locate_reply(read_fix("idle_collapsed_prompt.txt"))
        self.assertTrue(located)
        joined = "\n".join(l.strip() for l in reply)
        self.assertEqual(joined, "Found 0 issues in src/api.")

    def test_h4_reply_containing_box_is_not_truncated(self):
        located, reply, _ = fb.locate_reply(read_fix("idle_reply_with_box.txt"))
        self.assertTrue(located)
        text = "\n".join(reply)
        self.assertIn("╭─────────╮", text)
        self.assertIn("hello", text)
        self.assertIn("That box says hello.", text)
        self.assertNotIn("Example Sponsor Tool", text)

    def test_l7_strip_ad_removes_real_1_space_ad_and_keeps_reply_boxes(self):
        with_ad = read_fix("working_with_ad.txt")
        stripped = fb.strip_ad(with_ad)
        self.assertNotIn("CI jobs start in seconds", stripped)
        self.assertIn("sleep 30", stripped)

        with_box = read_fix("idle_reply_with_box.txt")
        stripped_box = fb.strip_ad(with_box)
        self.assertNotIn("Example Sponsor Tool", stripped_box)
        self.assertIn("╭─────────╮", stripped_box)
        self.assertIn("hello", stripped_box)

    def test_l7_progress_hash_ignores_working_timer_and_ads_but_keeps_content_durations(self):
        h1 = fb.progress_hash("result: wait 5s before retry")
        h2 = fb.progress_hash("result: wait 99s before retry")
        self.assertNotEqual(h1, h2)

        s1 = read_fix("working_simple.txt")
        s2 = s1.replace("17s  ■ Esc", "58s  ■ Esc")
        self.assertEqual(fb.progress_hash(s1), fb.progress_hash(s2))

        ad1 = read_fix("working_with_ad.txt")
        ad2 = ad1.replace("CI jobs start in seconds", "Another ad headline here")
        self.assertEqual(fb.progress_hash(ad1), fb.progress_hash(ad2))


class LimitHitTests(unittest.TestCase):
    def test_limit_match_pure_no_snapshot_side_effect(self):
        with tempfile.TemporaryDirectory() as td, mock.patch.object(fb, "STATE_DIR", Path(td)):
            self.assertTrue(fb.limit_hit(read_fix("idle_limit_notice.txt")))
            self.assertFalse((Path(td) / "snapshots").exists())

    def test_limit_not_triggered_while_working_or_in_prompt_or_ad(self):
        self.assertFalse(fb.limit_hit(read_fix("working_scrolled_collapsed_prompt.txt")))
        self.assertFalse(fb.limit_hit(read_fix("idle_simple.txt")))
        # Prompt itself mentions "daily usage limit" — must not false-positive!
        prompt_mentions_limit = (
            "   [12:19 AM]\n"
            "   Please check our daily usage limit handler and rate_limit.py ⎘\n\n"
            "  Checked both files; no bugs found.\n\n"
            "  ⎘ • 2.0s\n"
            "╭───╮\n│  ▍Enter a coding task or / for commands │\n╰───╯\n"
        )
        self.assertFalse(fb.limit_hit(prompt_mentions_limit))
        # Ad box mentions "free hours limit" — must not false-positive!
        ad_mentions_limit = (
            "   [12:19 AM]\n"
            "   hi ⎘\n\n"
            "  hello\n\n"
            " ╭──────────────────────────────────────────────╮\n"
            " │ Never hit a free daily usage limit again  Ad │\n"
            " ╰──────────────────────────────────────────────╯\n"
            "╭───╮\n│  ▍Enter a coding task or / for commands │\n╰───╯\n"
        )
        self.assertFalse(fb.limit_hit(ad_mentions_limit))


class PromptAcceptedTests(unittest.TestCase):
    def test_h2_accepted_when_old_timestamp_scrolls_off(self):
        before = (
            "  [12:00 AM]\n  old1 ⎘\n  a1\n"
            "  [12:01 AM]\n  old2 ⎘\n  a2\n"
            "╭───╮\n│  ▍Enter a coding task or / for commands │\n╰───╯"
        )
        after_working = (
            "  [12:01 AM]\n  old2 ⎘\n  a2\n"
            "  [12:02 AM]\n  new prompt ⎘\n"
            " working... 2s\n"
            "╭───╮\n│  ▍Add to the current task (/ for commands) │\n╰───╯"
        )
        after_idle = (
            "  [12:01 AM]\n  old2 ⎘\n  a2\n"
            "  [12:02 AM]\n  new prompt ⎘\n\n  done!\n\n  ⎘ • 1.0s\n"
            "╭───╮\n│  ▍Enter a coding task or / for commands │\n╰───╯"
        )
        clock = FakeClock()
        screens = iter([after_working, after_idle, after_idle])
        last_screen = after_idle

        def next_screen(_sess):
            nonlocal last_screen
            try:
                last_screen = next(screens)
            except StopIteration:
                pass
            return last_screen

        with mock.patch.object(fb, "alive", return_value=True), \
             mock.patch.object(fb, "pane_dead", return_value=False), \
             mock.patch.object(fb, "screen", side_effect=next_screen), \
             mock.patch.object(fb, "tmux"), \
             mock.patch.object(fb.time, "time", side_effect=clock.time), \
             mock.patch.object(fb.time, "sleep", side_effect=clock.sleep):
            run = fb.Run(argparse.Namespace(stuck_after=90, timeout=60, verbose=False))
            st, txt = fb.wait_done("fbr-test", run, fb.TS_RE.findall(before), fb.body_above_input(before))
        self.assertEqual(st, "ok")
        self.assertEqual(run.enters, 0)
        self.assertIn("done!", txt)

    def test_not_accepted_when_text_still_in_input_box(self):
        before = (
            "  [12:00 AM]\n  old ⎘\n  a1\n"
            "╭───╮\n│  ▍Enter a coding task or / for commands │\n╰───╯"
        )
        still_typing = (
            "  [12:00 AM]\n  old ⎘\n  a1\n"
            "╭───╮\n│  ▍new unsent prompt │\n╰───╯"
        )
        self.assertFalse(fb.prompt_accepted(still_typing, fb.TS_RE.findall(before), fb.body_above_input(before)))


class IsolationAndWarningsTests(unittest.TestCase):
    def test_m2_home_and_root_redirect_always_warn(self):
        with tempfile.TemporaryDirectory() as td, mock.patch.object(fb, "STATE_DIR", Path(td)):
            err = io.StringIO()
            warnings = []
            with redirect_stderr(err):
                wd = fb.work_dir("/", warnings=warnings)
            self.assertEqual(wd, os.path.realpath(Path(td) / "workspace"))
            self.assertIn("folder picker", err.getvalue())
            self.assertEqual(len(warnings), 1)

    def test_h6_secret_file_detection(self):
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / ".env").write_text("SECRET=1")
            (Path(td) / ".env.example").write_text("SECRET=example")
            (Path(td) / "prod.key").write_text("key")
            (Path(td) / "README.md").write_text("hi")
            found = fb.find_secret_files(td)
            self.assertIn(".env", found)
            self.assertIn("prod.key", found)
            self.assertNotIn(".env.example", found)
            self.assertNotIn("README.md", found)

    def test_h6_isolated_copy_excludes_untracked_secrets(self):
        with tempfile.TemporaryDirectory() as td:
            subprocess.run(["git", "init", "-q", td], check=True)
            subprocess.run(["git", "-C", td, "config", "user.email", "test@example.com"], check=True)
            subprocess.run(["git", "-C", td, "config", "user.name", "Test"], check=True)
            (Path(td) / "app.py").write_text("print('hi')\n")
            subprocess.run(["git", "-C", td, "add", "app.py"], check=True)
            subprocess.run(["git", "-C", td, "commit", "-q", "-m", "init"], check=True)
            # Untracked secret file in working tree:
            (Path(td) / ".env").write_text("API_KEY=supersecret\n")

            iso_root, iso_work = fb.create_isolated_copy(td)
            try:
                self.assertTrue((Path(iso_work) / "app.py").is_file())
                self.assertFalse((Path(iso_work) / ".env").exists())
                mode = stat.S_IMODE(os.stat(iso_root).st_mode)
                self.assertEqual(mode, 0o700)
            finally:
                fb.cleanup_isolated_dir(iso_root)
            self.assertFalse(Path(iso_root).exists())


class SessionManagementTests(unittest.TestCase):
    def test_m1_resolve_named_session_across_dirs_and_ambiguity(self):
        s1 = fb.SessionInfo("fbr-work-aaaaaa", "/proj1", "work", "/proj1", False, None, "")
        s2 = fb.SessionInfo("fbr-work-bbbbbb", "/proj2", "work", "/proj2", False, None, "")
        with mock.patch.object(fb, "all_session_info", return_value=[s1]):
            self.assertEqual(fb.resolve_named_session("work", None, "/tmp"), "fbr-work-aaaaaa")
        with mock.patch.object(fb, "all_session_info", return_value=[s1, s2]):
            # From /tmp (neither proj1 nor proj2), must die as ambiguous.
            err = io.StringIO()
            with redirect_stderr(err), self.assertRaises(SystemExit) as cm:
                fb.resolve_named_session("work", None, "/tmp")
            self.assertEqual(cm.exception.code, 1)
            self.assertIn("multiple sessions", err.getvalue())

    def test_m4_session_lock_blocks_second_holder(self):
        with tempfile.TemporaryDirectory() as td, mock.patch.object(fb, "STATE_DIR", Path(td)):
            l1 = fb.SessionLock("fbr-work-123456")
            l2 = fb.SessionLock("fbr-work-123456")
            self.assertTrue(l1.acquire())
            self.assertFalse(l2.acquire())
            l1.release()
            self.assertTrue(l2.acquire())
            l2.release()

    def test_m8_reap_orphans_only_reaps_dead_ephemeral_sessions(self):
        dead_eph = fb.SessionInfo("fbr-e99999-111111", "/tmp", "e99999", "/tmp", True, 999999, "")
        live_eph = fb.SessionInfo("fbr-e88888-222222", "/tmp", "e88888", "/tmp", True, 888888, "")
        named = fb.SessionInfo("fbr-work-333333", "/tmp", "work", "/tmp", False, 999999, "")
        legacy = fb.SessionInfo("fbr-e77777-444444", "/tmp", "e77777", "/tmp", False, None, "")
        closed = []
        with tempfile.TemporaryDirectory() as td, \
             mock.patch.object(fb, "STATE_DIR", Path(td)), \
             mock.patch.object(fb, "all_session_info", return_value=[dead_eph, live_eph, named, legacy]), \
             mock.patch.object(fb, "pid_alive", side_effect=lambda p: p == 888888), \
             mock.patch.object(fb, "close", side_effect=closed.append):
            reaped = fb.reap_orphans()
        self.assertEqual(reaped, ["fbr-e99999-111111"])
        self.assertEqual(closed, ["fbr-e99999-111111"])

    def test_m7_close_interrupts_working_before_end_session(self):
        sent = []
        screens = iter([
            read_fix("working_simple.txt"),  # initial check: working
            read_fix("idle_simple.txt"),     # after Escape: idle
            "Ending session...\n",           # after /end-session: confirmed
        ])
        last = "Ending session...\n"

        def next_scr(_sess):
            nonlocal last
            try:
                last = next(screens)
            except StopIteration:
                pass
            return last

        def fake_tmux(*args):
            sent.append(args)
            return subprocess.CompletedProcess(["tmux", *args], 0, "", "")

        with mock.patch.object(fb, "alive", return_value=True), \
             mock.patch.object(fb, "pane_dead", return_value=False), \
             mock.patch.object(fb, "session_option", return_value=""), \
             mock.patch.object(fb, "screen", side_effect=next_scr), \
             mock.patch.object(fb, "tmux", side_effect=fake_tmux), \
             mock.patch.object(fb.time, "sleep"):
            fb.close("fbr-work-123456")

        # Verify exact targeting (L1) and sequence: Escape -> C-u -> /end-session -> Enter -> kill-session
        cmd_strs = [" ".join(a) for a in sent]
        self.assertTrue(any("send-keys -t =fbr-work-123456: Escape" in c for c in cmd_strs))
        self.assertTrue(any("send-keys -t =fbr-work-123456: -l /end-session" in c for c in cmd_strs))
        self.assertTrue(any("kill-session -t =fbr-work-123456" in c for c in cmd_strs))
        esc_idx = next(i for i, c in enumerate(cmd_strs) if "Escape" in c)
        end_idx = next(i for i, c in enumerate(cmd_strs) if "/end-session" in c)
        self.assertLess(esc_idx, end_idx)


class CmdAskBehaviorTests(unittest.TestCase):
    def _base_args(self, d: str, **overrides) -> argparse.Namespace:
        defaults = dict(
            name=None, dir=d, session=None, prompt="hello",
            timeout=60.0, stuck_after=90.0, max_restarts=0,
            isolated=False, reply_file=None, no_reply_file=False,
            interrupt=False, new=False, close=False, json=True, verbose=False,
        )
        defaults.update(overrides)
        return argparse.Namespace(**defaults)

    def test_h5_file_based_reply_overrides_scrolled_screen_and_cleans_up(self):
        with tempfile.TemporaryDirectory() as td, mock.patch.object(fb, "STATE_DIR", Path(td)):
            work = Path(td) / "proj"
            work.mkdir()
            scrolled = read_fix("idle_scrolled_off.txt")

            def fake_type_text(_sess, text):
                # Extract the reply filename from the wrapped prompt and write clean Markdown there.
                import re
                m = re.search(r"`(\.fbridge-reply-[^`]+)`", text)
                self.assertIsNotNone(m)
                (work / m.group(1)).write_text("# Clean Answer\n\n- item 1\n", encoding="utf-8")

            out = io.StringIO()
            with mock.patch.object(fb, "need_tools", return_value="/usr/bin/freebuff"), \
                 mock.patch.object(fb, "reap_orphans"), \
                 mock.patch.object(fb, "alive", side_effect=[False, False, True, True]), \
                 mock.patch.object(fb, "pane_dead", return_value=False), \
                 mock.patch.object(fb, "spawn"), \
                 mock.patch.object(fb, "wait_ready", return_value="ok"), \
                 mock.patch.object(fb, "screen", return_value=scrolled), \
                 mock.patch.object(fb, "type_text", side_effect=fake_type_text), \
                 mock.patch.object(fb, "wait_done", return_value=("ok", scrolled)), \
                 mock.patch.object(fb, "close"), \
                 redirect_stdout(out):
                code = fb.cmd_ask(self._base_args(str(work)))

            self.assertEqual(code, 0)
            data = json.loads(out.getvalue())
            self.assertEqual(data["status"], "ok")
            self.assertEqual(data["reply_source"], "file")
            self.assertEqual(data["reply"], "# Clean Answer\n\n- item 1")
            # Auto reply file must be deleted after reading.
            self.assertEqual(list(work.glob(".fbridge-reply-*")), [])

    def test_h1_scrolled_off_without_reply_file_never_returns_ok(self):
        with tempfile.TemporaryDirectory() as td, mock.patch.object(fb, "STATE_DIR", Path(td)):
            work = Path(td) / "proj"
            work.mkdir()
            scrolled = read_fix("idle_scrolled_off.txt")
            out = io.StringIO()
            with mock.patch.object(fb, "need_tools", return_value="/usr/bin/freebuff"), \
                 mock.patch.object(fb, "reap_orphans"), \
                 mock.patch.object(fb, "alive", return_value=False), \
                 mock.patch.object(fb, "pane_dead", return_value=False), \
                 mock.patch.object(fb, "spawn"), \
                 mock.patch.object(fb, "wait_ready", return_value="ok"), \
                 mock.patch.object(fb, "screen", return_value=scrolled), \
                 mock.patch.object(fb, "type_text"), \
                 mock.patch.object(fb, "wait_done", return_value=("ok", scrolled)), \
                 mock.patch.object(fb, "close"), \
                 redirect_stdout(out):
                code = fb.cmd_ask(self._base_args(str(work), no_reply_file=True))

            self.assertEqual(code, fb.EXIT_CODES["no_reply"])
            data = json.loads(out.getvalue())
            self.assertEqual(data["status"], "no_reply")
            self.assertEqual(data["reply"], "")

    def test_m3_busy_named_session_fails_fast_and_timeout_returns_partial(self):
        with tempfile.TemporaryDirectory() as td, mock.patch.object(fb, "STATE_DIR", Path(td)):
            work = Path(td) / "proj"
            work.mkdir()
            out = io.StringIO()
            with mock.patch.object(fb, "need_tools", return_value="/usr/bin/freebuff"), \
                 mock.patch.object(fb, "reap_orphans"), \
                 mock.patch.object(fb, "resolve_named_session", return_value="fbr-work-123456"), \
                 mock.patch.object(fb, "session_option", return_value=str(work)), \
                 mock.patch.object(fb, "alive", return_value=True), \
                 mock.patch.object(fb, "pane_dead", return_value=False), \
                 mock.patch.object(fb, "screen", return_value=read_fix("working_simple.txt")), \
                 redirect_stdout(out):
                code = fb.cmd_ask(self._base_args(str(work), name="work"))

            self.assertEqual(code, fb.EXIT_CODES["busy"])
            self.assertEqual(json.loads(out.getvalue())["status"], "busy")

            # Timeout returns partial output instead of discarding it.
            out2 = io.StringIO()
            with mock.patch.object(fb, "need_tools", return_value="/usr/bin/freebuff"), \
                 mock.patch.object(fb, "reap_orphans"), \
                 mock.patch.object(fb, "alive", return_value=False), \
                 mock.patch.object(fb, "pane_dead", return_value=False), \
                 mock.patch.object(fb, "spawn"), \
                 mock.patch.object(fb, "wait_ready", return_value="ok"), \
                 mock.patch.object(fb, "screen", return_value=read_fix("idle_simple.txt")), \
                 mock.patch.object(fb, "type_text"), \
                 mock.patch.object(fb, "wait_done", return_value=("timeout", read_fix("working_simple.txt"))), \
                 mock.patch.object(fb, "close"), \
                 redirect_stdout(out2):
                code2 = fb.cmd_ask(self._base_args(str(work), no_reply_file=True))
            self.assertEqual(code2, fb.EXIT_CODES["timeout"])
            d2 = json.loads(out2.getvalue())
            self.assertEqual(d2["status"], "timeout")
            self.assertTrue(d2["partial"])
            self.assertIn("sleep 45", d2["reply"])

    def test_m5_limit_never_auto_restarts_even_with_max_restarts(self):
        with tempfile.TemporaryDirectory() as td, mock.patch.object(fb, "STATE_DIR", Path(td)):
            work = Path(td) / "proj"
            work.mkdir()
            spawns = []
            out = io.StringIO()
            with mock.patch.object(fb, "need_tools", return_value="/usr/bin/freebuff"), \
                 mock.patch.object(fb, "reap_orphans"), \
                 mock.patch.object(fb, "alive", return_value=False), \
                 mock.patch.object(fb, "pane_dead", return_value=False), \
                 mock.patch.object(fb, "spawn", side_effect=lambda *a, **kw: spawns.append(a)), \
                 mock.patch.object(fb, "wait_ready", return_value="ok"), \
                 mock.patch.object(fb, "screen", return_value=read_fix("idle_simple.txt")), \
                 mock.patch.object(fb, "type_text"), \
                 mock.patch.object(fb, "wait_done", return_value=("limit", read_fix("idle_limit_notice.txt"))), \
                 mock.patch.object(fb, "close"), \
                 redirect_stdout(out):
                code = fb.cmd_ask(self._base_args(str(work), max_restarts=3, no_reply_file=True))
            self.assertEqual(code, fb.EXIT_CODES["limit"])
            self.assertEqual(len(spawns), 1)
            self.assertEqual(json.loads(out.getvalue())["restarts"], 0)

    def test_stale_user_reply_file_is_ignored_if_unmodified(self):
        with tempfile.TemporaryDirectory() as td, mock.patch.object(fb, "STATE_DIR", Path(td)):
            work = Path(td) / "proj"
            work.mkdir()
            rf = work / "out.md"
            rf.write_text("stale reply from yesterday\n", encoding="utf-8")
            idle = read_fix("idle_simple.txt")
            out = io.StringIO()
            with mock.patch.object(fb, "need_tools", return_value="/usr/bin/freebuff"), \
                 mock.patch.object(fb, "reap_orphans"), \
                 mock.patch.object(fb, "alive", return_value=False), \
                 mock.patch.object(fb, "pane_dead", return_value=False), \
                 mock.patch.object(fb, "spawn"), \
                 mock.patch.object(fb, "wait_ready", return_value="ok"), \
                 mock.patch.object(fb, "screen", return_value=idle), \
                 mock.patch.object(fb, "type_text"), \
                 mock.patch.object(fb, "wait_done", return_value=("ok", idle)), \
                 mock.patch.object(fb, "close"), \
                 redirect_stdout(out):
                code = fb.cmd_ask(self._base_args(str(work), reply_file="out.md"))
            self.assertEqual(code, 0)
            data = json.loads(out.getvalue())
            self.assertEqual(data["reply_source"], "screen")
            self.assertEqual(data["reply"], "4")
            self.assertTrue(rf.is_file())  # user-specified reply file is kept on disk

    def test_isolated_fails_closed_when_reusing_non_isolated_named_session(self):
        with tempfile.TemporaryDirectory() as td, mock.patch.object(fb, "STATE_DIR", Path(td)):
            work = Path(td) / "proj"
            work.mkdir()
            err = io.StringIO()
            with mock.patch.object(fb, "need_tools", return_value="/usr/bin/freebuff"), \
                 mock.patch.object(fb, "reap_orphans"), \
                 mock.patch.object(fb, "resolve_named_session", return_value="fbr-work-123456"), \
                 mock.patch.object(fb, "session_work_dir", return_value=str(work)), \
                 mock.patch.object(fb, "session_option", return_value=""), \
                 redirect_stderr(err), self.assertRaises(SystemExit) as cm:
                fb.cmd_ask(self._base_args(str(work), name="work", isolated=True))
            self.assertEqual(cm.exception.code, 1)
            self.assertIn("--isolated", err.getvalue())


class LowPriorityFixesTests(unittest.TestCase):
    def test_l2_spawn_shell_quotes_freebuff_and_sets_remain_on_exit(self):
        calls = []

        def fake_tmux(*args):
            calls.append(args)
            return subprocess.CompletedProcess(["tmux", *args], 0, "", "")

        with mock.patch.object(fb, "need_tools", return_value="/path with spaces/freebuff"), \
             mock.patch.object(fb, "tmux", side_effect=fake_tmux):
            fb.spawn(
                "fbr-test-123456", "/tmp", ephemeral=True, owner_pid=42,
                env_vars={"PATH": "/custom/bin:/usr/bin", "FOO": "bar baz"},
            )

        new_sess_cmd = calls[0][-1]
        self.assertIn("export PATH=/custom/bin:/usr/bin;", new_sess_cmd)
        self.assertIn("export FOO='bar baz';", new_sess_cmd)
        self.assertIn("'/path with spaces/freebuff'", new_sess_cmd)
        self.assertNotIn("sleep 600", new_sess_cmd)
        self.assertTrue(any("remain-on-exit" in c and "=fbr-test-123456:" in c for c in calls))

    def test_parse_env_vars_validation(self):
        self.assertEqual(fb.parse_env_vars(["A=1", "B=x=y"]), {"A": "1", "B": "x=y"})
        err = io.StringIO()
        with redirect_stderr(err), self.assertRaises(SystemExit):
            fb.parse_env_vars(["BAD-NAME=1"])
        with redirect_stderr(err), self.assertRaises(SystemExit):
            fb.parse_env_vars(["NO_EQUALS"])

    def test_l3_snapshots_are_0600_and_capped(self):
        with tempfile.TemporaryDirectory() as td, mock.patch.object(fb, "STATE_DIR", Path(td)):
            for i in range(fb.MAX_SNAPSHOTS + 5):
                p = fb.snapshot(f"snap {i}", "test")
                self.assertEqual(stat.S_IMODE(os.stat(p).st_mode), 0o600)
            snaps = list((Path(td) / "snapshots").glob("*.txt"))
            self.assertEqual(len(snaps), fb.MAX_SNAPSHOTS)

    def test_l4_l6_l8_cli_parser_version_and_exit_codes(self):
        p = fb.build_parser()
        # L4: status help mentions picker and empty
        sub_actions = [a for a in p._actions if isinstance(a, argparse._SubParsersAction)][0]
        status_help = [c.help for c in sub_actions._choices_actions if c.dest == "status"][0]
        self.assertIn("picker", status_help)
        self.assertIn("empty", status_help)
        # M6: max-restarts defaults to 0
        ask_args = p.parse_args(["ask", "hi"])
        self.assertEqual(ask_args.max_restarts, 0)
        # L6: distinct exit codes
        self.assertEqual(len(set(fb.EXIT_CODES.values())), len(fb.EXIT_CODES))
        # L8: --version works
        out = io.StringIO()
        with redirect_stdout(out), self.assertRaises(SystemExit) as cm:
            p.parse_args(["--version"])
        self.assertEqual(cm.exception.code, 0)
        self.assertIn(fb.VERSION, out.getvalue())

    def test_l5_wait_ready_honors_timeout_above_120s(self):
        clock = FakeClock(start=0.0)
        with mock.patch.object(fb, "alive", return_value=True), \
             mock.patch.object(fb, "pane_dead", return_value=False), \
             mock.patch.object(fb, "screen", side_effect=lambda _s: f"loading {clock.now}"), \
             mock.patch.object(fb, "tmux"), \
             mock.patch.object(fb.time, "time", side_effect=clock.time), \
             mock.patch.object(fb.time, "sleep", side_effect=clock.sleep):
            run = fb.Run(argparse.Namespace(stuck_after=90, timeout=200.0, verbose=False))
            r = fb.wait_ready("fbr-test", run, give_up=None)
        self.assertEqual(r, "timeout")
        self.assertGreaterEqual(clock.now, 200.0)

    def test_auto_cache_cleanup_prunes_old_snapshots_reply_files_and_iso_dirs(self):
        with tempfile.TemporaryDirectory() as td, mock.patch.object(fb, "STATE_DIR", Path(td)):
            # Stale reply file from dead PID is deleted; live PID is kept.
            work = Path(td) / "work"
            work.mkdir()
            dead_rf = work / ".fbridge-reply-999999-abcd1234.md"
            live_rf = work / f".fbridge-reply-{os.getpid()}-abcd1234.md"
            dead_rf.write_text("old")
            live_rf.write_text("mine")
            with mock.patch.object(fb, "pid_alive", side_effect=lambda p: p == os.getpid()):
                removed = fb.prune_stale_reply_files(str(work))
            self.assertEqual(removed, 1)
            self.assertFalse(dead_rf.exists())
            self.assertTrue(live_rf.exists())

            # Old snapshot (> 7 days) is deleted automatically.
            snap_dir = fb.ensure_state_subdir("snapshots")
            old_snap = snap_dir / "old.txt"
            old_snap.write_text("stale")
            old_time = fb.time.time() - fb.MAX_SNAPSHOT_AGE_SECS - 100
            os.utime(old_snap, (old_time, old_time))
            self.assertEqual(fb.prune_snapshots(), 1)
            self.assertFalse(old_snap.exists())

            # Orphaned isolated dir from dead PID is deleted; live one is kept.
            fake_tmp = Path(td) / "tmp"
            fake_tmp.mkdir()
            dead_iso = fake_tmp / "fbridge-iso-999999-abc"
            live_iso = fake_tmp / "fbridge-iso-888888-def"
            dead_iso.mkdir()
            live_iso.mkdir()
            with mock.patch.object(fb.tempfile, "gettempdir", return_value=str(fake_tmp)), \
                 mock.patch.object(fb, "pid_alive", side_effect=lambda p: p == 888888):
                removed_iso = fb.prune_stale_isolated_dirs(set())
            self.assertEqual(removed_iso, 1)
            self.assertFalse(dead_iso.exists())
            self.assertTrue(live_iso.exists())

    def test_chat_interactive_loop_runs_turns_and_closes_ephemeral(self):
        prompts = iter(["first question", "follow up", "/quit"])
        asked = []
        closed = []
        args = fb.build_parser().parse_args(["chat", "--isolated"])
        chat_name = f"chat{os.getpid()}"
        fake_info = fb.SessionInfo(f"fbr-{chat_name}-123456", "/tmp", chat_name, "/tmp", True, os.getpid(), "")
        with mock.patch.object(fb, "need_tools", return_value="/usr/bin/freebuff"), \
             mock.patch.object(fb, "reap_orphans"), \
             mock.patch("builtins.input", side_effect=lambda _p="": next(prompts)), \
             mock.patch.object(fb, "cmd_ask", side_effect=lambda a: (asked.append((a.prompt, a.isolated, a._in_chat)), 0)[1]), \
             mock.patch.object(fb, "all_session_info", return_value=[fake_info]), \
             mock.patch.object(fb, "close", side_effect=closed.append):
            code = fb.cmd_chat(args)
        self.assertEqual(code, 0)
        self.assertEqual(asked, [("first question", True, True), ("follow up", True, True)])
        self.assertEqual(closed, [fake_info.session])


class McpServerTests(unittest.TestCase):
    def test_mcp_handshake_tools_list_and_call(self):
        # initialize
        init_resp = fb.mcp_handle_message({
            "jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {"protocolVersion": "2025-03-26"},
        })
        self.assertEqual(init_resp["id"], 1)
        self.assertEqual(init_resp["result"]["protocolVersion"], "2025-03-26")
        self.assertEqual(init_resp["result"]["serverInfo"]["name"], "fbridge")

        # notifications/initialized -> no response
        self.assertIsNone(fb.mcp_handle_message({
            "jsonrpc": "2.0", "method": "notifications/initialized",
        }))

        # ping
        self.assertEqual(fb.mcp_handle_message({"jsonrpc": "2.0", "id": 2, "method": "ping"})["result"], {})

        # tools/list exposes the 5 expected tools and never exposes close --all
        list_resp = fb.mcp_handle_message({"jsonrpc": "2.0", "id": 3, "method": "tools/list"})
        names = [t["name"] for t in list_resp["result"]["tools"]]
        self.assertEqual(names, ["fbridge_ask", "fbridge_list", "fbridge_status", "fbridge_interrupt", "fbridge_close"])

        # tools/call fbridge_ask forwards args + stdin prompt to subprocess cleanly
        fake_res = subprocess.CompletedProcess(
            ["fbridge"], 0,
            stdout=json.dumps({"status": "ok", "reply": "hello from mcp", "reply_source": "file"}),
            stderr="",
        )
        with mock.patch.object(fb.subprocess, "run", return_value=fake_res) as mrun:
            call_resp = fb.mcp_handle_message({
                "jsonrpc": "2.0", "id": 4, "method": "tools/call",
                "params": {
                    "name": "fbridge_ask",
                    "arguments": {"prompt": "say hi", "isolated": True, "name": "work", "dir": "/tmp"},
                },
            })
        self.assertFalse(call_resp["result"]["isError"])
        payload = json.loads(call_resp["result"]["content"][0]["text"])
        self.assertEqual(payload["reply"], "hello from mcp")
        called_cmd = mrun.call_args.args[0]
        self.assertIn("--isolated", called_cmd)
        self.assertIn("-n", called_cmd)
        self.assertIn("work", called_cmd)
        self.assertEqual(mrun.call_args.kwargs["input"], "say hi")

        # unknown tool returns JSON-RPC error -32602
        err_resp = fb.mcp_handle_message({
            "jsonrpc": "2.0", "id": 5, "method": "tools/call",
            "params": {"name": "nope", "arguments": {}},
        })
        self.assertEqual(err_resp["error"]["code"], -32602)

    def test_mcp_stdio_roundtrip_over_subprocess(self):
        msgs = [
            json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}}),
            json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
            json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}),
        ]
        p = subprocess.run(
            [sys.executable, str(REPO / "fbridge"), "mcp"],
            input="\n".join(msgs) + "\n",
            text=True, capture_output=True, check=True,
        )
        lines = [json.loads(l) for l in p.stdout.splitlines() if l.strip()]
        self.assertEqual(len(lines), 2)
        self.assertEqual(lines[0]["id"], 1)
        self.assertEqual(lines[1]["id"], 2)
        self.assertEqual(len(lines[1]["result"]["tools"]), 5)


class StandaloneCliTests(unittest.TestCase):
    def test_normalize_argv_standalone_modes(self):
        # Bare invocation: interactive chat on tty, stdin ask when piped.
        self.assertEqual(fb.normalize_argv([], stdin_is_tty=True), ["chat"])
        self.assertEqual(fb.normalize_argv([], stdin_is_tty=False), ["ask", "-"])
        # Flags only without subcommand: interactive chat on tty, stdin ask when piped.
        self.assertEqual(fb.normalize_argv(["--isolated"], stdin_is_tty=True), ["chat", "--isolated"])
        self.assertEqual(fb.normalize_argv(["-n", "work"], stdin_is_tty=True), ["chat", "-n", "work"])
        self.assertEqual(fb.normalize_argv(["--isolated"], stdin_is_tty=False), ["ask", "--isolated", "-"])
        # Direct prompt without typing `ask`:
        self.assertEqual(fb.normalize_argv(["Explain auth.py"], stdin_is_tty=True), ["ask", "Explain auth.py"])
        self.assertEqual(
            fb.normalize_argv(["--isolated", "-n", "work", "Review auth.py"], stdin_is_tty=True),
            ["ask", "--isolated", "-n", "work", "Review auth.py"],
        )
        self.assertEqual(fb.normalize_argv(["-"], stdin_is_tty=False), ["ask", "-"])
        # Explicit subcommands and top-level flags remain untouched:
        self.assertEqual(fb.normalize_argv(["list"], stdin_is_tty=True), ["list"])
        self.assertEqual(fb.normalize_argv(["mcp"], stdin_is_tty=False), ["mcp"])
        self.assertEqual(fb.normalize_argv(["--version"], stdin_is_tty=True), ["--version"])
        self.assertEqual(fb.normalize_argv(["--help"], stdin_is_tty=True), ["--help"])

    def test_read_chat_turn_multiline_modes(self):
        # Triple-quoted block
        lines = iter(['"""', "line 1", "line 2", '"""'])
        self.assertEqual(fb._read_chat_turn(lambda _p="": next(lines)), "line 1\nline 2")
        # Backslash continuation
        lines2 = iter(["first \\", "second \\", "third"])
        self.assertEqual(fb._read_chat_turn(lambda _p="": next(lines2)), "first \nsecond \nthird")
        # Single line
        self.assertEqual(fb._read_chat_turn(lambda _p="": "hello"), "hello")

    def test_limit_match_detects_top_error_policy_strike_box(self):
        screen = (
            "  ╭────────────────────────────────────────╮\n"
            "  │ Error                                  │\n"
            "  │ Freebuff did not send this message to  │\n"
            "  │ the model. It breaks the usage policy  │\n"
            "  │ (Automated loop): counts as strike 1   │\n"
            "  │ today. Strikes reset at midnight.      │\n"
            "  ╰────────────────────────────────────────╯\n"
            + ("\n" * 20)
            + "┌────────────────────────────────────────┐\n"
            + "│ Sponsor                          Ad   │\n"
            + "└────────────────────────────────────────┘\n"
        )
        matched = fb.limit_match(screen)
        self.assertIsNotNone(matched)
        self.assertTrue(fb.limit_hit(screen))


if __name__ == "__main__":
    unittest.main()
