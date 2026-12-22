mod common;

use std::fs;
use std::path::Path;
use std::process::Command;

use common::{Answer, STANDING_TEXT, Start, Tree, output_of, path_of_a_session, shell_call, text};

const REPO: &str = env!("CARGO_MANIFEST_DIR");

fn python(tree: &Tree, words: &[&str], input: &str) -> Answer {
    let mut command = Command::new("/usr/bin/python3");
    command
        .arg("-I")
        .arg(format!("{REPO}/hooks/pod-bounds.py"))
        .args(words)
        .current_dir(&*tree.home)
        .env_clear();
    command
        .env("PATH", format!("{}:{REPO}/bin", path_of_a_session().to_str().unwrap()))
        .env("HOME", &*tree.home);
    Answer::of(output_of(&mut command, input.as_bytes()))
}

fn files_of_a_run(git_folder: &Path) -> Vec<Vec<u8>> {
    [
        "pod-bounds.md",
        "pod-bounds.gitconfig",
        "pod-hooks/pre-push",
        "pod-hooks/pre-commit",
    ]
    .map(|name| fs::read(git_folder.join(name)).unwrap())
    .to_vec()
}

#[test]
fn a_work_tree_bounded_by_one_version_is_held_shown_and_cleared_by_the_other() {
    let tree = Tree::unbounded();
    let before = fs::read(tree.shared_config()).unwrap();
    let theirs = tree.add("theirs");
    let file = tree.home.join("standing.md");
    assert_eq!(tree.set(&tree.side, STANDING_TEXT).run().code, Some(0));
    let set = python(
        &tree,
        &["set", "--worktree", text(&theirs), "--text-file", text(&file)],
        "",
    );
    assert_eq!(set.code, Some(0), "{set:?}");
    for (folder, name) in [(&tree.side, "side"), (&theirs, "theirs")] {
        let before = files_of_a_run(&tree.git_folder_of(name));
        let push = shell_call(folder, "git push");
        let reason = Start::hook(&tree.home, &push).run().reason();
        assert_eq!(reason, python(&tree, &[], &push).reason());
        assert_eq!(files_of_a_run(&tree.git_folder_of(name)), before);
        let shown = tree.show(folder).run();
        let shown_by_python = python(&tree, &["show", "--worktree", text(folder)], "");
        assert_eq!((shown.code, &shown.printed), (Some(0), &shown_by_python.printed));
    }
    assert!(python(&tree, &["clear", "--worktree", text(&tree.side)], "").is_silent());
    assert!(tree.clear(&theirs).run().is_silent());
    assert_eq!(fs::read(tree.shared_config()).unwrap(), before);
    assert!(tree.left_by_set().is_empty());
}
