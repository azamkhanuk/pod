use std::collections::BTreeMap;
use std::error::Error;
use std::fs;
use std::io::{BufWriter, Write, stdout};
use std::process::ExitCode;

use pod_bounds::judge::refusal_of_text;
use pod_bounds::reader::{Opening, TooDeep};
use pod_bounds::rules::{Refusal, of_tool};
use serde_json::{Value, json};

const USAGE: &str =
    "usage: parity rows <count> <seed> | parity judge <rows> | parity compare <rows> <python's> <rust's>";
const PIECES: &[&str] = &[
    "git",
    "Git",
    "/usr/bin/git",
    "push",
    "send-pack",
    "subtree",
    "lfs",
    "pull",
    "status",
    "-C",
    "-c",
    "--git-dir",
    "--git-dir=x",
    "gh",
    "GH",
    "./gh",
    "pr",
    "issue",
    "api",
    "search",
    "repo",
    "view",
    "list",
    "create",
    "merge",
    "diff",
    "checks",
    "-X",
    "-XGET",
    "-Xget",
    "-XPOST",
    "--method",
    "--method=get",
    "--method=PUT",
    "GET",
    "get",
    "Get",
    "-f",
    "-q",
    "--jq",
    "--jq=.x",
    "--paginate",
    "-i",
    "-H",
    "acli",
    "jira",
    "workitem",
    "auth",
    "show",
    "query",
    "az",
    "boards",
    "repos",
    "devops",
    "-a",
    "--all",
    "-",
    "--",
    "which",
    "command",
    "-v",
    "type",
    "-P",
    "-p",
    "echo",
    "sh -c",
    "A=1",
    "A+=x",
    "_b=",
    "1A=1",
    "=",
    "==",
    "+=",
    "a=b",
    "$x=",
    "x",
    "K-1",
    "2",
    "12",
    "a2",
    "$",
    "$(",
    "(",
    ")",
    "`",
    "\"",
    "'",
    "\\",
    "\\\n",
    "\\\"",
    "\n",
    "\r",
    " ",
    "  ",
    "\t",
    ";",
    "&",
    "&&",
    "|",
    "||",
    "<",
    ">",
    ">>",
    "<<",
    ">&",
    "<&",
    ">|",
    "<|",
    "&>",
    "&>>",
    ">!",
    ">&!",
    ">&|",
    "2>",
    "2>&1",
    "/dev/null",
    "[",
    "]",
    ",",
    "[\"gh\", \"pr\"]",
    "#",
    "{",
    "}",
    "\"\"",
    "''",
    "\"$(which gh)\"",
    "$(command -v gh)",
    "`which az`",
    "\"$\"(which gh)",
    "git push",
    "git -C . push",
    "gh pr create",
    "gh pr view",
    "az boards query",
    "\u{e9}",
    "\u{4e2d}",
    "\u{1f600}",
    "\u{131}",
    "\u{17f}",
    "\u{212a}",
    "\u{663}",
    "\u{a0}",
];
const NAME_PIECES: &[&str] = &[
    "mcp__", "__", "_", "-", ".", "create", "Create", "CREATE", "get", "Get", "issue", "Issue", "write", "Write",
    "WRITE", "add", "update", "reply", "HTTP", "URL", "v2", "2", "x", "X", "list", "comment", "s", "S", "push",
];

struct Dice(u64);

impl Dice {
    fn roll(&mut self) -> u64 {
        self.0 = self.0.wrapping_add(0x9e37_79b9_7f4a_7c15);
        let mixed = (self.0 ^ (self.0 >> 30)).wrapping_mul(0xbf58_476d_1ce4_e5b9);
        let mixed = (mixed ^ (mixed >> 27)).wrapping_mul(0x94d0_49bb_1331_11eb);
        mixed ^ (mixed >> 31)
    }

    fn below(&mut self, most: usize) -> usize {
        (self.roll() % most as u64) as usize
    }

    fn one_of<'a, T>(&mut self, from: &'a [T]) -> &'a T {
        &from[self.below(from.len())]
    }
}

struct Example {
    read_as: String,
    text: String,
}

fn examples() -> Vec<Example> {
    let field = |row: &Value, name: &str| row[name].as_str().unwrap_or_default().to_string();
    include_str!("../tests/examples.jsonl")
        .lines()
        .filter_map(|line| serde_json::from_str::<Value>(line).ok())
        .map(|row| Example {
            read_as: field(&row, "as"),
            text: field(&row, "text"),
        })
        .collect()
}

fn pieces(dice: &mut Dice, from: &[&str], most: usize) -> String {
    let spaced = dice.below(3) > 0;
    let mut made = String::new();
    for _ in 0..=dice.below(most) {
        made.push_str(dice.one_of(from));
        if spaced && dice.below(4) > 0 {
            made.push(' ');
        }
    }
    made
}

fn changed(dice: &mut Dice, text: &str, from: &[&str], others: &[Example]) -> String {
    let mut letters: Vec<char> = text.chars().collect();
    for _ in 0..=dice.below(4) {
        let at = dice.below(letters.len() + 1);
        let end = (at + dice.below(6)).min(letters.len());
        match dice.below(5) {
            0 => drop(letters.drain(at..end)),
            1 | 2 => drop(letters.splice(at..at, dice.one_of(from).chars())),
            3 => drop(letters.splice(at..end, dice.one_of(from).chars())),
            _ => drop(letters.splice(at..at, dice.one_of(others).text.chars().collect::<Vec<_>>())),
        }
    }
    letters.into_iter().collect()
}

fn in_quotes(dice: &mut Dice, mut text: String) -> String {
    for _ in 0..=dice.below(5) {
        text = match dice.below(4) {
            0 => format!("sh -c '{text}'"),
            1 => format!("echo \"$({text})\""),
            2 => format!("echo \"`{text}`\""),
            _ => format!("sh -c \"{}\"", text.replace('\\', "\\\\").replace('"', "\\\"")),
        };
    }
    text
}

fn near_a_limit(dice: &mut Dice) -> String {
    let times = dice.below(6);
    let (first, options) = (
        dice.one_of(&["gh ", "gh pr ", "az ", "az repos ", "acli jira "]),
        "-a ".repeat(13 + times),
    );
    match dice.below(4) {
        0 => format!("{first}{options}{}", pieces(dice, PIECES, 4)),
        1 => format!(
            "az repos {}{}",
            "a ".repeat(6 + times),
            dice.one_of(&["list", "show -a", "create", "-a list"])
        ),
        2 => format!("echo \"{}{}", "$( ".repeat(times), pieces(dice, PIECES, 10)),
        _ => format!("echo {}{}", "\"$(".repeat(times), pieces(dice, PIECES, 10)),
    }
}

fn row(dice: &mut Dice, examples: &[Example]) -> Value {
    let example = dice.one_of(examples);
    let is_a_tool = example.read_as == "tool" || dice.below(20) == 0;
    let from = if is_a_tool { NAME_PIECES } else { PIECES };
    let text = match dice.below(10) {
        0..=3 => pieces(dice, from, 14),
        4 if !is_a_tool => near_a_limit(dice),
        5 if !is_a_tool => {
            let inner = pieces(dice, from, 6);
            in_quotes(dice, inner)
        }
        6 if !is_a_tool => in_quotes(dice, example.text.clone()),
        _ if is_a_tool && example.read_as != "tool" => pieces(dice, from, 6),
        _ => changed(dice, &example.text, from, examples),
    };
    let read_as = match is_a_tool {
        true => "tool",
        false => dice.one_of(&["command", "command", "code"]),
    };
    json!({"as": read_as, "text": text})
}

fn outcome(read_as: &str, text: &str) -> &'static str {
    let opening = if read_as == "command" {
        Opening::Command
    } else {
        Opening::Code
    };
    let refused = if read_as == "tool" {
        Ok(of_tool(text))
    } else {
        refusal_of_text(text, opening)
    };
    match refused {
        Ok(None) => "pass",
        Ok(Some(Refusal::Push)) => "push",
        Ok(Some(Refusal::Program(name))) => name,
        Ok(Some(Refusal::ServerTool(_))) => "tool",
        Err(TooDeep) => "unread",
    }
}

fn ruled_difference(row: &Value, rust: &str) -> Option<&'static str> {
    let text = row["text"].as_str().unwrap_or_default();
    let holds = |wanted: fn(char) -> bool| text.contains(|letter: char| !letter.is_ascii() && wanted(letter));
    if row["as"] == "tool" {
        match rust {
            "tool" => Some("a server's tool that is not known to read"),
            _ if text.contains("serena__") => Some("a tool of Serena, which changes only this Mac"),
            _ => None,
        }
    } else if rust == "push" && holds(char::is_alphanumeric) {
        Some("a push that a letter from outside ASCII touches")
    } else if holds(char::is_numeric) {
        Some("a digit from outside ASCII before a redirection")
    } else if rust == "unread" && text.matches("$(").count() > 400 {
        Some("more than 400 substitutions nested in quotes")
    } else {
        None
    }
}

fn compare(rows: &str, python: &str, rust: &str) -> Result<bool, Box<dyn Error>> {
    let (rows, python, rust): (Vec<_>, Vec<_>, Vec<_>) =
        (rows.lines().collect(), python.lines().collect(), rust.lines().collect());
    if rows.len() != python.len() || rows.len() != rust.len() {
        return Err(format!("{} rows, {} and {} outcomes", rows.len(), python.len(), rust.len()).into());
    }
    let mut pairs = BTreeMap::new();
    let mut ruled = BTreeMap::new();
    let mut unruled = 0;
    for ((row, python), rust) in rows.iter().zip(python).zip(rust) {
        *pairs.entry((python, rust)).or_insert(0) += 1;
        if python == rust {
            continue;
        }
        let parsed: Value = serde_json::from_str(row)?;
        match ruled_difference(&parsed, rust) {
            Some(ruling) => *ruled.entry(ruling).or_insert(0) += 1,
            None => {
                unruled += 1;
                println!("python {python}, rust {rust}: {row}");
            }
        }
    }
    for ((python, rust), count) in pairs {
        println!("{count:>9}  python {python}, rust {rust}");
    }
    for (ruling, count) in ruled {
        println!("{count:>9}  ruled: {ruling}");
    }
    println!("{unruled:>9}  outside the ruled differences, of {}", rows.len());
    Ok(unruled == 0)
}

fn run(words: &[&str]) -> Result<bool, Box<dyn Error>> {
    let mut out = BufWriter::new(stdout().lock());
    match words {
        ["rows", count, seed] => {
            let examples = examples();
            let mut dice = Dice(seed.parse()?);
            for _ in 0..count.parse::<usize>()? {
                writeln!(out, "{}", row(&mut dice, &examples))?;
            }
        }
        ["judge", rows] => {
            for line in fs::read_to_string(rows)?.lines() {
                let row: Value = serde_json::from_str(line)?;
                let field = |name: &str| row[name].as_str().unwrap_or_default();
                writeln!(out, "{}", outcome(field("as"), field("text")))?;
            }
        }
        ["compare", rows, python, rust] => {
            drop(out);
            return compare(
                &fs::read_to_string(rows)?,
                &fs::read_to_string(python)?,
                &fs::read_to_string(rust)?,
            );
        }
        _ => return Err(USAGE.into()),
    }
    out.flush()?;
    Ok(true)
}

fn main() -> ExitCode {
    let words: Vec<String> = std::env::args().skip(1).collect();
    match run(&words.iter().map(String::as_str).collect::<Vec<_>>()) {
        Ok(true) => ExitCode::SUCCESS,
        Ok(false) => ExitCode::FAILURE,
        Err(problem) => {
            eprintln!("parity: {problem}");
            ExitCode::from(2)
        }
    }
}
