#![allow(dead_code)]

use std::ffi::{OsStr, OsString};
use std::fs;
use std::io::{ErrorKind, Write};
use std::ops::Deref;
use std::os::unix::fs::PermissionsExt;
use std::path::{Path, PathBuf};
use std::process::{Command, Output, Stdio};
use std::sync::atomic::{AtomicU32, Ordering};

use serde_json::{Value, json};

pub const STANDING_TEXT: &str = "The bounds of this run.\nMake local commits only.\n";

pub struct Scratch(PathBuf);

impl Scratch {
    pub fn new() -> Scratch {
        static MADE: AtomicU32 = AtomicU32::new(0);
        loop {
            let name = format!(
                "pod-bounds-{}-{}",
                std::process::id(),
                MADE.fetch_add(1, Ordering::Relaxed)
            );
            let folder = std::env::temp_dir().join(name);
            match fs::create_dir(&folder) {
                Ok(()) => return Scratch(folder.canonicalize().unwrap()),
                Err(problem) => assert_eq!(problem.kind(), ErrorKind::AlreadyExists, "{problem}"),
            }
        }
    }
}

impl Deref for Scratch {
    type Target = Path;

    fn deref(&self) -> &Path {
        &self.0
    }
}

impl Drop for Scratch {
    fn drop(&mut self) {
        let _ = Command::new("/bin/chmod").arg("-R").arg("u+rwX").arg(&self.0).output();
        let _ = fs::remove_dir_all(&self.0);
    }
}

pub fn program() -> PathBuf {
    std::env::var_os("POD_BOUNDS_PROGRAM")
        .map_or_else(|| PathBuf::from(env!("CARGO_BIN_EXE_pod-bounds")), PathBuf::from)
        .canonicalize()
        .unwrap()
}

pub fn path_of_a_session() -> OsString {
    let mut folders: Vec<PathBuf> = std::env::split_paths(&std::env::var_os("PATH").unwrap()).collect();
    folders.push(program().parent().unwrap().to_path_buf());
    std::env::join_paths(folders).unwrap()
}

pub fn set_mode(path: &Path, mode: u32) {
    fs::set_permissions(path, fs::Permissions::from_mode(mode)).unwrap();
}

pub fn mode_of(path: &Path) -> u32 {
    fs::metadata(path).unwrap().permissions().mode() & 0o777
}

pub struct Start {
    words: Vec<OsString>,
    input: Vec<u8>,
    folder: PathBuf,
    settings: Vec<(OsString, OsString)>,
    in_a_removed_folder: bool,
    said_in: Option<PathBuf>,
}

impl Start {
    pub fn hook(home: &Path, input: impl AsRef<[u8]>) -> Start {
        let mut start = Start::command(home, &[] as &[&str]);
        start.input = input.as_ref().to_vec();
        start
    }

    pub fn command(home: &Path, words: &[impl AsRef<OsStr>]) -> Start {
        Start {
            words: words.iter().map(|word| word.as_ref().to_os_string()).collect(),
            input: Vec::new(),
            folder: home.to_path_buf(),
            settings: vec![("PATH".into(), path_of_a_session()), ("HOME".into(), home.into())],
            in_a_removed_folder: false,
            said_in: None,
        }
    }

    pub fn from(mut self, folder: &Path) -> Start {
        self.folder = folder.to_path_buf();
        self
    }

    pub fn in_a_removed_folder(mut self) -> Start {
        self.in_a_removed_folder = true;
        self
    }

    pub fn saying_it_in(mut self, file: &Path) -> Start {
        self.said_in = Some(file.to_path_buf());
        self
    }

    pub fn with(mut self, name: &str, value: impl AsRef<OsStr>) -> Start {
        self.settings.push((name.into(), value.as_ref().to_os_string()));
        self
    }

    pub fn run(self) -> Answer {
        let mut command = if self.in_a_removed_folder {
            let gone = self.folder.join("removed-under-the-program");
            fs::create_dir(&gone).unwrap();
            let mut shell = Command::new("/bin/sh");
            shell
                .arg("-c")
                .arg(r#"cd "$1" && rmdir "$1" && shift && exec "$@""#)
                .arg("sh");
            shell.arg(gone).arg(program());
            shell
        } else {
            Command::new(program())
        };
        command
            .args(self.words)
            .current_dir(self.folder)
            .env_clear()
            .envs(self.settings);
        let said_in = self.said_in.map(|file| fs::File::create(file).unwrap());
        command.stderr(said_in.map_or_else(Stdio::piped, Stdio::from));
        Answer::of(output_with_what_it_says(&mut command, &self.input))
    }
}

pub fn output_of(command: &mut Command, input: &[u8]) -> Output {
    output_with_what_it_says(command.stderr(Stdio::piped()), input)
}

fn output_with_what_it_says(command: &mut Command, input: &[u8]) -> Output {
    command.stdin(Stdio::piped()).stdout(Stdio::piped());
    let mut child = command.spawn().unwrap();
    let _ = child.stdin.take().unwrap().write_all(input);
    child.wait_with_output().unwrap()
}

#[derive(Debug)]
pub struct Answer {
    pub code: Option<i32>,
    pub printed: String,
    pub said: String,
}

impl Answer {
    pub fn of(output: Output) -> Answer {
        Answer {
            code: output.status.code(),
            printed: String::from_utf8(output.stdout).unwrap(),
            said: String::from_utf8(output.stderr).unwrap(),
        }
    }

    pub fn is_silent(&self) -> bool {
        self.code == Some(0) && self.printed.is_empty() && self.said.is_empty()
    }

    pub fn field(&self, name: &str) -> String {
        assert_eq!(self.code, Some(0), "{self:?}");
        assert_eq!(self.printed.lines().count(), 1, "{self:?}");
        let answer: Value = serde_json::from_str(&self.printed).unwrap();
        answer["hookSpecificOutput"][name]
            .as_str()
            .unwrap_or_default()
            .to_string()
    }

    pub fn reason(&self) -> String {
        assert_eq!(self.field("hookEventName"), "PreToolUse");
        assert_eq!(self.field("permissionDecision"), "deny");
        self.field("permissionDecisionReason")
    }

    pub fn standing_text(&self) -> String {
        assert_eq!(self.field("hookEventName"), "SessionStart");
        self.field("additionalContext")
    }
}

pub struct Tree {
    pub home: Scratch,
    pub main: PathBuf,
    pub side: PathBuf,
}

impl Tree {
    pub fn unbounded() -> Tree {
        let home = Scratch::new();
        let (main, side) = (home.join("main"), home.join("side"));
        let tree = Tree { home, main, side };
        tree.git(&tree.home, &["init", "-q", text(&tree.main)]);
        tree.add("side");
        tree
    }

    pub fn with_a_marker() -> Tree {
        let tree = Tree::unbounded();
        fs::write(tree.marker(), STANDING_TEXT).unwrap();
        tree
    }

    pub fn add(&self, name: &str) -> PathBuf {
        let folder = self.home.join(name);
        let branch = name.replace(|letter: char| !letter.is_ascii_alphanumeric(), "-");
        self.git(
            &self.main,
            &["worktree", "add", "-q", "--orphan", "-b", &branch, text(&folder)],
        );
        folder
    }

    pub fn bounded() -> Tree {
        let tree = Tree::unbounded();
        let answer = tree.set(&tree.side, STANDING_TEXT).run();
        assert_eq!(answer.code, Some(0), "{answer:?}");
        tree
    }

    pub fn set(&self, folder: &Path, words: impl AsRef<[u8]>) -> Start {
        let file = self.home.join("standing.md");
        fs::write(&file, words).unwrap();
        self.command(&["set", "--worktree", text(folder), "--text-file", text(&file)])
    }

    pub fn show(&self, folder: &Path) -> Start {
        self.command(&["show", "--worktree", text(folder)])
    }

    pub fn clear(&self, folder: &Path) -> Start {
        self.command(&["clear", "--worktree", text(folder)])
    }

    pub fn command(&self, words: &[&str]) -> Start {
        Start::command(&self.home, words)
    }

    pub fn left_by_set(&self) -> Vec<String> {
        let mut names = names_in(&self.git_folder());
        names.retain(|name| name.starts_with("pod-") || name.starts_with(".pod-"));
        names
    }

    pub fn shared_config(&self) -> PathBuf {
        self.main.join(".git/config")
    }

    pub fn says(&self, key: &str) -> Vec<String> {
        let answer = self.try_git(&self.main, &["config", "--get-all", key], "");
        answer.printed.lines().map(str::to_string).collect()
    }

    pub fn with_another_hooks_folder(&self) -> PathBuf {
        let theirs = self.home.join("their-hooks");
        self.git(&self.main, &["config", "extensions.worktreeConfig", "true"]);
        self.git(&self.side, &["config", "--worktree", "core.hooksPath", text(&theirs)]);
        theirs
    }

    pub fn path_with_a_stand_in_git(&self, script: &str) -> OsString {
        let folder = self.home.join("stand-in");
        fs::create_dir(&folder).unwrap();
        let path = path_of_a_session();
        let git = std::env::split_paths(&path)
            .map(|folder| folder.join("git"))
            .find(|git| git.exists())
            .unwrap();
        fs::write(
            folder.join("git"),
            format!("#!/bin/sh\n{script}\nexec '{}' \"$@\"\n", text(&git)),
        )
        .unwrap();
        set_mode(&folder.join("git"), 0o755);
        std::env::join_paths([folder].into_iter().chain(std::env::split_paths(&path))).unwrap()
    }

    pub fn git_folder(&self) -> PathBuf {
        self.git_folder_of("side")
    }

    pub fn git_folder_of(&self, name: &str) -> PathBuf {
        self.main.join(".git/worktrees").join(name)
    }

    pub fn marker(&self) -> PathBuf {
        self.git_folder().join("pod-bounds.md")
    }

    pub fn git(&self, folder: &Path, words: &[&str]) -> Answer {
        let answer = self.try_git(folder, words, "");
        assert_eq!(answer.code, Some(0), "git {words:?}: {}", answer.said);
        answer
    }

    pub fn try_git(&self, folder: &Path, words: &[&str], input: &str) -> Answer {
        let mut command = Command::new("git");
        command.args(words).current_dir(folder).env_clear();
        command.env("PATH", path_of_a_session()).env("HOME", &*self.home);
        Answer::of(output_of(&mut command, input.as_bytes()))
    }
}

pub fn names_in(folder: &Path) -> Vec<String> {
    let entries = fs::read_dir(folder).unwrap();
    let mut names: Vec<String> = entries
        .map(|entry| entry.unwrap().file_name().into_string().unwrap())
        .collect();
    names.sort();
    names
}

pub fn say_not_tried(why: &str) {
    // `eprintln!` is held back with the rest of what a passing test prints.
    std::io::stderr()
        .write_all(format!("not tried: {why}\n").as_bytes())
        .unwrap();
}

pub fn text(path: &Path) -> &str {
    path.to_str().unwrap()
}

pub fn tool_call(folder: &Path, tool: Value, input: Value) -> String {
    json!({"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": input, "cwd": text(folder)}).to_string()
}

pub fn shell_call(folder: &Path, command: &str) -> String {
    tool_call(folder, json!("Bash"), json!({"command": command}))
}

pub fn session_start(folder: &Path) -> String {
    json!({"hook_event_name": "SessionStart", "source": "startup", "cwd": text(folder)}).to_string()
}
