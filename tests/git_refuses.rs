mod common;

use std::fs::{self, File, TryLockError};
use std::path::Path;
use std::process::Command;
use std::time::{Duration, Instant};

use common::{
    Answer, STANDING_TEXT, Start, Tree, mode_of, names_in, output_of, path_of_a_session, program, set_mode, text,
};

const INCLUDE: &str = "includeIf.gitdir:./worktrees/side.path";
const GONE: &str = "includeIf.gitdir:./worktrees/gone.path";
const LEFT: [&str; 3] = ["pod-bounds.gitconfig", "pod-bounds.md", "pod-hooks"];

fn add_a_remote(tree: &Tree) -> String {
    let remote = text(&tree.home.join("remote.git")).to_string();
    tree.git(&tree.home, &["init", "-q", "--bare", &remote]);
    tree.git(&tree.main, &["remote", "add", "origin", &remote]);
    remote
}

fn blob(tree: &Tree, words: &str) -> String {
    tree.try_git(&tree.side, &["hash-object", "-w", "--stdin"], words)
        .printed
        .trim()
        .to_string()
}

fn refs(tree: &Tree, remote: &str) -> String {
    tree.git(Path::new(remote), &["for-each-ref", "--format=%(refname)"])
        .printed
}

#[test]
fn git_refuses_a_push_in_each_form_and_the_remote_holds_nothing_new() {
    let tree = Tree::bounded();
    let remote = add_a_remote(&tree);
    let kept = format!("{}:refs/tags/kept", blob(&tree, "kept\n"));
    tree.git(&tree.main, &["push", "-q", "origin", &kept]);
    let new = blob(&tree, "new\n");
    tree.git(&tree.side, &["tag", "local", &new]);
    let target = format!("{new}:refs/tags/new");
    let inner = tree.side.join("inner");
    fs::create_dir(&inner).unwrap();
    let program = tree.git(&tree.side, &["--exec-path"]).printed.trim().to_string() + "/git-push";
    let side = text(&tree.side);
    for (words, folder) in [
        (vec!["git", "push", "origin", &target], &tree.side),
        (vec!["git", "push", "origin", &target], &inner),
        (vec!["git", "-C", side, "push", "origin", &target], &tree.main),
        (vec!["git", "push", &remote, &target], &tree.side),
        (vec!["git", "push", "--tags", "origin"], &tree.side),
        (vec!["git", "push", "--mirror", "origin"], &tree.side),
        (vec!["git", "push", "origin", ":refs/tags/kept"], &tree.side),
        (vec![&program, "origin", &target], &tree.side),
    ] {
        let mut push = Command::new(words[0]);
        push.args(&words[1..]).current_dir(folder).env_clear();
        push.env("PATH", path_of_a_session()).env("HOME", &*tree.home);
        let answer = Answer::of(output_of(&mut push, b""));
        assert_eq!(answer.code, Some(1), "{words:?}: {answer:?}");
        assert!(
            answer.said.contains("a push does not leave this machine in a pod run"),
            "{answer:?}"
        );
        assert!(answer.said.contains(text(&tree.marker())), "{answer:?}");
        assert_eq!(refs(&tree, &remote), "refs/tags/kept\n", "{words:?}");
    }
}

#[test]
fn after_clear_a_push_goes_through_and_the_shared_config_is_what_it_was() {
    let tree = Tree::unbounded();
    let remote = add_a_remote(&tree);
    let before = fs::read(tree.shared_config()).unwrap();
    assert_eq!(tree.set(&tree.side, STANDING_TEXT).run().code, Some(0));
    assert_ne!(fs::read(tree.shared_config()).unwrap(), before);
    assert!(tree.clear(&tree.side).run().is_silent());
    assert_eq!(fs::read(tree.shared_config()).unwrap(), before);
    assert!(tree.left_by_set().is_empty());
    let target = format!("{}:refs/tags/new", blob(&tree, "new\n"));
    tree.git(&tree.side, &["push", "-q", "origin", &target]);
    assert_eq!(refs(&tree, &remote), "refs/tags/new\n");
}

#[test]
fn set_leaves_its_hooks_its_config_and_one_include_however_often_it_is_run() {
    let tree = Tree::bounded();
    let first = fs::read(tree.shared_config()).unwrap();
    assert_eq!(tree.set(&tree.side, "Later words.\n").run().code, Some(0));
    assert_eq!(fs::read(tree.shared_config()).unwrap(), first);
    assert_eq!(tree.left_by_set(), LEFT);
    let config = tree.git_folder().join("pod-bounds.gitconfig");
    let named = tree
        .git(
            &tree.main,
            &["config", "--file", text(&config), "--get", "core.hooksPath"],
        )
        .printed;
    assert_eq!(named.trim(), text(&tree.git_folder().join("pod-hooks")));
    assert_eq!(names_in(&tree.git_folder().join("pod-hooks")).len(), 28);
    assert_eq!(tree.says(INCLUDE), ["worktrees/side/pod-bounds.gitconfig"]);
    let config = fs::read_to_string(tree.shared_config()).unwrap();
    let include = "\n[includeIf \"gitdir:./worktrees/side\"]\n\tpath = worktrees/side/pod-bounds.gitconfig\n";
    assert!(config.ends_with(include), "{config}");
}

#[test]
fn set_takes_out_an_include_of_its_own_whose_work_tree_is_gone_and_leaves_every_other() {
    let tree = Tree::unbounded();
    let other = tree.add("other");
    assert_eq!(tree.set(&other, STANDING_TEXT).run().code, Some(0));
    let theirs = (
        "includeIf.gitdir:./worktrees/theirs.path",
        "worktrees/theirs/another.gitconfig",
    );
    let elsewhere = ("includeIf.gitdir:/somewhere/else.path", "/somewhere/else.gitconfig");
    let ours = (GONE, "worktrees/gone/pod-bounds.gitconfig");
    for (key, value) in [ours, theirs, elsewhere] {
        tree.git(&tree.main, &["config", key, value]);
    }
    assert_eq!(tree.set(&tree.side, STANDING_TEXT).run().code, Some(0));
    assert!(tree.says(GONE).is_empty());
    for key in [
        theirs.0,
        elsewhere.0,
        INCLUDE,
        "includeIf.gitdir:./worktrees/other.path",
    ] {
        assert_eq!(tree.says(key).len(), 1, "{key}");
    }
    assert!(tree.clear(&other).run().is_silent());
    assert_eq!(tree.show(&tree.side).run().code, Some(0));
}

#[test]
fn an_include_in_a_form_of_gits_own_is_still_taken_out() {
    let tree = Tree::unbounded();
    let form = |name: &str| {
        format!("[includeIf \"gitdir:./worktrees/{name}\"]\n    path = \"worktrees/{name}/pod-bounds.gitconfig\"\n")
    };
    let config = fs::read_to_string(tree.shared_config()).unwrap();
    fs::write(tree.shared_config(), config.clone() + &form("gone")).unwrap();
    assert_eq!(tree.set(&tree.side, STANDING_TEXT).run().code, Some(0));
    assert!(tree.says(GONE).is_empty());
    fs::write(tree.shared_config(), config + &form("side")).unwrap();
    assert_eq!(tree.show(&tree.side).run().code, Some(0));
    assert!(tree.clear(&tree.side).run().is_silent());
    assert!(tree.says(INCLUDE).is_empty());
}

#[test]
fn clear_leaves_the_shared_config_byte_for_byte_as_it_was_however_it_ended() {
    let endings: [&[u8]; 6] = [
        b"# a note of the owner's\n",
        b"# a note of the owner's",
        b"\n\n",
        b"[pod-test]\n\tkept = yes",
        b"# not text: \xff\xfe",
        b"# not text: \xff\xfe\n",
    ];
    for ending in endings {
        let tree = Tree::unbounded();
        let before = [&fs::read(tree.shared_config()).unwrap(), ending].concat();
        fs::write(tree.shared_config(), &before).unwrap();
        for _ in 0..2 {
            assert_eq!(tree.set(&tree.side, STANDING_TEXT).run().code, Some(0));
        }
        assert_eq!(tree.says(INCLUDE).len(), 1);
        assert!(tree.clear(&tree.side).run().is_silent());
        assert_eq!(fs::read(tree.shared_config()).unwrap(), before);
    }
}

#[test]
fn clear_takes_out_the_runs_lines_alone_where_something_was_written_after_them() {
    let tree = Tree::unbounded();
    let before = fs::read_to_string(tree.shared_config()).unwrap() + "# no line break at the end";
    fs::write(tree.shared_config(), &before).unwrap();
    assert_eq!(tree.set(&tree.side, STANDING_TEXT).run().code, Some(0));
    tree.git(&tree.main, &["config", "branch.side.remote", "origin"]);
    assert!(tree.clear(&tree.side).run().is_silent());
    let now = fs::read_to_string(tree.shared_config()).unwrap();
    assert_eq!(now, before + "\n[branch \"side\"]\n\tremote = origin\n");
}

#[test]
fn a_work_tree_with_an_odd_name_is_bounded_and_cleared() {
    for name in ["an \"odd\" tree", "a back\\slash", "a'quote", "caf\u{e9}", "a.b-c_d"] {
        let tree = Tree::unbounded();
        let odd = tree.add(name);
        let before = fs::read(tree.shared_config()).unwrap();
        let answer = tree.set(&odd, STANDING_TEXT).run();
        assert_eq!(answer.code, Some(0), "{name}: {answer:?}");
        assert_eq!(tree.show(&odd).run().code, Some(0), "{name}");
        assert!(tree.clear(&odd).run().is_silent(), "{name}");
        assert_eq!(fs::read(tree.shared_config()).unwrap(), before, "{name}");
    }
}

#[test]
fn the_mode_of_the_shared_config_is_kept() {
    let tree = Tree::unbounded();
    set_mode(&tree.shared_config(), 0o600);
    assert_eq!(tree.set(&tree.side, STANDING_TEXT).run().code, Some(0));
    assert_eq!(mode_of(&tree.shared_config()), 0o600);
    assert!(tree.clear(&tree.side).run().is_silent());
    assert_eq!(mode_of(&tree.shared_config()), 0o600);
}

fn assert_nothing_was_set(tree: &Tree, answer: Answer, before: &[u8], why: &str) {
    assert_eq!((answer.code, answer.printed.as_str()), (Some(1), ""), "{answer:?}");
    assert!(
        answer.said.starts_with("pod-bounds: ") && answer.said.contains(why),
        "{why}: {answer:?}"
    );
    assert!(answer.said.ends_with(", so nothing was set\n"), "{answer:?}");
    assert_eq!(fs::read(tree.shared_config()).unwrap(), before);
    assert_eq!(tree.left_by_set(), [] as [&str; 0]);
}

#[test]
fn set_leaves_nothing_where_git_cannot_be_started_or_cannot_read_the_work_tree() {
    let tree = Tree::unbounded();
    let before = fs::read(tree.shared_config()).unwrap();
    let own = path_of_a_session();
    let program = std::env::split_paths(&own).last().unwrap();
    let answer = tree.set(&tree.side, STANDING_TEXT).with("PATH", program).run();
    assert_nothing_was_set(
        &tree,
        answer,
        &before,
        "`git` could not be started or a file of the run could not be written (",
    );
    fs::remove_file(tree.git_folder().join("commondir")).unwrap();
    let why = format!("git could not read {} (fatal: ", text(&tree.side));
    assert_nothing_was_set(&tree, tree.set(&tree.side, STANDING_TEXT).run(), &before, &why);
}

#[test]
fn set_leaves_nothing_where_a_config_is_held_by_another_program() {
    let tree = Tree::unbounded();
    let before = fs::read(tree.shared_config()).unwrap();
    let lock = tree.main.join(".git/config.lock");
    fs::write(&lock, "").unwrap();
    let why = format!(
        "the repository's config could not be written: another program holds it, since {} is there",
        text(&lock)
    );
    assert_nothing_was_set(&tree, tree.set(&tree.side, STANDING_TEXT).run(), &before, &why);
    assert!(lock.exists());
    fs::remove_file(&lock).unwrap();
    let own_lock = tree.git_folder().join("pod-bounds.gitconfig.lock");
    fs::write(&own_lock, "").unwrap();
    let answer = tree.set(&tree.side, STANDING_TEXT).run();
    fs::remove_file(&own_lock).unwrap();
    assert_nothing_was_set(
        &tree,
        answer,
        &before,
        "the run's config file could not be written (error: could not lock",
    );
}

#[test]
fn set_leaves_nothing_where_git_would_use_another_hooks_folder_and_puts_back_what_it_took_out() {
    let tree = Tree::unbounded();
    tree.git(&tree.main, &["config", GONE, "worktrees/gone/pod-bounds.gitconfig"]);
    let theirs = tree.with_another_hooks_folder();
    let before = fs::read(tree.shared_config()).unwrap();
    let why = format!(
        "git names {} as the hooks folder of {} and not the run's own, so it would refuse no push",
        text(&theirs),
        text(&tree.side)
    );
    assert_nothing_was_set(&tree, tree.set(&tree.side, STANDING_TEXT).run(), &before, &why);
}

#[test]
fn set_leaves_nothing_where_git_stops_answering_at_the_last_check() {
    let tree = Tree::unbounded();
    let before = fs::read(tree.shared_config()).unwrap();
    let path =
        tree.path_with_a_stand_in_git("case \"$*\" in *--git-path*) echo 'broken on purpose' >&2; exit 3;; esac");
    let answer = tree.set(&tree.side, STANDING_TEXT).with("PATH", path).run();
    assert_nothing_was_set(
        &tree,
        answer,
        &before,
        "git names broken on purpose as the hooks folder of ",
    );
}

#[test]
fn set_leaves_what_was_in_the_way_of_its_marker() {
    let tree = Tree::unbounded();
    let before = fs::read(tree.shared_config()).unwrap();
    fs::create_dir(tree.marker()).unwrap();
    let answer = tree.set(&tree.side, STANDING_TEXT).run();
    assert_eq!(answer.code, Some(1));
    assert!(
        answer
            .said
            .ends_with(&format!("{}), so nothing was set\n", text(&tree.marker()))),
        "{answer:?}"
    );
    assert_eq!(tree.left_by_set(), ["pod-bounds.md"]);
    assert!(tree.marker().is_dir());
    assert_eq!(fs::read(tree.shared_config()).unwrap(), before);
}

#[test]
fn set_refuses_a_work_tree_whose_git_folder_is_outside_the_repository_it_names() {
    let tree = Tree::unbounded();
    let before = fs::read(tree.shared_config()).unwrap();
    for name in ["elsewhere", "main/.git/worktrees/si"] {
        let elsewhere = tree.home.join(name);
        tree.git(&tree.home, &["init", "-q", "--bare", text(&elsewhere)]);
        fs::write(tree.git_folder().join("commondir"), text(&elsewhere)).unwrap();
        let why = format!("{} keeps its git folder outside its repository's", text(&tree.side));
        assert_nothing_was_set(&tree, tree.set(&tree.side, STANDING_TEXT).run(), &before, &why);
        assert!(
            !fs::read_to_string(elsewhere.join("config"))
                .unwrap()
                .contains("includeIf")
        );
    }
}

#[test]
fn a_shared_config_that_is_a_link_stays_a_link_and_the_file_it_leads_to_is_left_as_it_was() {
    let tree = Tree::unbounded();
    let kept = tree.home.join("kept elsewhere/config");
    fs::create_dir(kept.parent().unwrap()).unwrap();
    fs::rename(tree.shared_config(), &kept).unwrap();
    std::os::unix::fs::symlink(&kept, tree.shared_config()).unwrap();
    let before = fs::read(&kept).unwrap();
    assert_nothing_was_set(
        &tree,
        tree.set(&tree.side, STANDING_TEXT).run(),
        &before,
        "as the hooks folder of ",
    );
    assert!(tree.shared_config().is_symlink());
    assert_eq!(names_in(kept.parent().unwrap()), ["config"]);
}

#[test]
fn what_another_program_wrote_in_the_shared_config_meanwhile_is_kept_where_set_is_undone() {
    let tree = Tree::unbounded();
    let before = fs::read(tree.shared_config()).unwrap();
    let config = tree.shared_config();
    let path = tree.path_with_a_stand_in_git(&format!(
        "case \"$*\" in *--git-path*) printf '# meanwhile\\n' >> '{}'; echo /elsewhere; exit 0;; esac",
        text(&config)
    ));
    let answer = tree.set(&tree.side, STANDING_TEXT).with("PATH", path).run();
    let with_theirs = [&before[..], b"# meanwhile\n"].concat();
    assert_nothing_was_set(&tree, answer, &with_theirs, "git names /elsewhere as the hooks folder");
}

#[test]
fn a_step_that_cannot_be_undone_does_not_keep_the_others_from_being_undone() {
    let tree = Tree::unbounded();
    let before = fs::read(tree.shared_config()).unwrap();
    let path = tree.path_with_a_stand_in_git(&format!(
        "case \"$*\" in *--git-path*) chmod 555 '{}'; echo /elsewhere; exit 0;; esac",
        text(&tree.git_folder())
    ));
    let answer = tree.set(&tree.side, STANDING_TEXT).with("PATH", path).run();
    assert_eq!(answer.code, Some(1));
    assert_eq!(fs::read(tree.shared_config()).unwrap(), before);
    assert_eq!(tree.left_by_set(), ["pod-bounds.gitconfig", "pod-hooks"]);
}

#[test]
fn a_second_set_that_is_refused_leaves_the_bounds_the_first_one_set() {
    let held = Tree::bounded();
    fs::write(held.main.join(".git/config.lock"), "").unwrap();
    let misled = Tree::bounded();
    misled.with_another_hooks_folder();
    for tree in [held, misled] {
        let first = fs::read(tree.shared_config()).unwrap();
        assert_eq!(tree.set(&tree.side, "Later words.\n").run().code, Some(1));
        assert_eq!(fs::read(tree.shared_config()).unwrap(), first);
        assert_eq!(tree.says(INCLUDE).len(), 1);
        assert_eq!(tree.left_by_set(), LEFT);
        assert_eq!(fs::read_to_string(tree.marker()).unwrap(), STANDING_TEXT);
    }
}

#[test]
fn a_second_set_that_is_undone_keeps_its_include_and_what_another_program_wrote_meanwhile() {
    let tree = Tree::bounded();
    tree.git(&tree.main, &["config", GONE, "worktrees/gone/pod-bounds.gitconfig"]);
    let path = tree.path_with_a_stand_in_git(&format!(
        "case \"$*\" in *--git-path*) printf '# meanwhile\\n' >> '{}'; echo /elsewhere; exit 0;; esac",
        text(&tree.shared_config())
    ));
    let answer = tree.set(&tree.side, "Later words.\n").with("PATH", path).run();
    assert_eq!(answer.code, Some(1));
    assert_eq!(tree.says(INCLUDE).len(), 1);
    assert!(
        fs::read_to_string(tree.shared_config())
            .unwrap()
            .ends_with("# meanwhile\n")
    );
}

#[test]
fn set_refuses_a_folder_that_shares_the_git_folder_of_its_repository() {
    let tree = Tree::unbounded();
    let before = fs::read(tree.shared_config()).unwrap();
    let plain = tree.home.join("plain");
    fs::create_dir(&plain).unwrap();
    fs::write(plain.join(".git"), "gitdir: ../main/.git\n").unwrap();
    let why = format!(
        "git names {0}/.git/hooks as the hooks folder of {1} and",
        text(&tree.main),
        text(&plain)
    );
    assert_nothing_was_set(&tree, tree.set(&plain, STANDING_TEXT).run(), &before, &why);
    assert!(
        !names_in(&tree.main.join(".git"))
            .iter()
            .any(|name| name.starts_with("pod-"))
    );
}

#[test]
fn a_second_set_that_fails_at_its_marker_or_after_it_leaves_the_text_of_the_first() {
    let tree = Tree::bounded();
    let file = tree.home.join("long.md");
    fs::write(&file, "Later words. ".repeat(1000)).unwrap();
    let mut on_a_full_disk = Command::new("/bin/sh");
    on_a_full_disk
        .arg("-c")
        .arg("trap '' XFSZ; ulimit -f 4; exec \"$@\"")
        .arg("sh")
        .arg(program())
        .args(["set", "--worktree", text(&tree.side), "--text-file", text(&file)])
        .env("PATH", path_of_a_session())
        .env("HOME", &*tree.home);
    let cut_off = Answer::of(output_of(&mut on_a_full_disk, b""));
    tree.git(&tree.main, &["config", GONE, "worktrees/gone/pod-bounds.gitconfig"]);
    tree.path_with_a_stand_in_git(
        "case \"$*\" in *--git-path*) /bin/rm \"$0\"; PATH=/usr/bin:/bin exec git \"$@\";; esac",
    );
    let git_that_goes = std::env::join_paths([&tree.home.join("stand-in"), program().parent().unwrap()]).unwrap();
    let after_it = tree.set(&tree.side, "Later words.\n").with("PATH", git_that_goes).run();
    assert!(after_it.said.contains("`git` could not be started"), "{after_it:?}");
    for answer in [cut_off, after_it] {
        assert_eq!(answer.code, Some(1), "{answer:?}");
        assert!(answer.said.ends_with("so nothing was set\n"), "{answer:?}");
        assert_eq!(fs::read_to_string(tree.marker()).unwrap(), STANDING_TEXT);
        assert_eq!(tree.left_by_set(), LEFT);
    }
}

fn while_the_git_folder_is_held(tree: &Tree, start: Start, meanwhile: impl FnOnce()) -> Answer {
    let held = File::open(tree.git_folder()).unwrap();
    held.lock().unwrap();
    let said = tree.home.join("said");
    fs::write(&said, "").unwrap();
    let started = start.saying_it_in(&said);
    let says_that_it_waits = || fs::read_to_string(&said).unwrap().contains("waits for another");
    let given_up = Instant::now() + Duration::from_secs(10);
    let answer = std::thread::scope(|scope| {
        let waits = scope.spawn(|| started.run());
        while !says_that_it_waits() && !waits.is_finished() && Instant::now() < given_up {
            std::thread::yield_now();
        }
        meanwhile();
        drop(held);
        waits.join().unwrap()
    });
    assert!(says_that_it_waits());
    answer
}

fn is_held_while_git_answers(tree: &Tree, start: Start) -> bool {
    let (asked, go) = (tree.home.join("asked"), tree.home.join("go"));
    let held = std::thread::scope(|scope| {
        let works = scope.spawn(|| start.run());
        while !asked.exists() && !works.is_finished() {
            std::thread::yield_now();
        }
        let held = File::open(tree.git_folder()).unwrap().try_lock_shared();
        fs::write(&go, "").unwrap();
        assert_eq!(works.join().unwrap().code, Some(0));
        held
    });
    fs::remove_file(&asked).unwrap();
    fs::remove_file(&go).unwrap();
    matches!(held, Err(TryLockError::WouldBlock))
}

#[test]
fn set_and_clear_hold_the_git_folder_alone_while_they_ask_git() {
    let tree = Tree::unbounded();
    let home = text(&tree.home);
    let path = tree.path_with_a_stand_in_git(&format!(
        "case \"$*\" in *\"$STOPS_AT\"*) touch '{home}/asked'; until [ -e '{home}/go' ]; do sleep 0.02; done;; esac"
    ));
    let set = tree.set(&tree.side, STANDING_TEXT).with("STOPS_AT", "--git-path");
    assert!(is_held_while_git_answers(&tree, set.with("PATH", &path)));
    let clear = tree.clear(&tree.side).with("STOPS_AT", "--get");
    assert!(is_held_while_git_answers(&tree, clear.with("PATH", &path)));
    assert!(tree.left_by_set().is_empty());
}

#[test]
fn set_and_clear_each_wait_for_one_that_is_under_way() {
    let tree = Tree::unbounded();
    let set = while_the_git_folder_is_held(&tree, tree.set(&tree.side, STANDING_TEXT), || {
        assert!(tree.left_by_set().is_empty());
    });
    assert_eq!(set.code, Some(0));
    assert_eq!(tree.left_by_set(), LEFT);
    let clear = while_the_git_folder_is_held(&tree, tree.clear(&tree.side), || {
        assert_eq!(tree.left_by_set(), LEFT);
    });
    assert_eq!(clear.code, Some(0));
    assert!(tree.left_by_set().is_empty());
}

#[test]
fn a_second_set_puts_its_text_in_the_place_of_the_first_in_one_step() {
    let tree = Tree::bounded();
    let open_since_the_first = tree.home.join("first.md");
    fs::hard_link(tree.marker(), &open_since_the_first).unwrap();
    assert_eq!(tree.set(&tree.side, "Later words.\n").run().code, Some(0));
    assert_eq!(fs::read_to_string(tree.marker()).unwrap(), "Later words.\n");
    assert_eq!(fs::read_to_string(open_since_the_first).unwrap(), STANDING_TEXT);
}
