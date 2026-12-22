use std::io::{Read, Write, stdin, stdout};

use crate::binding::{self, Shown};
use crate::hook;

const DONE: u8 = 0;
const FAILED: u8 = 1;
const MISUSED: u8 = 2;

struct Command {
    name: &'static str,
    flags: &'static [(&'static str, &'static str)],
    run: fn(&[String]) -> u8,
}

const COMMANDS: [Command; 3] = [
    Command {
        name: "set",
        flags: &[("--worktree", "<folder>"), ("--text-file", "<file>")],
        run: |given| match binding::set(&given[0], &given[1]) {
            Ok(marker) => print(&marker),
            Err(why) => failed(&why),
        },
    },
    Command {
        name: "show",
        flags: &[("--worktree", "<folder>")],
        run: |given| match binding::show(&given[0]) {
            Ok(Shown::Bounded(marker)) => print(&format!("bounded {marker}")),
            Ok(Shown::NotBounded) => print("not bounded").max(FAILED),
            Ok(Shown::NotHeldByGit { marker, why }) => print(&format!(
                "bounded {marker}\ngit refuses no push here: {why}. Run `set` again."
            ))
            .max(FAILED),
            Err(why) => failed(&why),
        },
    },
    Command {
        name: "clear",
        flags: &[("--worktree", "<folder>")],
        run: |given| binding::clear(&given[0]).map_or_else(|why| failed(&why), |()| DONE),
    },
];

pub fn run(arguments: &[String]) -> u8 {
    let Some((first, rest)) = arguments.split_first() else {
        return answer_hook();
    };
    let usage = || COMMANDS.each_ref().map(Command::usage).join("\n");
    if asks_for_help(first) {
        return print(&usage());
    }
    let Some(command) = COMMANDS.iter().find(|command| command.name == first) else {
        return misused(&usage(), &format!("there is no command `{first}`"));
    };
    match command.values_in(rest) {
        Ok(Some(values)) => (command.run)(&values),
        Ok(None) => print(&command.usage()),
        Err(why) => misused(&command.usage(), &why),
    }
}

impl Command {
    fn usage(&self) -> String {
        let flags = self.flags.iter().map(|(flag, value)| format!(" {flag} {value}"));
        format!("usage: pod-bounds {}{}", self.name, flags.collect::<String>())
    }

    fn values_in(&self, words: &[String]) -> Result<Option<Vec<String>>, String> {
        let mut given = vec![None; self.flags.len()];
        let mut words = words.iter();
        while let Some(word) = words.next() {
            if asks_for_help(word) {
                return Ok(None);
            }
            let (name, joined) = word
                .split_once('=')
                .map_or((word.as_str(), None), |(name, value)| (name, Some(value)));
            let meant = self.flags.iter().position(|(flag, _)| shortens(name, flag));
            let meant = meant.ok_or_else(|| format!("`{word}` is not known"))?;
            let value = joined.or_else(|| words.next().map(String::as_str).filter(|next| !next.starts_with('-')));
            given[meant] = Some(value.ok_or_else(|| format!("`{word}` needs a value"))?.to_string());
        }
        let missing = given.iter().position(Option::is_none).map(|at| self.flags[at].0);
        match missing {
            Some(flag) => Err(format!("`{flag}` is missing")),
            None => Ok(Some(given.into_iter().flatten().collect())),
        }
    }
}

fn shortens(word: &str, flag: &str) -> bool {
    word.len() > 2 && flag.starts_with(word)
}

fn asks_for_help(word: &str) -> bool {
    word == "-h" || shortens(word, "--help")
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

fn misused(usage: &str, why: &str) -> u8 {
    eprintln!("{usage}\npod-bounds: {why}");
    MISUSED
}
