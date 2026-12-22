mod common;

use std::process::Command;
use std::time::{Duration, Instant};

use common::{Answer, Start, Tree, output_of, path_of_a_session, say_not_tried, shell_call, text, tool_call};
use serde_json::{Value, json};

const NOT_READ: &str = "the guard could not read this call, so it fails closed";

#[test]
fn a_push_is_refused_with_what_to_do_instead() {
    let tree = Tree::with_a_marker();
    let reason = Start::hook(&tree.home, shell_call(&tree.side, "git push"))
        .run()
        .reason();
    let why = "): a push does not leave this machine in a pod run, and a push named inside another command is refused too, \
               so reword a command that only names one, or give a commit its message in a file. The owner's words: ";
    assert!(reason.contains(why), "{reason}");
}

#[test]
fn a_write_through_a_program_is_refused_with_how_to_read_and_to_reword() {
    let tree = Tree::with_a_marker();
    for (program, command) in [
        ("gh", "gh pr create"),
        ("acli", "acli jira workitem edit"),
        ("az", "az repos pr create"),
    ] {
        let reason = Start::hook(&tree.home, shell_call(&tree.side, command)).run().reason();
        let why = format!(
            "): a call of `{program}` is let through only where it is a known read: \
             read a ticket or a pull request with `context-central fetch`, \
             and reword a command that only names the program. The owner's words: "
        );
        assert!(reason.contains(&why), "{reason}");
    }
}

fn commands_the_installed_gh_lists(tree: &Tree) -> Vec<String> {
    let mut help = Command::new("gh");
    help.arg("help").env_clear().env("HOME", &*tree.home);
    let listed = Answer::of(output_of(help.env("PATH", path_of_a_session()), b"")).printed;
    let mut is_of_commands = false;
    let mut names = Vec::new();
    for line in listed.lines().filter(|line| !line.is_empty()) {
        if !line.starts_with(' ') {
            is_of_commands = ["CORE COMMANDS", "GITHUB ACTIONS COMMANDS", "ADDITIONAL COMMANDS"].contains(&line.trim());
        } else if let (true, Some((name, _))) = (is_of_commands, line.split_once(':')) {
            names.push(name.trim().to_string());
        }
    }
    names
}

#[test]
fn a_write_through_each_command_the_installed_gh_lists_is_refused() {
    let has_gh = std::env::split_paths(&path_of_a_session()).any(|folder| folder.join("gh").is_file());
    if !has_gh {
        say_not_tried("gh is not installed on this machine");
        return;
    }
    let tree = Tree::with_a_marker();
    let names = commands_the_installed_gh_lists(&tree);
    assert!(names.len() > 20 && names.iter().any(|name| name == "pr"), "{names:?}");
    let writes = names.iter().filter_map(|name| match name.as_str() {
        "search" | "status" => None,
        "api" => Some("sudo gh api -X POST x".to_string()),
        _ => Some(format!("sudo gh {name} create x")),
    });
    let is_refused = |write: &String| {
        let answer = Start::hook(&tree.home, shell_call(&tree.side, write)).run();
        answer.printed.contains("a call of `gh`")
    };
    let let_through: Vec<String> = writes.filter(|write| !is_refused(write)).collect();
    assert!(let_through.is_empty(), "{let_through:?}");
}

#[test]
fn a_servers_tool_is_judged_by_its_name_alone() {
    let tree = Tree::with_a_marker();
    for input in [
        json!({"issue": "K-1"}),
        json!({"command": "git push"}),
        json!({}),
        json!([]),
        json!(null),
        json!("x"),
    ] {
        let ask = |tool| Start::hook(&tree.home, tool_call(&tree.side, json!(tool), input.clone())).run();
        let reason = ask("mcp__tracker__create_issue").reason();
        let why = "): a tool of a server is let through only where its name says that it reads, \
                   and that of `mcp__tracker__create_issue` does not: read with another tool, \
                   or read a ticket or a pull request with `context-central fetch`. The owner's words: ";
        assert!(reason.contains(why), "{reason}");
        assert!(ask("mcp__tracker__get_issue").is_silent(), "{input}");
    }
}

#[test]
fn a_call_that_cannot_be_judged_is_refused_with_a_reason_of_its_own() {
    let tree = Tree::with_a_marker();
    for (tool, input) in [
        (json!("Bash"), json!(null)),
        (json!("Bash"), json!(7)),
        (json!("Bash"), json!("git status")),
        (json!("Bash"), json!(["git", "status"])),
        (json!("Bash"), json!({"command": ["git", "status"]})),
        (json!("Bash"), json!({"command": 7})),
        (json!("Bash"), json!({"command": null})),
        (json!("REPL"), json!({"command": "ls", "code": ["x"]})),
        (json!(7), json!({"command": "ls"})),
        (json!(["Bash"]), json!({"command": "ls"})),
        (json!("Bash"), json!({"command": "echo \"$(".repeat(5000)})),
    ] {
        let call = tool_call(&tree.side, tool, input);
        assert!(
            Start::hook(&tree.home, &call).run().reason().contains(NOT_READ),
            "{:.200}",
            call
        );
    }
    let call = json!({"hook_event_name": "PreToolUse", "tool_name": "Bash", "cwd": text(&tree.side)});
    assert!(
        Start::hook(&tree.home, call.to_string())
            .run()
            .reason()
            .contains(NOT_READ)
    );
}

#[test]
fn a_field_is_judged_wherever_it_is_and_whatever_the_tool_is_called() {
    let tree = Tree::with_a_marker();
    for (tool, input) in [
        (json!("Monitor"), json!({"command": "git -C . push"})),
        (json!("REPL"), json!({"command": "git -C . push"})),
        (json!("REPL"), json!({"code": "$(git -C . push)"})),
        (json!("Bash"), json!({"command": "ls", "code": "git -C . push"})),
        (json!("Bash"), json!({"command": "git -C . push", "code": "ls"})),
        (json!("Bash"), json!({"command": "git -C . push", "code": 7})),
        (json!(""), json!({"command": "git -C . push"})),
        (json!(null), json!({"command": "git -C . push"})),
    ] {
        let call = tool_call(&tree.side, tool, input);
        assert!(
            Start::hook(&tree.home, &call)
                .run()
                .reason()
                .contains("a push does not leave"),
            "{call}"
        );
    }
}

#[test]
fn a_call_with_nothing_to_refuse_passes() {
    let tree = Tree::with_a_marker();
    for (tool, input) in [
        ("Bash", json!({"command": "git commit -m done"})),
        ("Bash", json!({"command": "gh pr view 7"})),
        ("Monitor", json!({"command": "git status"})),
        ("REPL", json!({"code": "gh my-extension create x"})),
        ("Bash", json!({})),
        ("Bash", json!({"description": "git push"})),
    ] {
        let call = tool_call(&tree.side, json!(tool), input);
        assert!(Start::hook(&tree.home, &call).run().is_silent(), "{call}");
    }
}

#[test]
fn a_session_that_is_not_bounded_is_refused_nothing() {
    let tree = Tree::with_a_marker();
    for input in [json!({"command": "git push"}), json!({"command": 7}), Value::Null] {
        assert!(
            Start::hook(&tree.home, tool_call(&tree.main, json!("Bash"), input))
                .run()
                .is_silent()
        );
    }
}

const TIME_OF_THE_HOOK: Duration = Duration::from_secs(10);

#[test]
fn a_megabyte_is_read_to_its_end_in_the_time_a_hook_has() {
    let tree = Tree::with_a_marker();
    let push = "a push does not leave";
    for (first_refused, long_text) in [
        (push, format!("echo {}", "a".repeat(1_000_000))),
        (push, format!("echo {}", "a ".repeat(500_000))),
        (push, format!("echo {}", "gh -a x ".repeat(125_000))),
        ("a call of `gh`", format!("echo {}", "gh -a ".repeat(170_000))),
        (push, format!("echo {}", "gh api x ".repeat(110_000))),
        ("a call of `az`", format!("echo {}", "az repos list ".repeat(70_000))),
        (push, format!("git {}status", "-C -C ".repeat(170_000))),
        (push, "git -C ".repeat(150_000)),
        (push, format!("{}{}", "$(a ".repeat(200_000), ")".repeat(200_000))),
        (push, format!("echo \"{}\"", "$( ".repeat(300_000))),
        (
            push,
            format!("echo {}", "\"$(command -v ls 2>/dev/null)\" ".repeat(35_000)),
        ),
        (push, format!("echo \"$({})\"", "a ".repeat(500_000))),
    ] {
        let in_time = |command: &str| {
            let started = Instant::now();
            let answer = Start::hook(&tree.home, shell_call(&tree.side, command)).run();
            assert!(
                started.elapsed() < TIME_OF_THE_HOOK,
                "{long_text:.40}: {:?}",
                started.elapsed()
            );
            answer
        };
        let quiet = in_time(&long_text);
        let loud = in_time(&format!("{long_text}\ngit -C . push"));
        assert_eq!(
            quiet.is_silent(),
            first_refused == push,
            "{long_text:.40}: {:.200}",
            quiet.printed
        );
        assert!(
            loud.reason().contains(first_refused),
            "{long_text:.40}: {}",
            loud.reason()
        );
    }
}
