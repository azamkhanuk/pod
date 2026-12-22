mod common;

use std::fs;

use common::{STANDING_TEXT, Scratch, Start, Tree, session_start, set_mode, shell_call, text, tool_call};
use serde_json::json;

const NOT_A_CALL: &str = "the hook could not read the tool call, so it fails closed";

#[test]
fn a_session_that_is_not_bounded_is_told_nothing() {
    let tree = Tree::unbounded();
    let deep = "[".repeat(100_000);
    for input in [
        shell_call(&tree.side, "git push origin main"),
        tool_call(&tree.side, json!("Bash"), json!("git push")),
        session_start(&tree.side),
        String::new(),
        "not json".to_string(),
        " ".repeat(1_000_000),
        deep,
    ] {
        let answer = Start::hook(&tree.home, &input).from(&tree.side).run();
        assert!(answer.is_silent(), "{:.80}: {answer:?}", input);
    }
}

#[test]
fn the_main_checkout_of_a_bounded_work_tree_is_not_bounded() {
    let tree = Tree::with_a_marker();
    assert!(Start::hook(&tree.home, session_start(&tree.main)).run().is_silent());
    assert!(Start::hook(&tree.home, "").from(&tree.main).run().is_silent());
}

#[test]
fn a_hook_started_in_a_removed_folder_says_nothing_where_nothing_is_bounded() {
    let tree = Tree::unbounded();
    for folder in [text(&tree.side), "relative/folder", "a\0b", ""] {
        let input = json!({"hook_event_name": "SessionStart", "cwd": folder}).to_string();
        let answer = Start::hook(&tree.home, input).in_a_removed_folder().run();
        assert!(answer.is_silent(), "{folder:?}: {answer:?}");
    }
}

#[test]
fn a_bounded_session_is_given_the_standing_text_at_its_start() {
    let tree = Tree::with_a_marker();
    let inner = tree.side.join("src/deep");
    fs::create_dir_all(&inner).unwrap();
    for folder in [&tree.side, &inner] {
        assert_eq!(
            Start::hook(&tree.home, session_start(folder)).run().standing_text(),
            STANDING_TEXT
        );
    }
}

#[test]
fn a_marker_whose_lines_end_as_on_windows_is_given_with_plain_line_ends() {
    let tree = Tree::with_a_marker();
    fs::write(tree.marker(), "one\r\ntwo\rthree \u{e9}").unwrap();
    let answer = Start::hook(&tree.home, session_start(&tree.side)).run();
    assert_eq!(answer.standing_text(), "one\ntwo\nthree \u{e9}");
}

#[test]
fn a_marker_that_cannot_be_opened_gives_a_session_nothing() {
    let tree = Tree::with_a_marker();
    set_mode(&tree.marker(), 0);
    assert!(Start::hook(&tree.home, session_start(&tree.side)).run().is_silent());
}

#[test]
fn a_marker_that_is_not_text_is_said_in_one_line() {
    let tree = Tree::with_a_marker();
    fs::write(tree.marker(), b"\xff\xfe").unwrap();
    let answer = Start::hook(&tree.home, session_start(&tree.side)).run();
    assert_eq!((answer.code, answer.printed.as_str()), (Some(1), ""));
    assert_eq!(answer.said.lines().count(), 1);
    assert!(answer.said.contains(text(&tree.marker())), "{answer:?}");
}

#[test]
fn input_that_is_no_call_is_refused_in_a_bounded_session() {
    let tree = Tree::with_a_marker();
    let deep = format!(
        r#"{{"tool_name":"mcp__a__create_b","tool_input":{}{}}}"#,
        "[".repeat(100_000),
        "]".repeat(100_000)
    );
    let not_text = b"{\"tool_name\": \"Bash\xff\"".to_vec();
    let inputs =
        ["", " ", "not json", "[]", "7", "\"text\"", "null", "{} {}", &deep].map(|input| input.as_bytes().to_vec());
    for input in inputs.into_iter().chain([not_text]) {
        let shown = String::from_utf8_lossy(&input[..input.len().min(60)]).into_owned();
        let answer = Start::hook(&tree.home, &input).from(&tree.side).run();
        assert!(answer.reason().contains(NOT_A_CALL), "{shown}: {answer:?}");
        let answer = Start::hook(&tree.home, &input)
            .with("CLAUDE_PROJECT_DIR", &tree.side)
            .run();
        assert!(answer.reason().contains(NOT_A_CALL), "{shown}: {answer:?}");
    }
}

#[test]
fn a_call_that_cannot_be_read_is_refused_where_only_its_own_folder_is_bounded() {
    let tree = Tree::with_a_marker();
    let deep = format!("{}{}", "[".repeat(200), "]".repeat(200));
    for odd in [r#""half a pair \ud83d""#, "NaN", "Infinity", "1e999", &deep] {
        let call = |folder| {
            format!(
                r#"{{"hook_event_name":"PreToolUse","tool_name":"Bash","tool_input":{{"command":"gh pr create","x":{odd}}},"cwd" : {}}}"#,
                json!(text(folder))
            )
        };
        let refused = Start::hook(&tree.home, call(&tree.side)).run();
        assert!(
            refused.reason().contains("the hook could not read the tool call"),
            "{odd:.40}"
        );
        assert!(Start::hook(&tree.home, call(&tree.main)).run().is_silent(), "{odd:.40}");
    }
    let named_in_a_text = json!(format!(r#""cwd": {}"#, json!(text(&tree.side))));
    let quoted = format!(
        r#"{{"cwd": {}, "x": {named_in_a_text}, "y": NaN}}"#,
        json!(text(&tree.main))
    );
    assert!(Start::hook(&tree.home, quoted).run().is_silent());
}

#[test]
fn a_refusal_names_the_marker_and_gives_the_owners_words() {
    let tree = Tree::with_a_marker();
    let reason = Start::hook(&tree.home, "").from(&tree.side).run().reason();
    let marker = format!("Refused by the bounds of this pod run ({}): ", text(&tree.marker()));
    assert!(reason.starts_with(&marker), "{reason}");
    for words in [
        "The owner's words: \"it strictly should not, include making any Jira comments or pushing the code. ",
        "It should only make the local commits\". Commit locally, as the git identity the repository resolves, ",
        "look for no other way to do it: tell the owner what was refused.",
    ] {
        assert!(reason.contains(words), "{reason}");
    }
}

#[test]
fn an_event_the_hook_is_not_about_is_told_nothing() {
    let tree = Tree::with_a_marker();
    for event in [json!("Stop"), json!(""), json!(null), json!(7)] {
        let call = json!({"hook_event_name": event, "tool_name": "Bash", "tool_input": {"command": "git push"}, "cwd": text(&tree.side)});
        assert!(Start::hook(&tree.home, call.to_string()).run().is_silent(), "{call}");
    }
}

#[test]
fn the_project_comes_first_then_the_folder_of_the_program_and_the_calls_own_last() {
    let tree = Tree::with_a_marker();
    let (project, started) = (tree.add("project"), tree.add("started"));
    fs::write(tree.git_folder_of("project").join("pod-bounds.md"), "project").unwrap();
    fs::write(tree.git_folder_of("started").join("pod-bounds.md"), "started").unwrap();
    let start = || Start::hook(&tree.home, session_start(&tree.side));
    assert_eq!(
        start()
            .from(&started)
            .with("CLAUDE_PROJECT_DIR", &project)
            .run()
            .standing_text(),
        "project"
    );
    assert_eq!(
        start()
            .from(&started)
            .with("CLAUDE_PROJECT_DIR", "")
            .run()
            .standing_text(),
        "started"
    );
    assert_eq!(start().run().standing_text(), STANDING_TEXT);
}

#[test]
fn a_call_that_names_no_folder_is_judged_by_the_folder_the_hook_runs_in() {
    let tree = Tree::with_a_marker();
    for folder in [
        json!(null),
        json!(""),
        json!(["x"]),
        json!(7),
        json!("a\0b"),
        json!("no/such/folder"),
    ] {
        let start = json!({"hook_event_name": "SessionStart", "cwd": folder}).to_string();
        let answer = Start::hook(&tree.home, &start).from(&tree.side).run();
        assert_eq!(answer.standing_text(), STANDING_TEXT, "{start}");
    }
}

#[test]
fn a_hook_started_in_a_removed_folder_still_finds_the_calls_own_folder_and_the_project() {
    let tree = Tree::with_a_marker();
    let answer = Start::hook(&tree.home, session_start(&tree.side))
        .in_a_removed_folder()
        .run();
    assert_eq!(answer.standing_text(), STANDING_TEXT);
    for folder in [json!(7), json!("relative/folder"), json!("a\0b")] {
        let start = json!({"hook_event_name": "SessionStart", "cwd": folder}).to_string();
        let start = Start::hook(&tree.home, &start).with("CLAUDE_PROJECT_DIR", &tree.side);
        assert_eq!(start.in_a_removed_folder().run().standing_text(), STANDING_TEXT);
    }
}

#[test]
fn a_folder_whose_git_file_cannot_be_read_is_passed_over_and_the_next_is_looked_at() {
    let tree = Tree::with_a_marker();
    let broken = tree.home.join("broken");
    fs::create_dir(&broken).unwrap();
    fs::write(broken.join(".git"), b"\xff\xfe").unwrap();
    let start = |folder| {
        Start::hook(&tree.home, session_start(folder))
            .with("CLAUDE_PROJECT_DIR", &broken)
            .run()
    };
    assert_eq!(start(&tree.side).standing_text(), STANDING_TEXT);
    assert!(start(&broken).is_silent());
}

#[test]
fn a_git_file_that_names_no_folder_ends_the_search_of_the_folders_above_it() {
    let tree = Tree::with_a_marker();
    let inner = tree.side.join("inner");
    fs::create_dir(&inner).unwrap();
    let git_file = inner.join(".git");
    let is_silent = || Start::hook(&tree.home, session_start(&inner)).run().is_silent();
    assert!(!is_silent());
    fs::write(&git_file, "not a git file\n").unwrap();
    assert!(is_silent());
    fs::write(&git_file, "gitdir: x\n").unwrap();
    set_mode(&git_file, 0);
    assert!(is_silent());
    fs::remove_file(&git_file).unwrap();
    std::os::unix::fs::symlink("nowhere", &git_file).unwrap();
    assert!(is_silent());
}

#[test]
fn a_git_file_may_end_its_line_as_windows_does_and_name_a_folder_from_its_own() {
    let tree = Tree::with_a_marker();
    let named = "gitdir:  ../main/./.git/worktrees/../worktrees/side \r\nmore\n";
    fs::write(tree.side.join(".git"), named).unwrap();
    let reason = Start::hook(&tree.home, "").from(&tree.side).run().reason();
    assert!(reason.contains(&format!("({})", text(&tree.marker()))), "{reason}");
}

#[test]
fn a_folder_that_holds_a_git_folder_of_its_own_is_bounded_by_a_marker_in_it() {
    let tree = Tree::unbounded();
    fs::write(tree.main.join(".git/pod-bounds.md"), STANDING_TEXT).unwrap();
    assert_eq!(
        Start::hook(&tree.home, session_start(&tree.main)).run().standing_text(),
        STANDING_TEXT
    );
    let elsewhere = Scratch::new();
    assert!(Start::hook(&elsewhere, session_start(&elsewhere)).run().is_silent());
}
