use std::collections::HashSet;

use crate::reader::SimpleCommand;

const OPTIONS_PASSED_OVER: usize = 16;
const SUBCOMMANDS_READ: usize = 12;

const GIT_OPTIONS_WITH_A_VALUE: [&str; 7] = [
    "-C",
    "-c",
    "--git-dir",
    "--work-tree",
    "--namespace",
    "--exec-path",
    "--config-env",
];
const GH_READS: [&str; 5] = ["view", "list", "status", "diff", "checks"];
const GH_API_FLAGS_WITH_A_VALUE: [&str; 10] = [
    "-H",
    "--header",
    "-q",
    "--jq",
    "-t",
    "--template",
    "-p",
    "--preview",
    "--cache",
    "--hostname",
];
const GH_API_PLAIN_FLAGS: [&str; 6] = ["-i", "--include", "--paginate", "--slurp", "--silent", "--verbose"];
const READS: [&str; 5] = ["view", "show", "list", "search", "query"];
const FIRST_WORDS_OF_A_READ: [&str; 12] = [
    "get", "list", "read", "search", "find", "query", "count", "describe", "discover", "view", "show", "fetch",
];
const WRITES: [&str; 15] = [
    "create",
    "add",
    "edit",
    "update",
    "transition",
    "merge",
    "delete",
    "push",
    "save",
    "send",
    "post",
    "comment",
    "submit",
    "reply",
    "write",
];
const CHANGE_THINGS_THOUGH_NAMED_AS_READS: [&str; 2] = ["get_access_to_vercel_url", "get_named_sandbox"];
const RUNS_A_SHELL: [&str; 5] = ["shell", "command", "execute", "run", "terminal"];

struct Program {
    name: &'static str,
    groups: &'static [&'static str],
    reads: &'static [&'static str],
}

const PROGRAMS: [Program; 3] = [
    Program {
        name: "gh",
        groups: &[
            "agent-task",
            "alias",
            "api",
            "attestation",
            "auth",
            "browse",
            "cache",
            "codespace",
            "completion",
            "config",
            "copilot",
            "discussion",
            "event",
            "extension",
            "gist",
            "gpg-key",
            "issue",
            "label",
            "licenses",
            "org",
            "pr",
            "preview",
            "project",
            "release",
            "repo",
            "ruleset",
            "run",
            "search",
            "secret",
            "skill",
            "ssh-key",
            "status",
            "variable",
            "workflow",
        ],
        reads: &GH_READS,
    },
    Program {
        name: "acli",
        groups: &["admin", "auth", "confluence", "jira", "rovodev"],
        reads: &READS,
    },
    Program {
        name: "az",
        groups: &["artifacts", "boards", "devops", "pipelines", "repos"],
        reads: &READS,
    },
];

#[derive(Clone, Debug, PartialEq)]
pub enum Refusal {
    Push,
    Program(&'static str),
    ServerTool(String),
}

pub fn spells_a_push(text: &str) -> bool {
    let mut before = ' ';
    text.char_indices().any(|(at, letter)| {
        let starts_a_word = !is_word_letter(before);
        before = letter;
        starts_a_word && starts_with_a_push(&text[at..])
    })
}

pub fn of_command(command: &SimpleCommand) -> Option<Refusal> {
    let words = &command.words;
    let head = words
        .iter()
        .position(|word| !is_an_assignment(word))
        .filter(|_| command.has_a_head);
    let (mut passed_by_git, mut read_to_the_end) = (HashSet::new(), HashSet::new());
    words.iter().enumerate().find_map(|(at, word)| {
        let name = word.rsplit('/').next().unwrap_or_default().to_lowercase();
        if name == "git" {
            return is_a_push(words, at + 1, &mut passed_by_git).then_some(Refusal::Push);
        }
        let program = PROGRAMS.iter().find(|program| program.name == name)?;
        let reads = program.only_reads(words, at + 1, head == Some(at), &mut read_to_the_end);
        (!reads).then_some(Refusal::Program(program.name))
    })
}

pub fn of_tool(tool: &str) -> Option<Refusal> {
    let is_let_through = tool
        .strip_prefix("mcp__")
        .and_then(|rest| rest.rsplit_once("__"))
        .is_some_and(|(server, name)| {
            if changes_only_this_mac(server) {
                !holds_one_of(&words_of_a_name(name), &RUNS_A_SHELL)
            } else {
                is_known_to_read(name)
            }
        });
    (!is_let_through).then(|| Refusal::ServerTool(tool.to_string()))
}

fn changes_only_this_mac(server: &str) -> bool {
    server == "serena"
        || server
            .strip_prefix("plugin_")
            .is_some_and(|rest| rest.ends_with("_serena"))
}

fn is_known_to_read(name: &str) -> bool {
    let words = words_of_a_name(name);
    !CHANGE_THINGS_THOUGH_NAMED_AS_READS.contains(&name)
        && words
            .first()
            .is_some_and(|first| FIRST_WORDS_OF_A_READ.contains(&first.as_str()))
        && !holds_one_of(&words, &WRITES)
}

fn holds_one_of(words: &[String], wanted: &[&str]) -> bool {
    words.iter().any(|word| wanted.contains(&word.as_str()))
}

fn is_word_letter(letter: char) -> bool {
    letter.is_ascii_alphanumeric() || letter == '_'
}

fn starts_with_a_push(text: &str) -> bool {
    let Some(rest) = after_letters(text, "git") else {
        return false;
    };
    let named = rest.trim_start_matches([' ', '\t']);
    named.len() < rest.len()
        && ["push", "send-pack"]
            .iter()
            .filter_map(|push| after_letters(named, push))
            .any(|after| !after.starts_with(is_word_letter))
}

fn after_letters<'a>(text: &'a str, wanted: &str) -> Option<&'a str> {
    let mut letters = text.chars();
    wanted
        .chars()
        .all(|wanted| letters.next().is_some_and(|letter| is_the_same_letter(letter, wanted)))
        .then_some(letters.as_str())
}

fn is_the_same_letter(letter: char, wanted: char) -> bool {
    letter.to_ascii_lowercase() == wanted
        || matches!(
            (letter, wanted),
            ('\u{130}' | '\u{131}', 'i') | ('\u{17f}', 's') | ('\u{212a}', 'k')
        )
}

fn is_a_push(words: &[String], start: usize, passed: &mut HashSet<usize>) -> bool {
    let Some((command, after)) = next_plain_word(words, start, passed) else {
        return false;
    };
    match command.as_str() {
        "push" | "send-pack" => true,
        "subtree" | "lfs" => next_plain_word(words, after, &mut HashSet::new()).is_some_and(|(verb, _)| verb == "push"),
        _ => false,
    }
}

fn next_plain_word(words: &[String], mut at: usize, passed: &mut HashSet<usize>) -> Option<(String, usize)> {
    while let Some(word) = words.get(at).filter(|_| passed.insert(at)) {
        at += 1;
        if GIT_OPTIONS_WITH_A_VALUE.contains(&word.as_str()) {
            at += 1;
        } else if !word.starts_with('-') {
            return Some((word.to_lowercase(), at));
        }
    }
    None
}

impl Program {
    fn only_reads(&self, words: &[String], start: usize, is_the_head: bool, read: &mut HashSet<usize>) -> bool {
        let (mut at, mut options) = (start, 0);
        while words.get(at).is_some_and(|word| word.starts_with('-')) {
            options += 1;
            if options > OPTIONS_PASSED_OVER {
                return false;
            }
            at += 1;
            if words
                .get(at)
                .is_some_and(|word| !word.starts_with('-') && !self.has_group(word))
            {
                at += 1;
            }
        }
        let Some(group) = words.get(at) else { return true };
        if self.has_group(group) {
            return self.group_reads(words, at, read);
        }
        if !is_the_head || is_an_operator(group) {
            return true;
        }
        words
            .get(at + 1)
            .is_some_and(|verb| self.reads.contains(&verb.as_str()))
    }

    fn has_group(&self, word: &str) -> bool {
        self.groups.contains(&word)
    }

    fn group_reads(&self, words: &[String], at: usize, read: &mut HashSet<usize>) -> bool {
        if self.name != "gh" {
            let Some(chain) = Chain::read(&words[at..], SUBCOMMANDS_READ) else {
                return false;
            };
            return match chain.words.len() {
                1 => !chain.passed_an_option,
                SUBCOMMANDS_READ => false,
                _ => chain.ends_in(&READS),
            };
        }
        match words[at].as_str() {
            "api" => gh_api_reads(words, at + 1, read),
            "search" | "status" => true,
            _ => Chain::read(&words[at..], 2).is_some_and(|chain| match chain.words.len() {
                2 => chain.ends_in(&GH_READS),
                _ => !chain.passed_an_option,
            }),
        }
    }
}

struct Chain<'a> {
    words: Vec<&'a str>,
    passed_an_option: bool,
}

impl<'a> Chain<'a> {
    fn read(words: &'a [String], most: usize) -> Option<Chain<'a>> {
        let mut chain = Chain {
            words: vec![&words[0]],
            passed_an_option: false,
        };
        let (mut at, mut options) = (1, 0);
        while let Some(word) = words.get(at).filter(|_| chain.words.len() < most) {
            at += 1;
            if word.starts_with('-') {
                if options == 0 && chain.ends_in(&READS) {
                    break;
                }
                options += 1;
                if options > OPTIONS_PASSED_OVER {
                    return None;
                }
                if words
                    .get(at)
                    .is_some_and(|value| !value.starts_with('-') && !is_a_subcommand(value))
                {
                    at += 1;
                }
            } else if is_a_subcommand(word) {
                chain.words.push(word);
            } else {
                break;
            }
        }
        chain.passed_an_option = options > 0;
        Some(chain)
    }

    fn ends_in(&self, verbs: &[&str]) -> bool {
        self.words.last().is_some_and(|last| verbs.contains(last))
    }
}

fn gh_api_reads(words: &[String], start: usize, read: &mut HashSet<usize>) -> bool {
    let mut at = start;
    while let Some(word) = words.get(at) {
        if !read.insert(at) {
            return true;
        }
        let (name, value) = word.split_once('=').unwrap_or((word, ""));
        at += 1;
        let reads = if word == "-X" || word == "--method" {
            at += 1;
            words
                .get(at - 1)
                .is_some_and(|method| method == "GET" || method == "get")
        } else if name == "--method" {
            value.eq_ignore_ascii_case("GET")
        } else if let Some(method) = word.strip_prefix("-X") {
            method.eq_ignore_ascii_case("GET")
        } else if GH_API_FLAGS_WITH_A_VALUE.contains(&word.as_str()) {
            at += 1;
            true
        } else {
            GH_API_FLAGS_WITH_A_VALUE.contains(&name)
                || GH_API_PLAIN_FLAGS.contains(&word.as_str())
                || !word.starts_with('-')
        };
        if !reads {
            return false;
        }
    }
    true
}

fn is_a_subcommand(word: &str) -> bool {
    // A last line end is passed over here as a pattern's `$` passes over it.
    let word = word.strip_suffix('\n').unwrap_or(word);
    word.starts_with(|first: char| first.is_ascii_lowercase())
        && word
            .bytes()
            .all(|letter| letter.is_ascii_lowercase() || letter.is_ascii_digit() || letter == b'-')
}

fn is_an_assignment(word: &str) -> bool {
    word.split_once('=').is_some_and(|(name, _)| {
        let name = name.strip_suffix('+').unwrap_or(name);
        name.starts_with(|first: char| first.is_ascii_alphabetic() || first == '_') && name.chars().all(is_word_letter)
    })
}

fn is_an_operator(word: &str) -> bool {
    word.contains('=') && !word.contains(|letter: char| letter.is_ascii_alphanumeric() || letter == '$')
}

fn words_of_a_name(name: &str) -> Vec<String> {
    let letters = name.as_bytes();
    let run = |from: usize, is_wanted: fn(&u8) -> bool| letters[from..].iter().take_while(|l| is_wanted(l)).count();
    let (mut words, mut at) = (Vec::new(), 0);
    while at < letters.len() {
        let capitals = run(at, u8::is_ascii_uppercase);
        let length = match run(at + capitals, u8::is_ascii_lowercase) {
            0 if capitals == 0 => run(at, u8::is_ascii_digit),
            0 => capitals,
            small if capitals < 2 => capitals + small,
            _ => capitals - 1,
        };
        if length > 0 {
            words.push(String::from_utf8_lossy(&letters[at..at + length]).to_ascii_lowercase());
        }
        at += length.max(1);
    }
    words
}
