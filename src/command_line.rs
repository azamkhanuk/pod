use std::io::{Read, Write, stdin, stdout};

use crate::hook;

const DONE: u8 = 0;
const FAILED: u8 = 1;
const MISUSED: u8 = 2;

pub fn run(arguments: &[String]) -> u8 {
    if arguments.is_empty() {
        return answer_hook();
    }
    eprintln!("usage: pod-bounds");
    MISUSED
}

fn answer_hook() -> u8 {
    let mut raw = Vec::new();
    let _ = stdin().read_to_end(&mut raw);
    let project = std::env::var_os("CLAUDE_PROJECT_DIR").map(|folder| folder.to_string_lossy().into_owned());
    let started_in = std::env::current_dir()
        .ok()
        .map(|folder| folder.to_string_lossy().into_owned());
    let answer = hook::answer(&raw, project, started_in);
    if let Some(problem) = answer.problem {
        return failed(&problem);
    }
    answer.printed.map_or(DONE, |text| print(&text))
}

fn print(text: &str) -> u8 {
    match writeln!(stdout(), "{text}") {
        Ok(()) => DONE,
        Err(problem) => failed(&format!("the answer could not be printed: {problem}")),
    }
}

fn failed(message: &str) -> u8 {
    eprintln!("pod-bounds: {message}");
    FAILED
}
