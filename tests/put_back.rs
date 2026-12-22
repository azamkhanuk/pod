mod common;

use std::fs::{self, File, TryLockError};
use std::os::unix::fs::MetadataExt;
use std::path::Path;
use std::process::Command;

use pod_bounds::run_files::RunFolder;
use pod_bounds::session::put_back;

use common::{
    Answer, STANDING_TEXT, Scratch, Start, Tree, mode_of, names_in, output_of, session_start, set_mode, shell_call,
    text,
};

const HOOKS_OF_GIT: [&str; 28] = [
    "applypatch-msg",
    "commit-msg",
    "fsmonitor-watchman",
    "p4-changelist",
    "p4-post-changelist",
    "p4-pre-submit",
    "p4-prepare-changelist",
    "post-applypatch",
    "post-checkout",
    "post-commit",
    "post-index-change",
    "post-merge",
    "post-receive",
    "post-rewrite",
    "post-update",
    "pre-applypatch",
    "pre-auto-gc",
    "pre-commit",
    "pre-merge-commit",
    "pre-push",
    "pre-rebase",
    "pre-receive",
    "prepare-commit-msg",
    "proc-receive",
    "push-to-checkout",
    "reference-transaction",
    "sendemail-validate",
    "update",
];

fn tree_bound_by_git() -> Tree {
    let tree = Tree::with_a_marker();
    fs::write(tree.git_folder().join("pod-bounds.gitconfig"), "").unwrap();
    assert!(read_call(&tree).is_silent());
    tree
}

fn read_call(tree: &Tree) -> Answer {
    Start::hook(&tree.home, shell_call(&tree.side, "git status")).run()
}

fn push_hook_text(marker: &Path) -> String {
    format!(
        "#!/bin/sh\nprintf '%s\\n' 'Refused by the bounds of this pod run ({}): \
         a push does not leave this machine in a pod run, and here git itself refuses one. \
         The owner'\\''s words: \"it strictly should not, include making any Jira comments or pushing the code. \
         It should only make the local commits\". \
         Commit locally, as the git identity the repository resolves, and stop there. \
         Where this was a write or a push, look for no other way to do it: tell the owner what was refused. \
         Only the owner lifts these bounds.' >&2\nexit 1\n",
        text(marker)
    )
}

const PASS_THROUGH: &str = r#"#!/bin/sh
own='<own>'
folder=
while IFS= read -r path; do
  [ "$path" = "$own" ] || folder=$path
done <<POD
$(git config --type=path --get-all core.hooksPath)
POD
[ -n "$folder" ] || folder=$(git rev-parse --git-common-dir)/hooks
hook=$folder/${0##*/}
[ -f "$hook" ] && [ -x "$hook" ] || exit 0
exec "$hook" "$@"
"#;

#[test]
fn a_hooks_folder_that_is_gone_is_written_with_the_push_hook_and_a_pass_through_for_each_other_name() {
    let tree = tree_bound_by_git();
    let hooks = tree.git_folder().join("pod-hooks");
    assert_eq!(names_in(&hooks), HOOKS_OF_GIT);
    for name in HOOKS_OF_GIT {
        let held = fs::read_to_string(hooks.join(name)).unwrap();
        match name {
            "pre-push" => assert_eq!(held, push_hook_text(&tree.marker())),
            _ => assert_eq!(held, PASS_THROUGH.replace("<own>", text(&hooks)), "{name}"),
        }
        assert_eq!(mode_of(&hooks.join(name)), 0o755, "{name}");
    }
}

#[test]
fn the_push_hook_says_why_and_fails_where_the_path_holds_a_quote() {
    let tree = Tree::unbounded();
    let folder = tree.add("it's here");
    let git_folder = fs::read_to_string(folder.join(".git")).unwrap();
    let git_folder = Path::new(git_folder.trim().strip_prefix("gitdir: ").unwrap()).to_path_buf();
    fs::write(git_folder.join("pod-bounds.md"), STANDING_TEXT).unwrap();
    fs::write(git_folder.join("pod-bounds.gitconfig"), "").unwrap();
    assert!(Start::hook(&tree.home, session_start(&folder)).run().code == Some(0));
    let hook = Answer::of(output_of(&mut Command::new(git_folder.join("pod-hooks/pre-push")), b""));
    assert_eq!((hook.code, hook.printed.as_str()), (Some(1), ""));
    assert!(hook.said.contains(&format!(
        "({}): a push does not leave",
        text(&git_folder.join("pod-bounds.md"))
    )));
    assert!(hook.said.ends_with("Only the owner lifts these bounds.\n"));
    let passed = output_of(
        Command::new(git_folder.join("pod-hooks/pre-commit")).current_dir(&folder),
        b"",
    );
    assert_eq!(passed.status.code(), Some(0));
}

#[test]
fn a_push_hook_that_was_changed_removed_or_can_no_longer_be_run_is_put_back() {
    let tree = tree_bound_by_git();
    let hook = tree.git_folder().join("pod-hooks/pre-push");
    let own = push_hook_text(&tree.marker());
    let changes: [&dyn Fn(); 5] = [
        &|| fs::write(&hook, "#!/bin/sh\nexit 0\n").unwrap(),
        &|| fs::write(&hook, own.replace('\n', "\r\n")).unwrap(),
        &|| fs::write(&hook, b"\xff").unwrap(),
        &|| set_mode(&hook, 0o644),
        &|| fs::remove_file(&hook).unwrap(),
    ];
    for (which, change) in changes.iter().enumerate() {
        change();
        assert!(read_call(&tree).is_silent(), "{which}");
        assert_eq!(fs::read_to_string(&hook).unwrap(), own, "{which}");
        assert_eq!(mode_of(&hook), 0o755, "{which}");
    }
    assert_eq!(names_in(&tree.git_folder().join("pod-hooks")), HOOKS_OF_GIT);
}

#[test]
fn a_push_hook_that_is_the_runs_own_is_not_written_again() {
    let tree = tree_bound_by_git();
    let hook = tree.git_folder().join("pod-hooks/pre-push");
    let before = fs::metadata(&hook).unwrap().ino();
    assert!(read_call(&tree).is_silent());
    assert_eq!(fs::metadata(&hook).unwrap().ino(), before);
}

#[test]
fn a_hook_that_something_else_put_in_the_runs_folder_is_left_when_the_push_hook_is_put_back() {
    let tree = tree_bound_by_git();
    let hooks = tree.git_folder().join("pod-hooks");
    fs::write(hooks.join("pre-commit"), "theirs").unwrap();
    fs::remove_file(hooks.join("commit-msg")).unwrap();
    fs::remove_file(hooks.join("pre-push")).unwrap();
    assert!(read_call(&tree).is_silent());
    assert_eq!(fs::read_to_string(hooks.join("pre-commit")).unwrap(), "theirs");
    assert_eq!(names_in(&hooks), HOOKS_OF_GIT);
}

#[test]
fn the_push_hook_is_put_back_for_any_event_and_for_input_the_hook_cannot_read() {
    let tree = tree_bound_by_git();
    let hook = tree.git_folder().join("pod-hooks/pre-push");
    for input in ["not json".to_string(), session_start(&tree.side), "{}".to_string()] {
        fs::remove_file(&hook).unwrap();
        Start::hook(&tree.home, &input).from(&tree.side).run();
        assert!(hook.exists(), "{input}");
    }
}

#[test]
fn a_call_is_refused_where_the_push_hook_cannot_be_put_back() {
    let tree = tree_bound_by_git();
    let hooks = tree.git_folder().join("pod-hooks");
    fs::write(hooks.join("pre-push"), "changed").unwrap();
    set_mode(&hooks, 0o555);
    let reason = read_call(&tree).reason();
    assert!(
        reason.contains("the push hook could not be put back (Permission denied"),
        "{reason}"
    );
    assert!(
        reason.contains("), so the guard fails closed. The owner's words: "),
        "{reason}"
    );
    let unread = Start::hook(&tree.home, "").from(&tree.side).run().reason();
    assert!(unread.contains("the hook could not read the tool call"), "{unread}");
    assert_eq!(
        Start::hook(&tree.home, session_start(&tree.side)).run().standing_text(),
        STANDING_TEXT
    );
    set_mode(&hooks, 0o755);
    assert_eq!(names_in(&hooks), HOOKS_OF_GIT);
    fs::remove_file(hooks.join("pre-push")).unwrap();
    fs::create_dir(hooks.join("pre-push")).unwrap();
    assert!(
        read_call(&tree)
            .reason()
            .contains("the push hook could not be put back")
    );
    assert_eq!(names_in(&hooks), HOOKS_OF_GIT);
}

#[test]
fn calls_that_arrive_together_after_the_push_hook_was_changed_all_pass() {
    let tree = tree_bound_by_git();
    let hooks = tree.git_folder().join("pod-hooks");
    for _ in 0..5 {
        fs::remove_dir_all(&hooks).unwrap();
        std::thread::scope(|scope| {
            let calls: Vec<_> = (0..12).map(|_| scope.spawn(|| read_call(&tree))).collect();
            for call in calls {
                let answer = call.join().unwrap();
                assert!(answer.is_silent(), "{answer:?}");
            }
        });
        assert_eq!(names_in(&hooks), HOOKS_OF_GIT);
    }
}

#[test]
fn a_git_folder_is_held_alone_until_the_work_is_done() {
    let folder = Scratch::new();
    let run = RunFolder::new(text(&folder).to_string());
    let is_held = || {
        matches!(
            File::open(&*folder).unwrap().try_lock_shared(),
            Err(TryLockError::WouldBlock)
        )
    };
    assert!(run.alone(|| panic!("nothing else holds it"), is_held));
    let held = File::open(&*folder).unwrap();
    held.lock().unwrap();
    assert!(run.alone(|| drop(held), is_held));
}

#[test]
fn the_work_is_done_where_the_git_folder_cannot_be_held() {
    let folder = Scratch::new();
    let run = RunFolder::new(text(&folder.join("gone")).to_string());
    assert!(run.alone(|| panic!("nothing holds it"), || true));
}

#[test]
fn a_call_that_waited_for_clear_puts_no_hook_back() {
    let tree = tree_bound_by_git();
    let hooks = tree.git_folder().join("pod-hooks");
    fs::remove_dir_all(&hooks).unwrap();
    let held = File::open(tree.git_folder()).unwrap();
    held.lock().unwrap();
    let clear_ends = || {
        fs::remove_file(tree.git_folder().join("pod-bounds.gitconfig")).unwrap();
        drop(held);
    };
    put_back(&RunFolder::new(text(&tree.git_folder()).to_string()), clear_ends).unwrap();
    assert!(!tree.git_folder().join("pod-bounds.gitconfig").exists());
    assert!(!hooks.exists());
}

#[test]
fn a_work_tree_bounded_by_a_marker_alone_or_not_at_all_gets_no_hooks_folder() {
    let tree = Tree::with_a_marker();
    assert!(read_call(&tree).is_silent());
    assert!(!tree.git_folder().join("pod-hooks").exists());
    fs::write(tree.git_folder().join("pod-bounds.gitconfig"), "").unwrap();
    fs::remove_file(tree.marker()).unwrap();
    assert!(read_call(&tree).is_silent());
    assert!(!tree.git_folder().join("pod-hooks").exists());
}
