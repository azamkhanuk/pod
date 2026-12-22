mod common;

use std::fs;

use common::{Answer, STANDING_TEXT, Tree, set_mode, text};

const INCLUDE: &str = "includeIf.gitdir:./worktrees/side.path";
const LEFT: [&str; 3] = ["pod-bounds.gitconfig", "pod-bounds.md", "pod-hooks"];

fn assert_shown(tree: &Tree, answer: &Answer, why: &str) {
    let marker = tree.marker();
    let shown = format!(
        "bounded {}\ngit refuses no push here: {why}. Run `set` again.\n",
        text(&marker)
    );
    assert_eq!(
        (answer.code, answer.printed.as_str(), answer.said.as_str()),
        (Some(1), shown.as_str(), "")
    );
}

#[test]
fn show_says_whether_a_work_tree_is_bounded() {
    let tree = Tree::bounded();
    let answer = tree.show(&tree.side).run();
    assert_eq!(
        (answer.code, answer.printed),
        (Some(0), format!("bounded {}\n", text(&tree.marker())))
    );
    assert!(tree.clear(&tree.side).run().is_silent());
    for folder in [
        &tree.side,
        &tree.main,
        &tree.home.to_path_buf(),
        &tree.home.join("nowhere"),
    ] {
        let answer = tree.show(folder).run();
        assert_eq!(
            (answer.code, answer.printed.as_str(), answer.said.as_str()),
            (Some(1), "not bounded\n", "")
        );
    }
}

#[test]
fn show_says_why_git_refuses_no_push() {
    let tree = Tree::bounded();
    let path = tree.path_with_a_stand_in_git("echo 'broken on purpose' >&2; exit 3");
    assert_shown(
        &tree,
        &tree.show(&tree.side).with("PATH", path).run(),
        "broken on purpose",
    );
    let answer = tree.show(&tree.side).with("PATH", &*tree.home).run();
    assert!(
        answer
            .printed
            .contains("git refuses no push here: `git` could not be started ("),
        "{answer:?}"
    );
    tree.git(&tree.main, &["config", "--unset-all", INCLUDE]);
    let default = tree.main.join(".git/hooks");
    let names = |folder: &str| format!("it names {folder} as the hooks folder, and not the run's own");
    assert_shown(&tree, &tree.show(&tree.side).run(), &names(text(&default)));
    let theirs = tree.with_another_hooks_folder();
    assert_shown(&tree, &tree.show(&tree.side).run(), &names(text(&theirs)));
}

#[test]
fn each_command_takes_a_folder_inside_the_work_tree_as_the_work_tree() {
    let tree = Tree::unbounded();
    let inner = tree.side.join("src/deep");
    fs::create_dir_all(&inner).unwrap();
    assert_eq!(tree.set(&inner, STANDING_TEXT).run().code, Some(0));
    assert_eq!(tree.left_by_set(), LEFT);
    assert_eq!(tree.show(&inner).run().code, Some(0));
    assert!(tree.clear(&inner).run().is_silent());
    assert!(tree.left_by_set().is_empty());
    assert!(tree.says(INCLUDE).is_empty());
}

#[test]
fn clear_is_quiet_where_nothing_is_set() {
    let tree = Tree::unbounded();
    fs::write(tree.main.join(".git/config.lock"), "").unwrap();
    assert!(tree.clear(&tree.side).run().is_silent());
    fs::remove_file(tree.main.join(".git/config.lock")).unwrap();
    set_mode(&tree.git_folder(), 0o555);
    assert!(tree.clear(&tree.side).run().is_silent());
    set_mode(&tree.git_folder(), 0o755);
    assert_eq!(tree.set(&tree.side, STANDING_TEXT).run().code, Some(0));
    let before = fs::read(tree.shared_config()).unwrap();
    for folder in [&tree.main, &tree.home.to_path_buf()] {
        assert!(tree.clear(folder).run().is_silent());
    }
    assert_eq!(fs::read(tree.shared_config()).unwrap(), before);
    assert_eq!(tree.left_by_set(), LEFT);
}

#[test]
fn clear_takes_out_what_is_left_of_a_run_whose_marker_is_gone() {
    let tree = Tree::bounded();
    fs::remove_file(tree.marker()).unwrap();
    assert!(tree.clear(&tree.side).run().is_silent());
    assert!(tree.left_by_set().is_empty());
    assert!(tree.says(INCLUDE).is_empty());
}

#[test]
fn clear_says_so_for_a_folder_that_is_not_there() {
    let tree = Tree::bounded();
    let mistyped = tree.home.join("side-mistyped");
    let answer = tree.clear(&mistyped).run();
    let words = format!("pod-bounds: {} is no folder, so nothing was cleared\n", text(&mistyped));
    assert_eq!((answer.code, answer.said), (Some(1), words));
    assert_eq!(tree.left_by_set(), LEFT);
}

fn assert_still_bounded(tree: &Tree, answer: Answer, why: &str) {
    let end = format!("so {} is still bounded and nothing was removed\n", text(&tree.side));
    assert_eq!((answer.code, answer.printed.as_str()), (Some(1), ""), "{answer:?}");
    assert!(
        answer.said.starts_with("pod-bounds: ") && answer.said.contains(why),
        "{why}: {answer:?}"
    );
    assert!(answer.said.ends_with(&end), "{answer:?}");
    assert_eq!(tree.left_by_set(), LEFT);
    assert_eq!(tree.says(INCLUDE).len(), 1);
    assert_eq!(tree.show(&tree.side).run().code, Some(0));
}

#[test]
fn clear_removes_nothing_where_the_include_cannot_be_taken_out() {
    let tree = Tree::bounded();
    let taken_out = "the run's include could not be taken out of the repository's config (";
    let lock = tree.main.join(".git/config.lock");
    fs::write(&lock, "").unwrap();
    let answer = tree.clear(&tree.side).run();
    fs::remove_file(&lock).unwrap();
    assert_still_bounded(
        &tree,
        answer,
        &format!("{taken_out}another program holds it, since {} is there), ", text(&lock)),
    );
    let started = format!("{taken_out}`git` could not be started or the config could not be written (");
    let answer = tree.clear(&tree.side).with("PATH", &*tree.home).run();
    assert_still_bounded(&tree, answer, &started);
    set_mode(&tree.main.join(".git"), 0o555);
    let answer = tree.clear(&tree.side).run();
    set_mode(&tree.main.join(".git"), 0o755);
    assert_still_bounded(&tree, answer, &format!("{started}Permission denied"));
    set_mode(&tree.git_folder(), 0o555);
    let answer = tree.clear(&tree.side).run();
    set_mode(&tree.git_folder(), 0o755);
    assert_still_bounded(
        &tree,
        answer,
        &format!("{} cannot be written to, ", text(&tree.git_folder())),
    );
}

#[test]
fn clear_removes_nothing_where_git_still_reads_the_include_and_will_not_unset_it() {
    for (end, why) in [
        ("exit 5", "(git config exited 5)"),
        ("echo 'broken on purpose' >&2; exit 5", "(broken on purpose)"),
        ("kill -9 $$", "(git config exited -1)"),
    ] {
        let tree = Tree::bounded();
        let script = format!("case \"$*\" in *--unset-all*) {end};; *\"--get include\"*) exit 0;; esac");
        let path = tree.path_with_a_stand_in_git(&script);
        let answer = tree.clear(&tree.side).with("PATH", path).run();
        assert_eq!(answer.code, Some(1));
        assert!(answer.said.contains(why), "{answer:?}");
        assert_eq!(tree.left_by_set(), LEFT);
    }
}

#[test]
fn clear_says_what_is_left_and_keeps_the_marker_where_the_runs_hooks_cannot_be_removed() {
    let tree = Tree::bounded();
    let hooks = tree.git_folder().join("pod-hooks");
    set_mode(&hooks, 0o555);
    let answer = tree.clear(&tree.side).run();
    let words = format!(
        "pod-bounds: the run's include is out of the repository's config, so git itself refuses no push from {} now, \
         and what is left of the run there could not be removed (Permission denied",
        text(&tree.side)
    );
    assert_eq!(answer.code, Some(1));
    assert!(answer.said.starts_with(&words), "{answer:?}");
    assert!(tree.says(INCLUDE).is_empty());
    assert_eq!(tree.left_by_set(), LEFT);
    assert!(tree.show(&tree.side).run().printed.contains("git refuses no push"));
}

#[test]
fn clear_removes_a_hooks_folder_that_is_a_link_and_leaves_the_folder_it_leads_to() {
    let tree = Tree::bounded();
    let elsewhere = tree.home.join("hooks-elsewhere");
    let hooks = tree.git_folder().join("pod-hooks");
    fs::rename(&hooks, &elsewhere).unwrap();
    std::os::unix::fs::symlink(&elsewhere, &hooks).unwrap();
    assert!(tree.clear(&tree.side).run().is_silent());
    assert!(tree.left_by_set().is_empty());
    assert!(elsewhere.join("pre-push").is_file());
}
