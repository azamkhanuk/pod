mod common;

use std::fs;
use std::path::{Path, PathBuf};
use std::process::Command;

use common::{Answer, STANDING_TEXT, Tree, output_of, program, session_start, shell_call, text};
use serde_json::{Value, json};

const REPO: &str = env!("CARGO_MANIFEST_DIR");

fn read(name: &str) -> Value {
    serde_json::from_str(&fs::read_to_string(Path::new(REPO).join(name)).unwrap()).unwrap()
}

fn only_one(list: &Value) -> &Value {
    let list = list.as_array().unwrap();
    assert_eq!(list.len(), 1, "{list:?}");
    &list[0]
}

fn matcher_and_hook(event: &str) -> (String, Value) {
    let hooks = read("hooks/hooks.json");
    let entry = only_one(&hooks["hooks"][event]);
    let matcher = entry["matcher"].as_str().unwrap().to_string();
    (matcher, only_one(&entry["hooks"]).clone())
}

fn installed_copy(home: &Path) -> PathBuf {
    let root = home.join("plugin cache/pod/0.2.0");
    fs::create_dir_all(root.join("bin")).unwrap();
    for folder in [".claude-plugin", "hooks", "skills"] {
        let from = Path::new(REPO).join(folder);
        let copied = Command::new("/bin/cp").arg("-R").args([&from, &root]).status().unwrap();
        assert!(copied.success(), "{folder}");
    }
    fs::copy(program(), root.join("bin/pod-bounds")).unwrap();
    root
}

fn started(home: &Path, mut command: Command, input: &str) -> Answer {
    command.current_dir(home).env("HOME", home);
    Answer::of(output_of(&mut command, input.as_bytes()))
}

fn run_hook(home: &Path, root: &Path, event: &str, call: &str) -> Answer {
    let (_, hook) = matcher_and_hook(event);
    let program = hook["command"].as_str().unwrap();
    let command = Command::new(program.replace("${CLAUDE_PLUGIN_ROOT}", text(root)));
    started(home, command, call)
}

fn run_command(home: &Path, root: &Path, words: &[&str]) -> Answer {
    let mut command = Command::new("/bin/sh");
    command.args(["-c", r#"pod-bounds "$@""#, "sh"]).args(words);
    let path = format!("{}:{}", text(&root.join("bin")), std::env::var("PATH").unwrap());
    command.env("PATH", path);
    started(home, command, "")
}

#[test]
fn the_manifest_names_the_plugin_its_version_and_the_plugin_it_needs() {
    let manifest = read(".claude-plugin/plugin.json");
    assert_eq!(manifest["name"], "pod");
    assert_eq!(manifest["dependencies"], json!(["context-central"]));
    let version: Vec<&str> = manifest["version"].as_str().unwrap().split('.').collect();
    assert_eq!(version.len(), 3, "{version:?}");
    assert!(version.iter().all(|part| part.parse::<u32>().is_ok()), "{version:?}");
}

#[test]
fn the_newest_section_of_the_changelog_is_that_of_the_version() {
    let changelog = fs::read_to_string(Path::new(REPO).join("CHANGELOG.md")).unwrap();
    let newest = changelog.lines().find_map(|line| line.strip_prefix("## ")).unwrap();
    assert_eq!(read(".claude-plugin/plugin.json")["version"], newest);
}

#[test]
fn the_hooks_run_before_each_tool_the_bounds_are_about_and_at_each_start_of_a_session() {
    let (tools, _) = matcher_and_hook("PreToolUse");
    let is_matched = |tool: &str| {
        tools.split('|').any(|one| {
            one.strip_suffix(".*")
                .map_or(one == tool, |start| tool.starts_with(start))
        })
    };
    for tool in ["Bash", "Monitor", "REPL", "mcp__tracker__create_issue"] {
        assert!(is_matched(tool), "{tool}");
    }
    let (starts, _) = matcher_and_hook("SessionStart");
    assert_eq!(
        starts.split('|').collect::<Vec<_>>(),
        ["startup", "resume", "clear", "compact"]
    );
}

#[test]
fn a_hook_starts_the_built_program_with_no_shell_and_blocks_a_call_alone_where_it_fails() {
    let started = json!({"type": "command", "command": "${CLAUDE_PLUGIN_ROOT}/bin/pod-bounds", "args": []});
    assert_eq!(matcher_and_hook("SessionStart").1, started);
    let mut before_a_call = started;
    before_a_call["onFailure"] = json!("block");
    before_a_call["timeout"] = json!(10);
    assert_eq!(matcher_and_hook("PreToolUse").1, before_a_call);
}

#[test]
fn an_installed_copy_gives_a_session_its_bounds_refuses_a_push_and_passes_a_read() {
    let tree = Tree::bounded();
    let root = installed_copy(&tree.home);
    let ask = |event, call: &str| run_hook(&tree.home, &root, event, call);
    assert_eq!(
        ask("SessionStart", &session_start(&tree.side)).standing_text(),
        STANDING_TEXT
    );
    let push = ask("PreToolUse", &shell_call(&tree.side, "git -C . push"));
    assert!(push.reason().contains("a push does not leave this machine"), "{push:?}");
    assert!(ask("PreToolUse", &shell_call(&tree.side, "git status")).is_silent());
}

#[test]
fn the_command_of_an_installed_copy_sets_shows_and_clears_a_work_tree() {
    let tree = Tree::unbounded();
    let root = installed_copy(&tree.home);
    let file = tree.home.join("standing.md");
    fs::write(&file, STANDING_TEXT).unwrap();
    let side = text(&tree.side);
    let run = |words: &[&str]| run_command(&tree.home, &root, words);
    let set = run(&["set", "--worktree", side, "--text-file", text(&file)]);
    assert_eq!(set.code, Some(0), "{set:?}");
    let shown = run(&["show", "--worktree", side]);
    assert!(shown.printed.starts_with("bounded "), "{shown:?}");
    assert!(run(&["clear", "--worktree", side]).is_silent());
    assert_eq!(run(&["show", "--worktree", side]).printed, "not bounded\n");
}

#[test]
fn the_built_program_is_kept_out_of_the_source() {
    let git = |words: &[&str]| {
        let mut command = Command::new("git");
        command.args(["-C", REPO]).args(words);
        Answer::of(output_of(&mut command, b"")).printed
    };
    assert_eq!(git(&["ls-files", "bin"]), "");
    assert_eq!(git(&["check-ignore", "bin/pod-bounds"]), "bin/pod-bounds\n");
}
