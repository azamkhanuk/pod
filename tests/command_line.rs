mod common;

use std::fs;

use common::{Answer, STANDING_TEXT, Scratch, Start, Tree, names_in, path_of_a_session, set_mode, text};

#[test]
fn set_writes_the_text_in_the_work_trees_git_folder_and_says_where() {
    let tree = Tree::unbounded();
    let answer = tree.set(&tree.side, STANDING_TEXT).run();
    assert_eq!((answer.code, answer.said.as_str()), (Some(0), ""));
    assert_eq!(answer.printed, format!("{}\n", text(&tree.marker())));
    assert_eq!(fs::read_to_string(tree.marker()).unwrap(), STANDING_TEXT);
    assert_eq!(names_in(&tree.side), [".git"]);
    assert_eq!(tree.set(&tree.side, "Later words.\n").run().code, Some(0));
    assert_eq!(fs::read_to_string(tree.marker()).unwrap(), "Later words.\n");
}

#[test]
fn set_keeps_the_words_of_a_text_and_ends_each_line_as_a_mac_does() {
    let tree = Tree::unbounded();
    assert_eq!(tree.set(&tree.side, "one\r\ntwo\rthree \u{e9}\n").run().code, Some(0));
    assert_eq!(fs::read_to_string(tree.marker()).unwrap(), "one\ntwo\nthree \u{e9}\n");
}

fn assert_refused(answer: Answer, words: &str) {
    assert_eq!((answer.code, answer.printed.as_str()), (Some(1), ""), "{answer:?}");
    assert_eq!(answer.said.lines().count(), 1, "{answer:?}");
    assert!(
        answer.said.starts_with("pod-bounds: ") && answer.said.contains(words),
        "{words}: {answer:?}"
    );
}

#[test]
fn set_refuses_a_folder_that_is_no_work_tree_of_its_own() {
    let tree = Tree::unbounded();
    let plain = tree.home.join("plain");
    fs::create_dir(&plain).unwrap();
    for folder in [&plain, &tree.home.join("nowhere"), &tree.home.join("standing.md")] {
        let words = format!("{} is no git work tree, so nothing was set", text(folder));
        assert_refused(tree.set(folder, STANDING_TEXT).run(), &words);
    }
    let words = format!(
        "{} is a main checkout and not a work tree of its own, so nothing was set",
        text(&tree.main)
    );
    assert_refused(tree.set(&tree.main, STANDING_TEXT).run(), &words);
    assert!(!tree.main.join(".git/pod-bounds.md").exists());
}

#[test]
fn a_git_file_that_cannot_be_read_is_said_by_each_command() {
    let tree = Tree::unbounded();
    fs::write(tree.side.join(".git"), b"\xff\xfe").unwrap();
    let words = format!("the git work tree of {} could not be read", text(&tree.side));
    assert_refused(tree.set(&tree.side, STANDING_TEXT).run(), &words);
    assert_refused(tree.show(&tree.side).run(), &words);
    assert_refused(tree.clear(&tree.side).run(), &words);
    fs::write(tree.side.join(".git"), "gitdir: nowhere\n").unwrap();
    assert_refused(
        tree.set(&tree.side, STANDING_TEXT).run(),
        "is no git work tree, so nothing was set",
    );
}

#[test]
fn a_git_file_this_user_may_not_open_is_as_good_as_none() {
    let tree = Tree::bounded();
    set_mode(&tree.side.join(".git"), 0);
    assert_refused(
        tree.set(&tree.side, STANDING_TEXT).run(),
        "is no git work tree, so nothing was set",
    );
    assert_eq!(tree.show(&tree.side).run().printed, "not bounded\n");
    assert!(tree.clear(&tree.side).run().is_silent());
}

#[test]
fn set_refuses_a_text_that_cannot_be_read_or_holds_no_words() {
    let tree = Tree::unbounded();
    let before = fs::read(tree.shared_config()).unwrap();
    let missing = text(&tree.home.join("missing.md")).to_string();
    let command = ["set", "--worktree", text(&tree.side), "--text-file"];
    for file in [missing.as_str(), text(&tree.home)] {
        let answer = tree.command(&[&command[..], &[file]].concat()).run();
        assert_refused(answer, "the text could not be read: ");
    }
    assert_refused(tree.set(&tree.side, b"\xff\xfe").run(), "the text could not be read: ");
    for blank in ["", " \n", "\u{1c}\u{1d}\u{1e}\u{1f} \t\u{b}\u{c}\u{85}\u{a0}\u{3000}"] {
        assert_refused(
            tree.set(&tree.side, blank).run(),
            "standing.md holds no words, so nothing was set",
        );
    }
    assert!(tree.left_by_set().is_empty());
    assert_eq!(fs::read(tree.shared_config()).unwrap(), before);
}

#[test]
fn set_refuses_where_the_folder_of_the_program_is_not_on_the_path() {
    let tree = Tree::unbounded();
    let before = fs::read(tree.shared_config()).unwrap();
    let another = tree.home.join("another plugin/bin");
    fs::create_dir_all(&another).unwrap();
    let own = path_of_a_session();
    let mut folders: Vec<_> = std::env::split_paths(&own).collect();
    folders.pop();
    folders.extend(["".into(), another, tree.home.join("nowhere")]);
    let answer = tree
        .set(&tree.side, STANDING_TEXT)
        .with("PATH", std::env::join_paths(&folders).unwrap())
        .run();
    let words = "the pod plugin is not on in this session, so the bounds would not hold and nothing was set: \
                 install it with `claude plugin install pod@azamkhanuk` and start a new session";
    assert_refused(answer, words);
    assert!(tree.left_by_set().is_empty());
    assert_eq!(fs::read(tree.shared_config()).unwrap(), before);
    let link = tree.home.join("a link");
    std::os::unix::fs::symlink(std::env::split_paths(&own).last().unwrap(), &link).unwrap();
    folders.push(link);
    let answer = tree
        .set(&tree.side, STANDING_TEXT)
        .with("PATH", std::env::join_paths(&folders).unwrap())
        .run();
    assert_eq!(answer.code, Some(0), "{answer:?}");
}

#[test]
fn a_flag_may_be_joined_to_its_value_shortened_or_given_twice() {
    let tree = Tree::bounded();
    let side = text(&tree.side);
    let joined = format!("--worktree={side}");
    let short = format!("--w={side}");
    for words in [
        vec![joined.as_str()],
        vec!["--work", side],
        vec![&short],
        vec!["--worktree", "/", "--worktree", side],
    ] {
        let answer = tree.command(&[&["show"], &words[..]].concat()).run();
        assert_eq!(
            answer.printed,
            format!("bounded {}\n", text(&tree.marker())),
            "{words:?}"
        );
    }
}

#[test]
fn an_empty_folder_means_the_folder_the_program_is_started_in() {
    let tree = Tree::bounded();
    assert_eq!(
        tree.command(&["show", "--worktree", ""]).from(&tree.side).run().code,
        Some(0)
    );
    assert_eq!(
        tree.command(&["show", "--worktree="]).from(&tree.home).run().code,
        Some(1)
    );
    assert_eq!(
        tree.command(&["show", "--worktree", "side/../side/."]).run().code,
        Some(0)
    );
    let answer = tree.command(&["show", "--worktree", ""]).in_a_removed_folder().run();
    assert_refused(answer, "the git work tree of  could not be read");
}

#[test]
fn a_wrong_use_exits_2_and_says_how_the_program_is_used() {
    let tree = Tree::bounded();
    let side = text(&tree.side);
    for (words, why) in [
        (vec!["bind", "--worktree", side], "there is no command `bind`"),
        (vec!["--worktree", side, "show"], "there is no command `--worktree`"),
        (vec![""], "there is no command ``"),
        (vec!["set"], "`--worktree` is missing"),
        (vec!["set", "--worktree", side], "`--text-file` is missing"),
        (vec!["set", "--text-file", "x"], "`--worktree` is missing"),
        (vec!["show"], "`--worktree` is missing"),
        (vec!["show", "--worktree"], "`--worktree` needs a value"),
        (vec!["show", "--worktree", "--worktree"], "`--worktree` needs a value"),
        (vec!["show", "--worktree", side, "more"], "`more` is not known"),
        (
            vec!["show", "--worktree", side, "--text-file", "x"],
            "`--text-file` is not known",
        ),
        (vec!["show", "--", side], "`--` is not known"),
        (vec!["clear", "--all", "--worktree", side], "`--all` is not known"),
        (vec!["clear", "--worktrees", side], "`--worktrees` is not known"),
    ] {
        let answer = tree.command(&words).run();
        assert_eq!((answer.code, answer.printed.as_str()), (Some(2), ""), "{words:?}");
        assert!(answer.said.starts_with("usage: pod-bounds "), "{words:?}: {answer:?}");
        assert!(
            answer.said.ends_with(&format!("\npod-bounds: {why}\n")),
            "{words:?}: {answer:?}"
        );
    }
    assert_eq!(tree.show(&tree.side).run().code, Some(0));
}

#[test]
fn help_is_printed_for_the_program_and_for_each_command() {
    let home = Scratch::new();
    let set = "usage: pod-bounds set --worktree <folder> --text-file <file>\n";
    let show = "usage: pod-bounds show --worktree <folder>\n";
    let clear = "usage: pod-bounds clear --worktree <folder>\n";
    for (words, help) in [
        (vec!["--help"], [set, show, clear].concat()),
        (vec!["-h"], [set, show, clear].concat()),
        (vec!["--he", "show"], [set, show, clear].concat()),
        (vec!["set", "--help"], set.to_string()),
        (vec!["show", "--worktree", "x", "-h"], show.to_string()),
        (vec!["clear", "--help"], clear.to_string()),
    ] {
        let answer = Start::command(&home, &words).run();
        assert_eq!(
            (answer.code, answer.printed, answer.said.as_str()),
            (Some(0), help, ""),
            "{words:?}"
        );
    }
}
