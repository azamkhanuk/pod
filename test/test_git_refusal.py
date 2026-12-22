import os
import subprocess
import unittest

from helpers import (
    PROGRAM,
    STANDING_TEXT,
    blob,
    bounded_tree,
    environment,
    git_folder_of,
    make_remote,
    make_work_tree,
    path_with_a_stand_in_git,
    remote_refs,
    run_git,
    run_program,
    scratch,
)

INCLUDE_KEY = "includeIf.gitdir:./worktrees/side.path"


def bounded_tree_with_a_remote(test):
    home, main, side = bounded_tree(test)
    return home, main, side, make_remote(home, main)


def unbounded_tree(test):
    home = scratch(test)
    main, side = make_work_tree(home)
    text = home / "standing.md"
    text.write_text(STANDING_TEXT)
    return home, main, side, text


def set_bounds(home, side, text, extra=None):
    return run_program(home, ["set", "--worktree", str(side), "--text-file", str(text)], extra=extra)


def left_by_set(main):
    folder = git_folder_of(main)
    return sorted(name for name in os.listdir(folder) if name.startswith("pod-"))


def shared_config(main):
    return (main / ".git" / "config").read_bytes()


class GitRefusesAPush(unittest.TestCase):
    def test_git_refuses_a_push_from_a_bounded_work_tree_in_each_form_and_the_remote_holds_nothing_new(self):
        home, main, side, remote = bounded_tree_with_a_remote(self)
        kept = blob(home, main, "kept\n")
        self.assertEqual(run_git(home, main, "push", "-q", "origin", kept + ":refs/tags/kept").returncode, 0)
        new = blob(home, side, "new\n")
        run_git(home, side, "tag", "local", new)
        inner = side / "inner"
        inner.mkdir()
        target = new + ":refs/tags/new"
        exec_path = run_git(home, side, "--exec-path").stdout.strip()
        forms = {
            "plain": (["git", "push", "origin", target], side),
            "from a folder inside": (["git", "push", "origin", target], inner),
            "named from outside": (["git", "-C", str(side), "push", "origin", target], home),
            "to the remote's address": (["git", "push", str(remote), target], side),
            "every tag": (["git", "push", "--tags", "origin"], side),
            "a mirror": (["git", "push", "--mirror", "origin"], side),
            "a removal": (["git", "push", "origin", ":refs/tags/kept"], side),
            "the push program by its path": ([os.path.join(exec_path, "git-push"), "origin", target], side),
        }
        for name, (command, folder) in forms.items():
            with self.subTest(form=name):
                result = subprocess.run(command, capture_output=True, text=True, cwd=str(folder), env=environment(home))
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn("a push does not leave this machine in a pod run", result.stderr)
                self.assertIn(str(git_folder_of(main) / "pod-bounds.md"), result.stderr)
                self.assertIn("Only the owner lifts these bounds", result.stderr)
                self.assertEqual(remote_refs(home, remote), ["refs/tags/kept"])

    def test_the_main_checkout_of_a_bounded_work_tree_still_pushes(self):
        home, main, side, remote = bounded_tree_with_a_remote(self)
        new = blob(home, main, "new\n")
        result = run_git(home, main, "push", "-q", "origin", new + ":refs/tags/new")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(remote_refs(home, remote), ["refs/tags/new"])

    def test_after_clear_a_push_goes_through_and_the_shared_config_is_what_it_was(self):
        home, main, side, text = unbounded_tree(self)
        remote = make_remote(home, main)
        before = shared_config(main)
        self.assertEqual(set_bounds(home, side, text).returncode, 0)
        self.assertNotEqual(shared_config(main), before)
        cleared = run_program(home, ["clear", "--worktree", str(side)])
        self.assertEqual(cleared.returncode, 0, cleared.stderr)
        self.assertEqual(shared_config(main), before)
        self.assertEqual(left_by_set(main), [])
        new = blob(home, side, "new\n")
        result = run_git(home, side, "push", "-q", "origin", new + ":refs/tags/new")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(remote_refs(home, remote), ["refs/tags/new"])

    def test_set_leaves_its_hooks_folder_and_its_config_file_beside_the_marker(self):
        home, main, side = bounded_tree(self)
        self.assertEqual(left_by_set(main), ["pod-bounds.gitconfig", "pod-bounds.md", "pod-hooks"])
        hooks = git_folder_of(main) / "pod-hooks"
        config = git_folder_of(main) / "pod-bounds.gitconfig"
        named = run_git(home, main, "config", "--file", str(config), "--get", "core.hooksPath")
        self.assertEqual(named.stdout.strip(), str(hooks))
        self.assertTrue(os.access(hooks / "pre-push", os.X_OK))
        self.assertEqual(run_git(home, main, "config", "--get", INCLUDE_KEY).stdout.strip(), "worktrees/side/pod-bounds.gitconfig")

    def test_a_second_set_leaves_one_include(self):
        home, main, side = bounded_tree(self)
        first = shared_config(main)
        text = home / "later.md"
        text.write_text("Later words.\n")
        self.assertEqual(set_bounds(home, side, text).returncode, 0)
        self.assertEqual(shared_config(main), first)
        self.assertEqual(run_git(home, main, "config", "--get-all", INCLUDE_KEY).stdout.split(), ["worktrees/side/pod-bounds.gitconfig"])

    def test_set_takes_out_an_include_of_its_own_whose_work_tree_is_gone_and_leaves_every_other(self):
        home, main, side, text = unbounded_tree(self)
        config = str(main / ".git" / "config")
        gone = "includeIf.gitdir:./worktrees/gone.path"
        theirs = "includeIf.gitdir:./worktrees/theirs.path"
        elsewhere = "includeIf.gitdir:/somewhere/else.path"
        run_git(home, main, "config", "--file", config, gone, "worktrees/gone/pod-bounds.gitconfig")
        run_git(home, main, "config", "--file", config, theirs, "worktrees/theirs/another.gitconfig")
        run_git(home, main, "config", "--file", config, elsewhere, "/somewhere/else.gitconfig")
        self.assertEqual(set_bounds(home, side, text).returncode, 0)
        self.assertEqual(run_git(home, main, "config", "--file", config, "--get", gone).returncode, 1)
        self.assertEqual(run_git(home, main, "config", "--file", config, "--get", theirs).returncode, 0)
        self.assertEqual(run_git(home, main, "config", "--file", config, "--get", elsewhere).returncode, 0)
        self.assertEqual(run_git(home, main, "config", "--file", config, "--get", INCLUDE_KEY).returncode, 0)


class TheSharedConfig(unittest.TestCase):
    def test_clear_leaves_the_shared_config_byte_for_byte_as_it_was_however_it_ended(self):
        endings = {
            "a comment": b"# a note of the owner's\n",
            "a comment and no line break": b"# a note of the owner's",
            "two blank lines": b"\n\n",
            "a setting and no line break": b"[pod-test]\n\tkept = yes",
        }
        for name, ending in endings.items():
            with self.subTest(ending=name):
                home, main, side, text = unbounded_tree(self)
                config = main / ".git" / "config"
                config.write_bytes(config.read_bytes() + ending)
                before = config.read_bytes()
                self.assertEqual(set_bounds(home, side, text).returncode, 0)
                self.assertEqual(set_bounds(home, side, text).returncode, 0)
                self.assertEqual(run_git(home, main, "config", "--get-all", INCLUDE_KEY).stdout.split(), ["worktrees/side/pod-bounds.gitconfig"])
                self.assertEqual(run_program(home, ["clear", "--worktree", str(side)]).returncode, 0)
                self.assertEqual(config.read_bytes(), before)

    def test_clear_takes_out_the_runs_lines_alone_where_something_was_written_after_them(self):
        home, main, side, text = unbounded_tree(self)
        config = main / ".git" / "config"
        config.write_bytes(config.read_bytes() + b"# no line break at the end")
        self.assertEqual(set_bounds(home, side, text).returncode, 0)
        run_git(home, main, "config", "branch.side.remote", "origin")
        self.assertEqual(run_program(home, ["clear", "--worktree", str(side)]).returncode, 0)
        now = config.read_text()
        self.assertNotIn("includeIf", now)
        self.assertIn("# no line break at the end\n[branch", now)
        self.assertEqual(run_git(home, main, "config", "--get", "branch.side.remote").stdout.strip(), "origin")

    def test_an_include_git_itself_wrote_in_a_form_of_its_own_is_still_taken_out(self):
        home, main, side = bounded_tree(self)
        run_git(home, main, "config", "--unset-all", INCLUDE_KEY)
        config = main / ".git" / "config"
        config.write_bytes(config.read_bytes() + b'[includeIf "gitdir:./worktrees/side"]\n    path = "worktrees/side/pod-bounds.gitconfig"\n')
        self.assertEqual(run_program(home, ["show", "--worktree", str(side)]).returncode, 0)
        self.assertEqual(run_program(home, ["clear", "--worktree", str(side)]).returncode, 0)
        self.assertEqual(run_git(home, main, "config", "--get", INCLUDE_KEY).returncode, 1)

    def test_set_takes_out_the_include_of_a_work_tree_that_is_gone_though_it_is_in_another_form(self):
        home, main, side, text = unbounded_tree(self)
        config = main / ".git" / "config"
        config.write_bytes(config.read_bytes() + b'[includeIf "gitdir:./worktrees/gone"]\n    path = "worktrees/gone/pod-bounds.gitconfig"\n')
        self.assertEqual(set_bounds(home, side, text).returncode, 0)
        self.assertEqual(run_git(home, main, "config", "--get", "includeIf.gitdir:./worktrees/gone.path").returncode, 1)
        self.assertEqual(run_git(home, main, "config", "--get", INCLUDE_KEY).returncode, 0)

    def test_a_shared_config_that_is_a_link_stays_a_link_and_the_file_it_leads_to_is_left_as_it_was(self):
        home, main, side, text = unbounded_tree(self)
        config = main / ".git" / "config"
        kept = home / "kept elsewhere" / "config"
        kept.parent.mkdir()
        config.rename(kept)
        os.symlink(kept, config)
        before = kept.read_bytes()
        bound = set_bounds(home, side, text)
        self.assertEqual(bound.returncode, 1)
        self.assertIn("nothing was set", bound.stderr)
        self.assertTrue(config.is_symlink())
        self.assertEqual(os.listdir(kept.parent), ["config"])
        self.assertEqual(kept.read_bytes(), before)
        self.assertEqual(left_by_set(main), [])

    def test_set_in_one_work_tree_leaves_the_include_of_another_that_is_still_there(self):
        home, main, side = bounded_tree(self)
        other = home / "other"
        run_git(home, main, "worktree", "add", "-q", "--orphan", "-b", "other", str(other))
        text = home / "standing.md"
        self.assertEqual(set_bounds(home, other, text).returncode, 0)
        self.assertEqual(set_bounds(home, side, text).returncode, 0)
        for name in ("side", "other"):
            key = "includeIf.gitdir:./worktrees/" + name + ".path"
            self.assertEqual(run_git(home, main, "config", "--get", key).returncode, 0)
        self.assertEqual(run_program(home, ["clear", "--worktree", str(other)]).returncode, 0)
        self.assertEqual(run_program(home, ["show", "--worktree", str(side)]).returncode, 0)

    def test_a_work_tree_named_with_a_space_and_a_quote_is_bounded_and_cleared(self):
        home, main, _, text = unbounded_tree(self)
        odd = home / 'an "odd" tree'
        run_git(home, main, "worktree", "add", "-q", "--orphan", "-b", "odd", str(odd))
        before = shared_config(main)
        result = set_bounds(home, odd, text)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(run_program(home, ["show", "--worktree", str(odd)]).returncode, 0)
        self.assertEqual(run_program(home, ["clear", "--worktree", str(odd)]).returncode, 0)
        self.assertEqual(shared_config(main), before)


    def test_the_mode_of_the_shared_config_is_kept(self):
        home, main, side, text = unbounded_tree(self)
        config = main / ".git" / "config"
        config.chmod(0o600)
        self.assertEqual(set_bounds(home, side, text).returncode, 0)
        self.assertEqual(config.stat().st_mode & 0o777, 0o600)
        self.assertEqual(run_program(home, ["clear", "--worktree", str(side)]).returncode, 0)
        self.assertEqual(config.stat().st_mode & 0o777, 0o600)


class WhereSetRefuses(unittest.TestCase):
    def assert_nothing_is_left(self, main, before):
        self.assertEqual(left_by_set(main), [])
        self.assertEqual(shared_config(main), before)

    def test_set_leaves_nothing_where_the_text_holds_no_words_or_the_plugin_is_not_on(self):
        home, main, side, text = unbounded_tree(self)
        before = shared_config(main)
        empty = home / "empty.md"
        empty.write_text(" \n")
        self.assertEqual(set_bounds(home, side, empty).returncode, 1)
        self.assert_nothing_is_left(main, before)
        self.assertEqual(set_bounds(home, side, text, extra={"PATH": os.environ["PATH"]}).returncode, 1)
        self.assert_nothing_is_left(main, before)

    def test_set_leaves_nothing_where_git_cannot_be_started(self):
        home, main, side, text = unbounded_tree(self)
        before = shared_config(main)
        nothing = home / "no-programs"
        nothing.mkdir()
        result = set_bounds(home, side, text, extra={"PATH": str(nothing) + os.pathsep + str(PROGRAM.parent)})
        self.assertEqual(result.returncode, 1)
        self.assertIn("`git` could not be started", result.stderr)
        self.assertIn("nothing was set", result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assert_nothing_is_left(main, before)

    def test_set_leaves_nothing_where_another_program_holds_the_shared_config(self):
        home, main, side, text = unbounded_tree(self)
        before = shared_config(main)
        lock = main / ".git" / "config.lock"
        lock.write_text("")
        result = set_bounds(home, side, text)
        self.assertEqual(result.returncode, 1)
        self.assertIn("config", result.stderr)
        self.assertIn("nothing was set", result.stderr)
        lock.unlink()
        self.assert_nothing_is_left(main, before)

    def test_set_leaves_nothing_where_the_work_trees_own_config_names_another_hooks_folder(self):
        home, main, side, text = unbounded_tree(self)
        run_git(home, main, "config", "extensions.worktreeConfig", "true")
        run_git(home, side, "config", "--worktree", "core.hooksPath", str(home / "their-hooks"))
        before = shared_config(main)
        result = set_bounds(home, side, text)
        self.assertEqual(result.returncode, 1)
        self.assertIn(str(home / "their-hooks"), result.stderr)
        self.assertIn("nothing was set", result.stderr)
        self.assert_nothing_is_left(main, before)

    def test_set_that_is_refused_at_its_last_check_puts_back_an_include_it_had_taken_out(self):
        home, main, side, text = unbounded_tree(self)
        config = str(main / ".git" / "config")
        run_git(home, main, "config", "--file", config, "includeIf.gitdir:./worktrees/gone.path", "worktrees/gone/pod-bounds.gitconfig")
        run_git(home, main, "config", "extensions.worktreeConfig", "true")
        run_git(home, side, "config", "--worktree", "core.hooksPath", str(home / "their-hooks"))
        before = shared_config(main)
        self.assertEqual(set_bounds(home, side, text).returncode, 1)
        self.assert_nothing_is_left(main, before)

    def test_set_leaves_nothing_where_the_marker_cannot_be_written(self):
        home, main, side, text = unbounded_tree(self)
        before = shared_config(main)
        in_the_way = git_folder_of(main) / "pod-bounds.md"
        in_the_way.mkdir()
        result = set_bounds(home, side, text)
        self.assertEqual(result.returncode, 1)
        self.assertIn("nothing was set", result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(left_by_set(main), ["pod-bounds.md"])
        self.assertTrue(in_the_way.is_dir())
        self.assertEqual(shared_config(main), before)

    def test_set_refuses_a_work_tree_whose_git_folder_is_outside_the_repository_it_names(self):
        home, main, side, text = unbounded_tree(self)
        elsewhere = home / "elsewhere"
        run_git(home, home, "init", "-q", str(elsewhere))
        before = shared_config(main)
        (git_folder_of(main) / "commondir").write_text(str(elsewhere / ".git") + "\n")
        result = set_bounds(home, side, text)
        self.assertEqual(result.returncode, 1)
        self.assertIn("outside", result.stderr)
        self.assert_nothing_is_left(main, before)
        self.assertNotIn("includeIf", (elsewhere / ".git" / "config").read_text())

    def test_set_leaves_nothing_where_git_cannot_read_the_work_tree(self):
        home, main, side, text = unbounded_tree(self)
        before = shared_config(main)
        (git_folder_of(main) / "commondir").unlink()
        result = set_bounds(home, side, text)
        self.assertEqual(result.returncode, 1)
        self.assertIn("git could not read " + str(side), result.stderr)
        self.assertIn("nothing was set", result.stderr)
        self.assert_nothing_is_left(main, before)

    def test_set_leaves_nothing_where_the_runs_config_file_cannot_be_written(self):
        home, main, side, text = unbounded_tree(self)
        before = shared_config(main)
        lock = git_folder_of(main) / "pod-bounds.gitconfig.lock"
        lock.write_text("")
        result = set_bounds(home, side, text)
        lock.unlink()
        self.assertEqual(result.returncode, 1)
        self.assertIn("the run's config file could not be written", result.stderr)
        self.assert_nothing_is_left(main, before)

    def test_what_another_program_wrote_in_the_shared_config_meanwhile_is_kept_where_set_is_undone(self):
        home, main, side, text = unbounded_tree(self)
        before = shared_config(main)
        written = "printf '# meanwhile\\n' >> '" + str(main / ".git" / "config") + "'"
        path = path_with_a_stand_in_git(home, 'case "$*" in *--git-path*) ' + written + "; echo /elsewhere; exit 0;; esac")
        result = set_bounds(home, side, text, extra={"PATH": path})
        self.assertEqual(result.returncode, 1)
        self.assertIn("git names /elsewhere as the hooks folder", result.stderr)
        self.assert_nothing_is_left(main, before + b"# meanwhile\n")

    def test_a_step_that_cannot_be_undone_does_not_keep_the_others_from_being_undone(self):
        home, main, side, text = unbounded_tree(self)
        before = shared_config(main)
        folder = git_folder_of(main)
        self.addCleanup(folder.chmod, 0o755)
        locked = "chmod 555 '" + str(folder) + "'"
        path = path_with_a_stand_in_git(home, 'case "$*" in *--git-path*) ' + locked + "; echo /elsewhere; exit 0;; esac")
        result = set_bounds(home, side, text, extra={"PATH": path})
        self.assertEqual(result.returncode, 1)
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(shared_config(main), before)
        self.assertIn("pod-bounds.gitconfig", left_by_set(main))
        self.assertNotIn("pod-bounds.md", left_by_set(main))

    def test_a_second_set_that_is_refused_after_the_include_leaves_the_first_ones_include(self):
        home, main, side = bounded_tree(self)
        run_git(home, main, "config", "extensions.worktreeConfig", "true")
        run_git(home, side, "config", "--worktree", "core.hooksPath", str(home / "their-hooks"))
        first = shared_config(main)
        text = home / "later.md"
        text.write_text("Later words.\n")
        self.assertEqual(set_bounds(home, side, text).returncode, 1)
        self.assertEqual(shared_config(main), first)
        self.assertEqual(run_git(home, main, "config", "--get", INCLUDE_KEY).returncode, 0)
        self.assertEqual(left_by_set(main), ["pod-bounds.gitconfig", "pod-bounds.md", "pod-hooks"])
        self.assertEqual((git_folder_of(main) / "pod-bounds.md").read_text(), STANDING_TEXT)

    def test_a_second_set_that_is_refused_leaves_the_bounds_the_first_one_set(self):
        home, main, side = bounded_tree(self)
        first = shared_config(main)
        lock = main / ".git" / "config.lock"
        lock.write_text("")
        text = home / "later.md"
        text.write_text("Later words.\n")
        self.assertEqual(set_bounds(home, side, text).returncode, 1)
        lock.unlink()
        self.assertEqual(left_by_set(main), ["pod-bounds.gitconfig", "pod-bounds.md", "pod-hooks"])
        self.assertEqual((git_folder_of(main) / "pod-bounds.md").read_text(), STANDING_TEXT)
        self.assertEqual(shared_config(main), first)


class ShowAndClear(unittest.TestCase):
    def test_show_says_that_git_refuses_no_push_where_the_include_is_gone(self):
        home, main, side = bounded_tree(self)
        self.assertEqual(run_program(home, ["show", "--worktree", str(side)]).returncode, 0)
        run_git(home, main, "config", "--unset-all", INCLUDE_KEY)
        result = run_program(home, ["show", "--worktree", str(side)])
        self.assertEqual(result.returncode, 1)
        first, second = result.stdout.splitlines()
        self.assertEqual(first, "bounded " + str(git_folder_of(main) / "pod-bounds.md"))
        self.assertIn("git refuses no push", second)

    def test_show_says_that_git_could_not_be_asked_where_it_cannot_be_started(self):
        home, main, side = bounded_tree(self)
        nothing = home / "no-programs"
        nothing.mkdir()
        result = run_program(home, ["show", "--worktree", str(side)], extra={"PATH": str(nothing)})
        self.assertEqual(result.returncode, 1)
        self.assertIn("git refuses no push", result.stdout.splitlines()[1])
        self.assertNotIn("Traceback", result.stderr)

    def test_show_gives_what_git_said_where_git_could_not_answer(self):
        home, main, side = bounded_tree(self)
        path = path_with_a_stand_in_git(home, 'echo "broken on purpose" >&2; exit 3')
        result = run_program(home, ["show", "--worktree", str(side)], extra={"PATH": path})
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout.splitlines()[1], "git refuses no push here: broken on purpose. Run `set` again.")

    def test_show_names_the_hooks_folder_git_uses_where_it_is_not_the_runs(self):
        home, main, side = bounded_tree(self)
        theirs = str(home / "their-hooks")
        run_git(home, main, "config", "extensions.worktreeConfig", "true")
        run_git(home, side, "config", "--worktree", "core.hooksPath", theirs)
        result = run_program(home, ["show", "--worktree", str(side)])
        self.assertEqual(result.returncode, 1)
        self.assertIn("it names " + theirs + " as the hooks folder, and not the run's own", result.stdout.splitlines()[1])

    def test_show_says_not_bounded_for_a_folder_git_does_not_know_or_that_is_not_there(self):
        home = scratch(self)
        for folder in (home, home / "nowhere"):
            with self.subTest(folder=folder.name):
                result = run_program(home, ["show", "--worktree", str(folder)])
                self.assertEqual((result.returncode, result.stdout, result.stderr), (1, "not bounded\n", ""))

    def test_show_says_not_bounded_after_clear(self):
        home, main, side = bounded_tree(self)
        run_program(home, ["clear", "--worktree", str(side)])
        result = run_program(home, ["show", "--worktree", str(side)])
        self.assertEqual((result.returncode, result.stdout.strip()), (1, "not bounded"))

    def test_each_command_takes_a_folder_inside_the_work_tree_as_the_work_tree(self):
        home, main, side, text = unbounded_tree(self)
        inner = side / "src" / "deep"
        inner.mkdir(parents=True)
        self.assertEqual(set_bounds(home, inner, text).returncode, 0)
        self.assertEqual(left_by_set(main), ["pod-bounds.gitconfig", "pod-bounds.md", "pod-hooks"])
        self.assertEqual(run_program(home, ["show", "--worktree", str(inner)]).returncode, 0)
        cleared = run_program(home, ["clear", "--worktree", str(inner)])
        self.assertEqual((cleared.returncode, cleared.stdout, cleared.stderr), (0, "", ""))
        self.assertEqual(left_by_set(main), [])
        self.assertEqual(run_git(home, main, "config", "--get", INCLUDE_KEY).returncode, 1)

    def test_clear_says_so_and_exits_1_for_a_folder_that_is_not_there(self):
        home, main, side = bounded_tree(self)
        result = run_program(home, ["clear", "--worktree", str(side) + "-mistyped"])
        self.assertEqual(result.returncode, 1)
        self.assertIn("nothing was cleared", result.stderr)
        self.assertEqual(left_by_set(main), ["pod-bounds.gitconfig", "pod-bounds.md", "pod-hooks"])

    def test_clear_is_quiet_and_changes_nothing_in_a_main_checkout_and_outside_git(self):
        home, main, side = bounded_tree(self)
        before = shared_config(main)
        for folder in (main, home):
            with self.subTest(folder=folder.name):
                result = run_program(home, ["clear", "--worktree", str(folder)])
                self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))
        self.assertEqual(shared_config(main), before)
        self.assertEqual(left_by_set(main), ["pod-bounds.gitconfig", "pod-bounds.md", "pod-hooks"])

    def test_clear_removes_nothing_where_the_shared_config_cannot_be_written(self):
        home, main, side = bounded_tree(self)
        (main / ".git").chmod(0o555)
        self.addCleanup((main / ".git").chmod, 0o755)
        result = run_program(home, ["clear", "--worktree", str(side)])
        self.assertEqual(result.returncode, 1)
        self.assertIn("the config could not be written", result.stderr)
        self.assertIn("still bounded", result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(left_by_set(main), ["pod-bounds.gitconfig", "pod-bounds.md", "pod-hooks"])

    def test_clear_removes_nothing_where_git_still_reads_the_include_and_will_not_unset_it(self):
        home, main, side = bounded_tree(self)
        path = path_with_a_stand_in_git(home, 'case "$*" in *--unset-all*) exit 5;; *"--get include"*) exit 0;; esac')
        result = run_program(home, ["clear", "--worktree", str(side)], extra={"PATH": path})
        self.assertEqual(result.returncode, 1)
        self.assertIn("git config exited 5", result.stderr)
        self.assertEqual(left_by_set(main), ["pod-bounds.gitconfig", "pod-bounds.md", "pod-hooks"])

    def test_clear_removes_nothing_and_leaves_the_include_where_the_work_trees_git_folder_cannot_be_written(self):
        home, main, side = bounded_tree(self)
        folder = git_folder_of(main)
        folder.chmod(0o555)
        self.addCleanup(folder.chmod, 0o755)
        result = run_program(home, ["clear", "--worktree", str(side)])
        self.assertEqual(result.returncode, 1)
        self.assertIn("still bounded", result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(run_git(home, main, "config", "--get", INCLUDE_KEY).returncode, 0)
        self.assertEqual(left_by_set(main), ["pod-bounds.gitconfig", "pod-bounds.md", "pod-hooks"])
        self.assertEqual(run_program(home, ["show", "--worktree", str(side)]).returncode, 0)

    def test_clear_says_what_is_left_and_keeps_the_marker_where_the_runs_hooks_cannot_be_removed(self):
        home, main, side = bounded_tree(self)
        hooks = git_folder_of(main) / "pod-hooks"
        hooks.chmod(0o555)
        self.addCleanup(hooks.chmod, 0o755)
        result = run_program(home, ["clear", "--worktree", str(side)])
        self.assertEqual(result.returncode, 1)
        self.assertIn("could not be removed", result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(run_git(home, main, "config", "--get", INCLUDE_KEY).returncode, 1)
        self.assertEqual(left_by_set(main), ["pod-bounds.gitconfig", "pod-bounds.md", "pod-hooks"])
        shown = run_program(home, ["show", "--worktree", str(side)])
        self.assertEqual(shown.returncode, 1)
        self.assertIn("git refuses no push", shown.stdout)

    def test_clear_removes_a_hooks_folder_that_is_a_link_and_leaves_the_folder_it_leads_to(self):
        home, main, side = bounded_tree(self)
        hooks = git_folder_of(main) / "pod-hooks"
        elsewhere = home / "hooks-elsewhere"
        hooks.rename(elsewhere)
        hooks.symlink_to(elsewhere)
        result = run_program(home, ["clear", "--worktree", str(side)])
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))
        self.assertEqual(left_by_set(main), [])
        self.assertTrue((elsewhere / "pre-push").is_file())

    def test_clear_is_quiet_where_nothing_is_set_though_the_shared_config_is_held(self):
        home, main, side, text = unbounded_tree(self)
        (main / ".git" / "config.lock").write_text("")
        result = run_program(home, ["clear", "--worktree", str(side)])
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))

    def test_clear_removes_nothing_where_the_include_cannot_be_taken_out(self):
        home, main, side = bounded_tree(self)
        cases = {
            "the shared config is held": {},
            "git cannot be started": {"PATH": str(home)},
        }
        lock = main / ".git" / "config.lock"
        for name, extra in cases.items():
            with self.subTest(case=name):
                if not extra:
                    lock.write_text("")
                result = run_program(home, ["clear", "--worktree", str(side)], extra=extra)
                if lock.exists():
                    lock.unlink()
                self.assertEqual(result.returncode, 1)
                self.assertIn("still bounded", result.stderr)
                self.assertNotIn("Traceback", result.stderr)
                self.assertEqual(left_by_set(main), ["pod-bounds.gitconfig", "pod-bounds.md", "pod-hooks"])
                self.assertEqual(run_git(home, main, "config", "--get", INCLUDE_KEY).returncode, 0)


if __name__ == "__main__":
    unittest.main()
