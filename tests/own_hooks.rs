mod common;

use std::fs;
use std::path::{Path, PathBuf};

use common::{Answer, STANDING_TEXT, Tree, names_in, set_mode, text};

const GIVEN: &str = "what the hook is given";

fn write_hook(tree: &Tree, folder: &Path, name: &str, code: i32) -> PathBuf {
    fs::create_dir_all(folder).unwrap();
    let seen = tree.home.join(format!("{name}.seen"));
    let script = format!(
        "#!/bin/sh\nprintf '%s\\n' \"$0\" \"$@\" > '{seen}'\ncat >> '{seen}'\nexit {code}\n",
        seen = text(&seen)
    );
    fs::write(folder.join(name), script).unwrap();
    set_mode(&folder.join(name), 0o755);
    seen
}

fn run_hook(tree: &Tree, folder: &Path, name: &str, words: &[&str]) -> Answer {
    let given = tree.home.join("given.txt");
    fs::write(&given, format!("{GIVEN}\n")).unwrap();
    let from = format!("--to-stdin={}", text(&given));
    let hook = ["hook", "run", "--allow-unknown-hook-name", &from, name, "--"];
    tree.try_git(folder, &[&hook[..], words].concat(), "")
}

fn lines_of(seen: &Path) -> Vec<String> {
    fs::read_to_string(seen).unwrap().lines().map(str::to_string).collect()
}

#[test]
fn a_hook_in_the_default_folder_runs_with_its_arguments_its_input_and_its_exit_code() {
    let tree = Tree::bounded();
    let own = tree.main.join(".git/hooks");
    let seen = write_hook(&tree, &own, "commit-msg", 3);
    let answer = run_hook(&tree, &tree.side, "commit-msg", &["one", "two words"]);
    assert_eq!(answer.code, Some(3), "{answer:?}");
    let ran = lines_of(&seen);
    assert_eq!(Path::new(&ran[0]).canonicalize().unwrap(), own.join("commit-msg"));
    assert_eq!(ran[1..], ["one", "two words", GIVEN]);
}

#[test]
fn a_hook_in_a_folder_the_repository_names_after_the_bounds_were_set_runs_too() {
    let tree = Tree::bounded();
    let theirs = tree.home.join("their hooks");
    write_hook(&tree, &tree.main.join(".git/hooks"), "pre-commit", 9);
    let seen = write_hook(&tree, &theirs, "pre-commit", 4);
    tree.git(&tree.main, &["config", "core.hooksPath", text(&theirs)]);
    assert_eq!(run_hook(&tree, &tree.side, "pre-commit", &["one"]).code, Some(4));
    assert_eq!(lines_of(&seen), [text(&theirs.join("pre-commit")), "one", GIVEN]);
}

#[test]
fn where_more_than_one_hooks_folder_is_named_the_one_git_reads_last_is_the_repositorys() {
    let tree = Tree::unbounded();
    let (owners, repositorys) = (
        tree.home.join("the owner's hooks"),
        tree.home.join("the repository's hooks"),
    );
    write_hook(&tree, &owners, "pre-commit", 8);
    write_hook(&tree, &owners, "only-the-owners", 0);
    let seen = write_hook(&tree, &repositorys, "pre-commit", 4);
    write_hook(&tree, &repositorys, "only-the-repositorys", 0);
    tree.git(&tree.main, &["config", "--global", "core.hooksPath", text(&owners)]);
    tree.git(&tree.main, &["config", "core.hooksPath", text(&repositorys)]);
    for _ in 0..2 {
        assert_eq!(tree.set(&tree.side, STANDING_TEXT).run().code, Some(0));
        let names = names_in(&tree.git_folder().join("pod-hooks"));
        assert!(names.contains(&"only-the-repositorys".to_string()), "{names:?}");
        assert!(!names.contains(&"only-the-owners".to_string()), "{names:?}");
        assert_eq!(run_hook(&tree, &tree.side, "pre-commit", &["one"]).code, Some(4));
        assert_eq!(lines_of(&seen), [text(&repositorys.join("pre-commit")), "one", GIVEN]);
        fs::remove_dir_all(tree.git_folder().join("pod-hooks")).unwrap();
        fs::create_dir(tree.git_folder().join("pod-hooks")).unwrap();
    }
}

#[test]
fn a_hooks_folder_inside_the_working_tree_is_found_from_a_folder_inside_it() {
    let tree = Tree::unbounded();
    let seen = write_hook(&tree, &tree.side.join(".husky/_"), "pre-commit", 5);
    write_hook(&tree, &tree.side.join(".husky/_"), "a-check-of-theirs", 6);
    tree.git(&tree.main, &["config", "core.hooksPath", ".husky/_"]);
    let inner = tree.side.join("inner");
    fs::create_dir(&inner).unwrap();
    assert_eq!(tree.set(&inner, STANDING_TEXT).run().code, Some(0));
    assert_eq!(run_hook(&tree, &inner, "pre-commit", &[]).code, Some(5));
    assert_eq!(lines_of(&seen)[1..], [GIVEN]);
    assert_eq!(run_hook(&tree, &inner, "a-check-of-theirs", &[]).code, Some(6));
}

#[test]
fn a_name_with_no_hook_that_can_be_run_exits_0() {
    let tree = Tree::bounded();
    assert!(run_hook(&tree, &tree.side, "post-checkout", &["a", "b", "1"]).is_silent());
    let own = tree.main.join(".git/hooks");
    let seen = write_hook(&tree, &own, "post-merge", 3);
    set_mode(&own.join("post-merge"), 0o644);
    assert_eq!(run_hook(&tree, &tree.side, "post-merge", &["0"]).code, Some(0));
    assert!(!seen.exists());
}

#[test]
fn a_hook_under_a_name_of_the_repositorys_own_gets_a_pass_through_and_nothing_else_does() {
    let tree = Tree::unbounded();
    let own = tree.main.join(".git/hooks");
    let seen = write_hook(&tree, &own, "their-own-check", 6);
    write_hook(&tree, &own, "pre-commit.sample", 0);
    fs::create_dir_all(own.join("a-folder")).unwrap();
    fs::write(own.join("notes.txt"), "not a hook\n").unwrap();
    assert_eq!(tree.set(&tree.side, STANDING_TEXT).run().code, Some(0));
    let names = names_in(&tree.git_folder().join("pod-hooks"));
    assert_eq!(names.len(), 29, "{names:?}");
    assert_eq!(run_hook(&tree, &tree.side, "their-own-check", &["one"]).code, Some(6));
    assert_eq!(lines_of(&seen)[1..], ["one", GIVEN]);
}

#[test]
fn the_repositorys_own_push_hook_does_not_run_in_a_bounded_work_tree() {
    let tree = Tree::unbounded();
    let seen = write_hook(&tree, &tree.main.join(".git/hooks"), "pre-push", 0);
    assert_eq!(tree.set(&tree.side, STANDING_TEXT).run().code, Some(0));
    let answer = run_hook(&tree, &tree.side, "pre-push", &["origin", "somewhere"]);
    assert_eq!(answer.code, Some(1));
    assert!(
        answer.said.contains("a push does not leave this machine in a pod run"),
        "{answer:?}"
    );
    assert!(!seen.exists());
}
