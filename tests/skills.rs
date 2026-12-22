mod common;

use std::collections::{BTreeMap, BTreeSet};
use std::fs;
use std::path::{Path, PathBuf};
use std::process::Command;

use common::{Answer, Scratch, names_in, output_of, program, say_not_tried, text};

const REPO: &str = env!("CARGO_MANIFEST_DIR");
const BLANKS: [(&str, &[&str]); 2] = [
    ("bounds.md", &["<name>", "<date>", "<run note>", "<skill folder>"]),
    (
        "step-task.md",
        &[
            "<step>",
            "<name>",
            "<arguments>",
            "<date>",
            "<marker>",
            "<skill folder>",
            "<instruction files>",
            "<plugin folder>",
            "<command>",
            "<checkout>",
            "<the owner's words>",
            "<settled so far>",
            "<the last line of the step before>",
        ],
    ),
];

fn skills() -> Vec<String> {
    let folder = Path::new(REPO).join("skills");
    let mut names = names_in(&folder);
    names.retain(|name| folder.join(name).join("SKILL.md").is_file());
    names
}

fn skill(name: &str) -> String {
    fs::read_to_string(Path::new(REPO).join("skills").join(name).join("SKILL.md")).unwrap()
}

fn references() -> Vec<String> {
    let mut names = names_in(&Path::new(REPO).join("skills/pod/references"));
    names.retain(|name| name.ends_with(".md"));
    names
}

fn reference(name: &str) -> String {
    fs::read_to_string(Path::new(REPO).join("skills/pod/references").join(name)).unwrap()
}

fn texts() -> Vec<String> {
    let skills = skills().into_iter().map(|name| skill(&name));
    skills.chain(references().iter().map(|name| reference(name))).collect()
}

fn head(name: &str) -> BTreeMap<String, String> {
    let skill = skill(name);
    let mut lines = skill.lines();
    assert_eq!(lines.next(), Some("---"), "{name}");
    lines
        .take_while(|line| *line != "---")
        .map(|line| line.split_once(": ").unwrap())
        .map(|(key, value)| (key.to_string(), value.to_string()))
        .collect()
}

fn is_a_plain_word(word: &str) -> bool {
    !word.is_empty() && word.chars().all(|letter| letter.is_ascii_lowercase() || letter == '-')
}

fn code_spans(text: &str) -> Vec<&str> {
    text.lines()
        .flat_map(|line| line.split('\u{60}').skip(1).step_by(2))
        .collect()
}

fn commands_named(program: &str) -> BTreeSet<String> {
    let texts = texts();
    let spans = texts.iter().flat_map(|text| code_spans(text));
    let named: BTreeSet<String> = spans
        .filter_map(|span| span.strip_prefix(program)?.strip_prefix(' ')?.split(' ').next())
        .filter(|word| is_a_plain_word(word))
        .map(str::to_string)
        .collect();
    assert!(!named.is_empty(), "{program}");
    named
}

fn references_named(text: &str) -> BTreeSet<String> {
    let after = text.split("references/").skip(1);
    after
        .filter_map(|rest| rest.split_once(".md"))
        .filter(|(name, _)| is_a_plain_word(name))
        .map(|(name, _)| format!("{name}.md"))
        .collect()
}

fn run(program: &Path, words: &[&str], folder: &Path) -> Answer {
    let mut command = Command::new(program);
    Answer::of(output_of(command.args(words).current_dir(folder), b""))
}

fn context_central() -> Option<PathBuf> {
    let found = std::env::split_paths(&std::env::var_os("PATH")?)
        .map(|folder| folder.join("context-central"))
        .find(|command| command.is_file());
    if found.is_none() {
        say_not_tried("context-central is not on the path");
    }
    found
}

#[test]
fn each_name_is_the_folders_and_is_one_the_open_format_takes() {
    for skill in skills() {
        assert_eq!(head(&skill)["name"], skill);
        assert!(skill.split('-').all(is_a_plain_word), "{skill}");
        assert!(skill.len() <= 64, "{skill}");
    }
}

#[test]
fn each_head_says_that_only_the_person_starts_it_and_keeps_a_model_from_it() {
    for skill in skills() {
        let head = head(&skill);
        let description = &head["description"];
        assert!(description.contains("Only the person starts it"), "{skill}");
        assert!(description.contains("Never start it yourself"), "{skill}");
        assert!(description.chars().count() <= 1024, "{skill}");
        assert_eq!(head["disable-model-invocation"], "true", "{skill}");
    }
    assert!(!head("pod")["argument-hint"].trim().is_empty());
}

#[test]
fn each_command_a_person_is_told_to_type_is_a_skill_of_one_word_that_is_here() {
    let mut texts = texts();
    texts.push(fs::read_to_string(Path::new(REPO).join("README.md")).unwrap());
    let named: BTreeSet<&str> = texts
        .iter()
        .flat_map(|text| code_spans(text))
        .filter_map(|span| span.strip_prefix('/')?.split(' ').next())
        .map(|word| word.strip_prefix("pod:").unwrap_or(word))
        .filter(|word| is_a_plain_word(word))
        .collect();
    assert_eq!(named, BTreeSet::from(["pod", "rollout", "tidy"]));
    assert_eq!(named.into_iter().collect::<Vec<_>>(), skills());
}

#[test]
fn the_skill_names_the_text_of_each_command_that_follows_a_run() {
    let skill = skill("pod");
    let after = skill.split("<skill folder>/../").skip(1);
    let named: BTreeSet<&str> = after.map(|rest| rest.split_once("/SKILL.md").unwrap().0).collect();
    assert_eq!(named, BTreeSet::from(["rollout", "tidy"]));
}

#[test]
fn each_reference_file_a_text_names_is_there_and_the_skill_names_them_all() {
    let there: BTreeSet<String> = references().into_iter().collect();
    assert_eq!(references_named(&skill("pod")), there);
    for name in &there {
        assert!(references_named(&reference(name)).is_subset(&there), "{name}");
    }
}

#[test]
fn each_command_of_the_bounds_program_the_texts_name_is_one_it_has() {
    for command in commands_named("pod-bounds") {
        let answer = run(&program(), &[&command, "--help"], Path::new(REPO));
        assert_eq!(answer.code, Some(0), "{command}: {answer:?}");
    }
}

#[test]
fn each_text_a_worker_is_given_holds_its_blanks_and_no_other_below_one_dividing_line() {
    for (name, blanks) in BLANKS {
        let whole = reference(name);
        let parts: Vec<&str> = whole.split("\n---\n").collect();
        assert_eq!(parts.len(), 2, "{name}");
        let mut given = parts[1].to_string();
        for blank in blanks {
            assert!(given.contains(blank), "{name}: {blank}");
            given = given.replace(blank, "filled");
        }
        assert!(!given.contains('<'), "{name}: {given}");
    }
}

#[test]
fn what_the_texts_use_of_context_central_is_there() {
    let Some(command) = context_central() else { return };
    let real = command.canonicalize().unwrap();
    let plugin = real.parent().unwrap().parent().unwrap();
    for step in ["research", "prep", "design", "implement"] {
        assert!(plugin.join("skills").join(step).join("SKILL.md").is_file(), "{step}");
    }
    assert!(plugin.join("agents/reviewer.md").is_file());
    let listed = run(&command, &["--help"], Path::new(REPO)).printed;
    for named in commands_named("context-central") {
        let is_listed = |line: &str| line.starts_with(' ') && line.split_whitespace().next() == Some(&named);
        assert!(listed.lines().any(is_listed), "{named}");
    }
}

#[test]
fn a_folder_no_map_covers_gets_the_line_the_skill_looks_for_and_a_dry_run_that_makes_nothing() {
    let Some(command) = context_central() else { return };
    let folder = Scratch::new();
    let answer = run(&command, &["where"], &folder);
    let line = "no context map found";
    assert!((answer.printed + &answer.said).contains(line), "{}", text(&folder));
    assert!(skill("pod").contains(line));
    let dry = run(&command, &["init", "--plain", "--dry-run"], &folder);
    assert_eq!(dry.code, Some(0), "{dry:?}");
    assert!(dry.printed.contains("plain map"), "{dry:?}");
    assert!(names_in(&folder).is_empty());
}
