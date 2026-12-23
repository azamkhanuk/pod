mod common;

use std::fs;
use std::path::{Path, PathBuf};
use std::process::Command;

use common::{Answer, Scratch, mode_of, names_in, output_of, set_mode, text};

const REPO: &str = env!("CARGO_MANIFEST_DIR");

type Change<'a> = &'a dyn Fn(&Checkout);

struct Checkout {
    home: Scratch,
    folder: PathBuf,
    programs: PathBuf,
}

impl Checkout {
    fn new() -> Checkout {
        let home = Scratch::new();
        let (folder, programs) = (home.join("a checkout"), home.join("programs"));
        for made in ["scripts", ".claude-plugin"] {
            fs::create_dir_all(folder.join(made)).unwrap();
        }
        fs::create_dir(&programs).unwrap();
        for script in ["scripts/build.sh", "scripts/release.sh", "scripts/publish.sh"] {
            fs::copy(Path::new(REPO).join(script), folder.join(script)).unwrap();
        }
        let checkout = Checkout { home, folder, programs };
        checkout.write(".gitignore", "target/\nbin/pod-bounds\n");
        checkout.describe("0.1.0");
        checkout.with_a_cargo("printf program > \"$made\"", "exit 0");
        checkout.git(&["init", "-q", "-b", "main"]);
        checkout.git(&["config", "user.name", "Somebody"]);
        checkout.git(&["config", "user.email", "somebody@example.com"]);
        checkout.commit("first");
        checkout.git(&["branch", "release"]);
        checkout.describe("0.2.0");
        checkout.commit("second");
        checkout
    }

    fn write(&self, name: &str, words: &str) {
        fs::write(self.folder.join(name), words).unwrap();
    }

    fn describe(&self, version: &str) {
        let manifest = format!("{{\n  \"name\": \"pod\",\n  \"version\": \"{version}\"\n}}\n");
        self.write(".claude-plugin/plugin.json", &manifest);
        self.write("CHANGELOG.md", &format!("# Changelog\n\n## {version}\n\n- More.\n"));
    }

    fn with_a_cargo(&self, build: &str, test: &str) {
        let script = format!(
            "#!/bin/sh\nmade=target/aarch64-apple-darwin/release/pod-bounds\n\
             case \"$1\" in\nbuild) mkdir -p \"$(dirname \"$made\")\"; {build};;\ntest) {test};;\nesac\n"
        );
        fs::write(self.programs.join("cargo"), script).unwrap();
        set_mode(&self.programs.join("cargo"), 0o755);
    }

    fn run(&self, program: &str, words: &[&str]) -> Answer {
        let mut command = Command::new(program);
        let path = format!("{}:{}", text(&self.programs), std::env::var("PATH").unwrap());
        command.args(words).current_dir(&self.folder).env_clear();
        command
            .env("PATH", path)
            .env("HOME", self.home.join("home"))
            .env("TMPDIR", &*self.home);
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

    fn folders_of_a_release(&self) -> usize {
        let names = names_in(&self.home);
        names.iter().filter(|name| name.starts_with("pod-release.")).count()
    }

    fn built(&self) -> PathBuf {
        self.folder.join("bin/pod-bounds")
    }

    fn on_github() -> Checkout {
        let checkout = Checkout::new();
        let origin = text(&checkout.home.join("origin.git")).to_string();
        checkout.git(&["init", "-q", "--bare", &origin]);
        checkout.git(&["remote", "add", "origin", &origin]);
        checkout.git(&["push", "-q", "origin", "main", "release"]);
        checkout.git(&["branch", "-q", "-D", "release"]);
        let page = text(&checkout.page()).to_string();
        let gh = format!(
            "#!/bin/sh\ncase \"$2\" in\nview) [ -e '{page}' ];;\ncreate) printf '%s\\n' \"$@\" > '{page}';;\nesac\n"
        );
        fs::write(checkout.programs.join("gh"), gh).unwrap();
        set_mode(&checkout.programs.join("gh"), 0o755);
        checkout.with_a_cargo("printf 'the program' > \"$made\"; chmod 755 \"$made\"", "exit 0");
        checkout
    }

    fn page(&self) -> PathBuf {
        self.home.join("page.txt")
    }

    fn out(&self) -> String {
        self.git(&["ls-remote", "origin"])
    }
}

#[test]
fn a_build_puts_the_program_in_place() {
    let checkout = Checkout::new();
    checkout.with_a_cargo(
        "printf '%s' \"$CARGO_ENCODED_RUSTFLAGS $*\" > \"$made\"; chmod 755 \"$made\"",
        "exit 0",
    );
    let home = text(&checkout.home.join("home")).to_string();
    let answer = checkout.run("scripts/build.sh", &[]);
    assert_eq!(answer.code, Some(1), "{answer:?}");
    assert!(answer.said.contains("holds the path of the home folder"), "{answer:?}");
    assert!(!checkout.built().exists());
    checkout.with_a_cargo(
        &format!(
            "printf '%s' \"$CARGO_ENCODED_RUSTFLAGS $*\" | sed 's|{home}|<home>|g' > \"$made\"; chmod 755 \"$made\""
        ),
        "exit 0",
    );
    let answer = checkout.run("scripts/build.sh", &[]);
    assert_eq!(answer.code, Some(0), "{answer:?}");
    let folder = text(&checkout.folder);
    let wanted = format!(
        "--remap-path-prefix=<home>=/home\u{1f}--remap-path-prefix={folder}=/pod \
         build --release --locked --target aarch64-apple-darwin --target-dir target"
    );
    assert_eq!(fs::read_to_string(checkout.built()).unwrap(), wanted);
    assert_eq!(mode_of(&checkout.built()), 0o755);
}

#[test]
fn a_build_that_fails_leaves_the_program_that_was_there() {
    let checkout = Checkout::new();
    fs::create_dir(checkout.folder.join("bin")).unwrap();
    fs::create_dir_all(checkout.folder.join("target/aarch64-apple-darwin/release")).unwrap();
    checkout.write("target/aarch64-apple-darwin/release/pod-bounds", "of an earlier build");
    for build in ["exit 7", "exit 0", "printf '%s' \"$HOME\" > \"$made\""] {
        fs::write(checkout.built(), "earlier").unwrap();
        checkout.with_a_cargo(build, "exit 0");
        assert_ne!(checkout.run("scripts/build.sh", &[]).code, Some(0));
        assert_eq!(fs::read_to_string(checkout.built()).unwrap(), "earlier");
    }
}

#[test]
fn a_release_is_one_commit_that_adds_the_program_and_is_not_pushed() {
    let checkout = Checkout::new();
    for version in ["0.2.0", "0.10.0"] {
        if version != "0.2.0" {
            checkout.describe(version);
            checkout.commit("third");
        }
        checkout.with_a_cargo(
            &format!("printf {version} > \"$made\"; chmod 755 \"$made\""),
            "[ -x \"$POD_BOUNDS_PROGRAM\" ]",
        );
        let before = checkout.git(&["rev-parse", "release"]);
        let answer = checkout.run("scripts/release.sh", &[]);
        assert_eq!(answer.code, Some(0), "{answer:?}");
        assert!(answer.printed.contains("Nothing is pushed."), "{answer:?}");
        let parents = checkout.git(&["show", "-s", "--format=%P|%s|%an", "release"]);
        let main = checkout.git(&["rev-parse", "main"]);
        assert_eq!(parents, format!("{before} {main}|chore: release {version}|Somebody"));
        assert_eq!(checkout.git(&["show", "release:bin/pod-bounds"]), version);
        assert_eq!(
            checkout.git(&["diff", "--name-status", "main", "release"]),
            "A\tbin/pod-bounds"
        );
        assert!(
            checkout
                .git(&["ls-tree", "release", "bin/pod-bounds"])
                .starts_with("100755 ")
        );
        assert_eq!(checkout.git(&["status", "--porcelain"]), "");
        let folder = answer
            .printed
            .lines()
            .next()
            .unwrap()
            .rsplit(", in ")
            .next()
            .unwrap()
            .to_string();
        assert!(folder.starts_with(text(&checkout.home)), "{folder}");
        assert_eq!(
            fs::read_to_string(Path::new(&folder).join("bin/pod-bounds")).unwrap(),
            version
        );
    }
}

#[test]
fn a_release_is_refused_and_the_branch_left_as_it_was() {
    let cases: [(&str, Change); 13] = [
        ("release would differ from main by more than the program", &|checkout| {
            checkout.git(&["checkout", "-q", "release"]);
            checkout.write("by-hand.txt", "");
            checkout.commit("by hand");
            checkout.git(&["checkout", "-q", "main"]);
        }),
        ("main changed while the program was built and tried", &|checkout| {
            checkout.with_a_cargo("printf x > \"$made\"", "git commit -q --allow-empty -m meanwhile");
        }),
        ("main changed while the program was built and tried", &|checkout| {
            checkout.with_a_cargo("printf x > \"$made\"", "echo more >> CHANGELOG.md");
        }),
        ("there is no branch release here", &|checkout| {
            drop(checkout.git(&["branch", "-q", "-m", "release", "elsewhere"]))
        }),
        ("release lacks commits that origin/release has", &|checkout| {
            drop(checkout.git(&["update-ref", "refs/remotes/origin/release", "main"]))
        }),
        ("this checkout is not on main", &|checkout| {
            drop(checkout.git(&["switch", "-q", "-c", "other"]))
        }),
        ("main has work that is not committed", &|checkout| {
            checkout.write("new.txt", "")
        }),
        ("version 0.1.0 is not higher than the 0.1.0 on release", &|checkout| {
            checkout.describe("0.1.0");
            checkout.commit("same");
        }),
        ("version 0.0.9 is not higher than the 0.1.0 on release", &|checkout| {
            checkout.describe("0.0.9");
            checkout.commit("lower");
        }),
        ("CHANGELOG.md has no lines for 0.2.0", &|checkout| {
            checkout.write("CHANGELOG.md", "# Changelog\n\n## 0.2.0-beta\n");
            checkout.commit("no lines");
        }),
        ("the program could not be built", &|checkout| {
            checkout.with_a_cargo("exit 7", "exit 0")
        }),
        ("the tests fail against the built program", &|checkout| {
            checkout.with_a_cargo("printf x > \"$made\"", "exit 7");
        }),
        ("main could not be merged into release", &|checkout| {
            checkout.git(&["switch", "-q", "release"]);
            checkout.write("CHANGELOG.md", "theirs\n");
            checkout.commit("another");
            checkout.git(&["switch", "-q", "main"]);
        }),
    ];
    for (why, change) in cases {
        let checkout = Checkout::new();
        change(&checkout);
        let branches = || {
            checkout.git(&[
                "for-each-ref",
                "--format=%(refname) %(objectname)",
                "refs/heads/release",
            ])
        };
        let before = branches();
        let answer = checkout.run("scripts/release.sh", &[]);
        assert_eq!(answer.code, Some(1), "{why}: {answer:?}");
        assert!(
            answer
                .said
                .ends_with(&format!("release: {why}, so nothing was released\n")),
            "{why}: {answer:?}"
        );
        assert_eq!(branches(), before, "{why}");
        assert_eq!(checkout.git(&["worktree", "list"]).lines().count(), 1, "{why}");
        assert_eq!(checkout.folders_of_a_release(), 0, "{why}");
    }
}

#[test]
fn a_release_that_cannot_be_put_on_its_branch_leaves_no_work_tree_behind() {
    let taken = Checkout::new();
    taken.git(&["worktree", "add", "-q", "../taken", "release"]);
    let unsigned = Checkout::new();
    unsigned.write(".git/hooks/pre-merge-commit", "#!/bin/sh\nexit 1\n");
    unsigned.write(".git/hooks/pre-commit", "#!/bin/sh\nexit 1\n");
    for hook in ["pre-merge-commit", "pre-commit"] {
        set_mode(&unsigned.folder.join(".git/hooks").join(hook), 0o755);
    }
    let moved = Checkout::new();
    let takes_it = "[ -e ../taken ] || git worktree add -q ../taken release";
    moved.write(
        ".git/hooks/commit-msg",
        &format!(
            "#!/bin/sh\ncd '{}'\nunset GIT_DIR GIT_INDEX_FILE\n{takes_it}\n",
            text(&moved.folder)
        ),
    );
    set_mode(&moved.folder.join(".git/hooks/commit-msg"), 0o755);
    for (checkout, why, trees) in [
        (moved, "the branch release could not be moved", 2),
        (taken, "release is checked out in another work tree", 2),
        (unsigned, "the release could not be committed", 1),
    ] {
        let before = checkout.git(&["rev-parse", "release"]);
        let answer = checkout.run("scripts/release.sh", &[]);
        assert_eq!(answer.code, Some(1), "{why}: {answer:?}");
        assert!(
            answer
                .said
                .ends_with(&format!("release: {why}, so nothing was released\n")),
            "{answer:?}"
        );
        assert_eq!(checkout.git(&["rev-parse", "release"]), before, "{why}");
        assert_eq!(checkout.git(&["worktree", "list"]).lines().count(), trees, "{why}");
        assert_eq!(checkout.folders_of_a_release(), 0, "{why}");
    }
}

#[test]
fn a_commit_that_came_to_the_branch_release_meanwhile_is_kept() {
    let checkout = Checkout::new();
    checkout.write(
        ".git/hooks/commit-msg",
        "#!/bin/sh\nother=$(git commit-tree -p release -m other 'release^{tree}')\ngit update-ref refs/heads/release \"$other\"\n",
    );
    set_mode(&checkout.folder.join(".git/hooks/commit-msg"), 0o755);
    let answer = checkout.run("scripts/release.sh", &[]);
    assert_eq!(answer.code, Some(1), "{answer:?}");
    assert!(
        answer.said.contains("the branch release could not be moved"),
        "{answer:?}"
    );
    assert_eq!(checkout.git(&["log", "-1", "--format=%s", "release"]).trim(), "other");
}

#[test]
fn a_higher_version_goes_out_on_the_branch_under_its_tag_and_on_a_page_with_its_notes() {
    let checkout = Checkout::on_github();
    let answer = checkout.run("scripts/publish.sh", &[]);
    assert_eq!(answer.code, Some(0), "{answer:?}");
    checkout.git(&["fetch", "-q", "--tags", "origin"]);
    let released = checkout.git(&["rev-parse", "origin/release"]);
    assert_eq!(checkout.git(&["rev-parse", "pod--v0.2.0^{commit}"]), released);
    assert_eq!(checkout.git(&["show", "pod--v0.2.0:bin/pod-bounds"]), "the program");
    let main = checkout.git(&["rev-parse", "origin/main"]);
    assert_eq!(checkout.git(&["rev-parse", "pod--v0.2.0^2"]), main);
    let page = fs::read_to_string(checkout.page()).unwrap();
    let wanted = [
        "release",
        "create",
        "pod--v0.2.0",
        "--verify-tag",
        "--title",
        "pod 0.2.0",
        "--notes",
        "- More.",
    ];
    assert_eq!(page.lines().collect::<Vec<_>>(), wanted);
}

#[test]
fn a_version_that_is_out_is_not_built_again_and_gets_only_what_it_lacks() {
    let checkout = Checkout::on_github();
    assert_eq!(checkout.run("scripts/publish.sh", &[]).code, Some(0));
    checkout.write(
        "CHANGELOG.md",
        "# Changelog\n\n## 0.2.0\n\n- Reworded.\n\n## 0.1.0\n\n- Older.\n",
    );
    checkout.commit("no new version");
    checkout.with_a_cargo("exit 7", "exit 7");
    let before = (checkout.out(), fs::read(checkout.page()).unwrap());
    let answer = checkout.run("scripts/publish.sh", &[]);
    assert_eq!(answer.code, Some(0), "{answer:?}");
    assert!(answer.printed.contains("pod--v0.2.0 is out already"), "{answer:?}");
    assert_eq!((checkout.out(), fs::read(checkout.page()).unwrap()), before);
    checkout.git(&["push", "-q", "origin", ":refs/tags/pod--v0.2.0"]);
    checkout.git(&["tag", "-d", "pod--v0.2.0"]);
    fs::remove_file(checkout.page()).unwrap();
    assert_eq!(checkout.run("scripts/publish.sh", &[]).code, Some(0));
    assert!(checkout.out().contains("refs/tags/pod--v0.2.0"));
    let page = fs::read_to_string(checkout.page()).unwrap();
    assert!(page.ends_with("--notes\n- Reworded.\n"), "{page}");
}

#[test]
fn a_version_that_cannot_be_released_puts_nothing_out() {
    for (build, test) in [("exit 7", "exit 0"), ("printf x > \"$made\"", "exit 7")] {
        let checkout = Checkout::on_github();
        checkout.with_a_cargo(build, test);
        let before = checkout.out();
        let answer = checkout.run("scripts/publish.sh", &[]);
        assert_eq!(answer.code, Some(1), "{answer:?}");
        assert_eq!(checkout.out(), before);
        assert!(!checkout.page().exists());
    }
}

#[test]
fn a_run_for_an_older_commit_leaves_the_later_version_that_is_out() {
    let checkout = Checkout::on_github();
    let older = checkout.git(&["rev-parse", "main"]);
    checkout.describe("0.3.0");
    checkout.commit("third");
    assert_eq!(checkout.run("scripts/publish.sh", &[]).code, Some(0));
    let before = checkout.out();
    checkout.git(&["reset", "-q", "--hard", &older]);
    let answer = checkout.run("scripts/publish.sh", &[]);
    assert_eq!(answer.code, Some(0), "{answer:?}");
    assert!(
        answer.printed.contains("a later version than 0.2.0 is out already"),
        "{answer:?}"
    );
    assert_eq!(checkout.out(), before);
}
