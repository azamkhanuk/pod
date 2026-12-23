mod common;

use std::fs;
use std::path::{Path, PathBuf};
use std::process::Command;

use common::{Answer, Scratch, mode_of, output_of, set_mode, text};

const REPO: &str = env!("CARGO_MANIFEST_DIR");
const BUILT_FROM: [&str; 5] = [
    "src/main.rs",
    "Cargo.toml",
    "Cargo.lock",
    "rust-toolchain.toml",
    "scripts/build.sh",
];

struct Checkout {
    home: Scratch,
    folder: PathBuf,
    programs: PathBuf,
}

impl Checkout {
    fn new() -> Checkout {
        let home = Scratch::new();
        let (folder, programs) = (home.join("a checkout"), home.join("programs"));
        for made in ["scripts", ".claude-plugin", "src"] {
            fs::create_dir_all(folder.join(made)).unwrap();
        }
        fs::create_dir(&programs).unwrap();
        for script in ["build.sh", "source.sh", "check-program.sh", "publish.sh"] {
            let script = Path::new("scripts").join(script);
            fs::copy(Path::new(REPO).join(&script), folder.join(&script)).unwrap();
        }
        let checkout = Checkout { home, folder, programs };
        for name in &BUILT_FROM[..4] {
            checkout.write(name, "first\n");
        }
        checkout.write(".gitignore", "target/\n");
        checkout.with_a_cargo("printf program > \"$made\"; chmod 755 \"$made\"", "exit 0");
        checkout
    }

    fn write(&self, name: &str, words: &str) {
        fs::write(self.folder.join(name), words).unwrap();
    }

    fn read(&self, name: &str) -> String {
        fs::read_to_string(self.folder.join(name)).unwrap()
    }

    fn describe(&self, version: &str) {
        let manifest = format!("{{\n  \"name\": \"pod\",\n  \"version\": \"{version}\"\n}}\n");
        self.write(".claude-plugin/plugin.json", &manifest);
        self.write(
            "CHANGELOG.md",
            &format!("# Changelog\n\n## {version}\n\n- More.\n\n## 0.0.1\n\n- Older.\n"),
        );
    }

    fn with_a_program(&self, name: &str, script: &str) {
        fs::write(self.programs.join(name), format!("#!/bin/sh\n{script}\n")).unwrap();
        set_mode(&self.programs.join(name), 0o755);
    }

    fn with_a_cargo(&self, build: &str, test: &str) {
        let made = "made=target/aarch64-apple-darwin/release/pod-bounds";
        let build = format!("mkdir -p \"$(dirname \"$made\")\"; {build}");
        self.with_a_program(
            "cargo",
            &format!("{made}\ncase \"$1\" in\nbuild) {build};;\ntest) {test};;\nesac"),
        );
    }

    fn run(&self, program: &str, words: &[&str]) -> Answer {
        let mut command = Command::new(program);
        let path = format!("{}:{}", text(&self.programs), std::env::var("PATH").unwrap());
        command.args(words).current_dir(&self.folder).env_clear();
        command.env("PATH", path).env("HOME", self.home.join("home"));
        Answer::of(output_of(&mut command, b""))
    }

    fn git(&self, words: &[&str]) -> String {
        let answer = self.run("git", words);
        assert_eq!(answer.code, Some(0), "git {words:?}: {}", answer.said);
        answer.printed.trim().to_string()
    }

    fn commit(&self, message: &str) {
        self.git(&["add", "-A"]);
        self.git(&["commit", "-q", "-m", message]);
    }

    fn with_an_origin(version: &str) -> Checkout {
        let checkout = Checkout::new();
        let origin = text(&checkout.home.join("origin.git")).to_string();
        checkout.git(&["init", "-q", "--bare", &origin]);
        checkout.git(&["init", "-q", "-b", "main"]);
        checkout.git(&["config", "user.name", "Somebody"]);
        checkout.git(&["config", "user.email", "somebody@example.com"]);
        checkout.git(&["remote", "add", "origin", &origin]);
        checkout.commit("first");
        checkout.git(&["push", "-q", "origin", "main:release"]);
        checkout.describe(version);
        checkout.commit(version);
        let page = text(&checkout.page()).to_string();
        checkout.with_a_program(
            "gh",
            &format!("case \"$2\" in\nview) [ -e '{page}' ];;\ncreate) printf '%s\\n' \"$@\" > '{page}';;\nesac"),
        );
        checkout
    }

    fn page(&self) -> PathBuf {
        self.home.join("page.txt")
    }

    fn at_origin(&self, name: &str) -> String {
        let listed = self.git(&["ls-remote", "origin", name]);
        listed.split_whitespace().next().unwrap_or_default().to_string()
    }

    fn publish(&self) -> Answer {
        let answer = self.run("scripts/publish.sh", &[]);
        assert_eq!(answer.code, Some(0), "{answer:?}");
        answer
    }
}

#[test]
fn a_build_puts_a_program_that_passed_the_tests_in_place() {
    let checkout = Checkout::new();
    let home = text(&checkout.home.join("home")).to_string();
    let build = format!(
        "printf '%s' \"$CARGO_ENCODED_RUSTFLAGS $*\" | sed 's|{home}|<home>|g' > \"$made\"; chmod 755 \"$made\""
    );
    checkout.with_a_cargo(
        &build,
        "[ -x \"$POD_BOUNDS_PROGRAM\" ] && [ -z \"$CARGO_ENCODED_RUSTFLAGS\" ]",
    );
    let answer = checkout.run("scripts/build.sh", &[]);
    assert_eq!(answer.code, Some(0), "{answer:?}");
    let folder = text(&checkout.folder);
    let wanted = format!(
        "--remap-path-prefix=<home>=/home\u{1f}--remap-path-prefix={folder}=/pod \
         build --release --locked --target aarch64-apple-darwin --target-dir target"
    );
    assert_eq!(checkout.read("bin/pod-bounds"), wanted);
    assert_eq!(mode_of(&checkout.folder.join("bin/pod-bounds")), 0o755);
    assert!(checkout.run("scripts/check-program.sh", &[]).is_silent());
}

#[test]
fn a_build_that_fails_leaves_the_program_that_was_there() {
    let checkout = Checkout::new();
    fs::create_dir(checkout.folder.join("bin")).unwrap();
    fs::create_dir_all(checkout.folder.join("target/aarch64-apple-darwin/release")).unwrap();
    checkout.write("target/aarch64-apple-darwin/release/pod-bounds", "of an earlier build");
    for name in ["bin/pod-bounds", "bin/pod-bounds.source"] {
        checkout.write(name, "earlier");
    }
    for (build, test, why) in [
        ("exit 7", "exit 0", ""),
        ("exit 0", "exit 0", ""),
        (
            "printf '%s' \"$HOME\" > \"$made\"",
            "exit 0",
            "the program holds the path of the home folder",
        ),
        ("printf x > \"$made\"", "exit 7", "the tests fail against the program"),
    ] {
        checkout.with_a_cargo(build, test);
        let answer = checkout.run("scripts/build.sh", &[]);
        assert_ne!(answer.code, Some(0), "{build}");
        assert!(answer.said.contains(why), "{answer:?}");
        assert_eq!(checkout.read("bin/pod-bounds"), "earlier", "{build}");
        assert_eq!(checkout.read("bin/pod-bounds.source"), "earlier", "{build}");
    }
}

#[test]
fn a_program_that_is_not_built_from_the_source_beside_it_is_told() {
    let checkout = Checkout::new();
    let is_told = || {
        let answer = checkout.run("scripts/check-program.sh", &[]);
        let why = "bin/pod-bounds is not built from this source: run scripts/build.sh and commit bin\n";
        answer.code == Some(1) && answer.said.ends_with(why)
    };
    assert!(is_told());
    assert_eq!(checkout.run("scripts/build.sh", &[]).code, Some(0));
    assert!(!is_told());
    for name in BUILT_FROM {
        let before = checkout.read(name);
        checkout.write(name, &format!("{before}# changed\n"));
        assert!(is_told(), "{name}");
        checkout.write(name, &before);
    }
    checkout.write("src/new.rs", "");
    assert!(is_told());
    fs::remove_file(checkout.folder.join("src/new.rs")).unwrap();
    assert!(!is_told());
    set_mode(&checkout.folder.join("bin/pod-bounds"), 0o644);
    assert!(is_told());
}

#[test]
fn a_higher_version_goes_out_under_its_tag_on_a_page_with_its_notes_and_on_the_branch() {
    let checkout = Checkout::with_an_origin("0.2.0");
    assert_eq!(checkout.publish().printed, "pod--v0.2.0 is out\n");
    let main = checkout.git(&["rev-parse", "main"]);
    assert_eq!(checkout.at_origin("refs/heads/release"), main);
    assert_eq!(checkout.at_origin("refs/tags/pod--v0.2.0^{}"), main);
    let page = fs::read_to_string(checkout.page()).unwrap();
    let wanted = "release create pod--v0.2.0 --verify-tag --title|pod 0.2.0|--notes|- More.";
    let lines: Vec<&str> = page.lines().collect();
    assert_eq!(
        format!("{}|{}", lines[..5].join(" "), lines[5..].join("|")),
        wanted,
        "{page}"
    );
}

#[test]
fn a_push_that_raises_no_version_puts_nothing_out() {
    let checkout = Checkout::with_an_origin("0.2.0");
    checkout.publish();
    let released = checkout.git(&["rev-parse", "main"]);
    fs::write(checkout.page(), "as it was").unwrap();
    checkout.write("src/main.rs", "second\n");
    checkout.commit("no new version");
    assert_eq!(checkout.publish().printed, "pod--v0.2.0 is out already\n");
    assert_eq!(checkout.at_origin("refs/heads/release"), released);
    assert_eq!(checkout.at_origin("refs/tags/pod--v0.2.0^{}"), released);
    assert_eq!(fs::read_to_string(checkout.page()).unwrap(), "as it was");
}

#[test]
fn a_run_that_was_cut_off_is_finished_by_the_next() {
    let checkout = Checkout::with_an_origin("0.2.0");
    checkout.git(&["tag", "-a", "pod--v0.2.0", "-m", "pod 0.2.0"]);
    checkout.git(&["push", "-q", "origin", "refs/tags/pod--v0.2.0"]);
    checkout.git(&["tag", "-d", "pod--v0.2.0"]);
    assert_eq!(checkout.publish().printed, "pod--v0.2.0 is out\n");
    assert!(checkout.page().exists());
    assert_eq!(
        checkout.at_origin("refs/heads/release"),
        checkout.git(&["rev-parse", "main"])
    );
}

#[test]
fn a_run_for_an_older_version_leaves_the_later_one_that_is_out() {
    let checkout = Checkout::with_an_origin("0.2.0");
    checkout.publish();
    let older = checkout.git(&["rev-parse", "main"]);
    checkout.describe("0.3.0");
    checkout.commit("0.3.0");
    checkout.publish();
    let later = checkout.git(&["rev-parse", "main"]);
    checkout.git(&["reset", "-q", "--hard", &older]);
    assert_eq!(checkout.publish().printed, "pod--v0.2.0 is out already\n");
    assert_eq!(checkout.at_origin("refs/heads/release"), later);
}

#[test]
fn a_branch_release_that_main_does_not_hold_is_left_and_the_run_fails() {
    let checkout = Checkout::with_an_origin("0.2.0");
    checkout.git(&["switch", "-q", "-c", "by-hand", "HEAD~"]);
    checkout.git(&["commit", "-q", "--allow-empty", "-m", "by hand"]);
    checkout.git(&["push", "-q", "origin", "by-hand:release"]);
    let by_hand = checkout.git(&["rev-parse", "by-hand"]);
    checkout.git(&["switch", "-q", "main"]);
    assert_ne!(checkout.run("scripts/publish.sh", &[]).code, Some(0));
    assert_eq!(checkout.at_origin("refs/heads/release"), by_hand);
}
