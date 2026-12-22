use std::fs::{self, File, OpenOptions};
use std::io::{self, ErrorKind, Write};
use std::process::Command;

use crate::disk::{
    RUN, WRITE, absolute, folder_of, is_allowed, is_file, is_folder, is_there, join, naming, read_text, real, remove,
    replace, without_white_space_around,
};
use crate::run_files::{CONFIG, PASSED_THROUGH, RunFolder};
use crate::session::git_folder_at;

const PLUGIN_IS_OFF: &str = "the pod plugin is not on in this session, so the bounds would not hold and nothing was set: \
     install it with `claude plugin install pod@azamkhanuk` and start a new session";

#[derive(Debug, PartialEq)]
pub enum Shown {
    NotBounded,
    Bounded(String),
    NotHeldByGit { marker: String, why: String },
}

pub fn set(folder: &str, text_file: &str) -> Result<String, String> {
    let tree = Tree::of(folder)?.ok_or_else(|| format!("{folder} is no git work tree, so nothing was set"))?;
    if tree.is_a_main_checkout() {
        return Err(format!(
            "{folder} is a main checkout and not a work tree of its own, so nothing was set"
        ));
    }
    let text = read_text(text_file).map_err(|problem| format!("the text could not be read: {problem}: {text_file}"))?;
    if without_white_space_around(&text).is_empty() {
        return Err(format!("{text_file} holds no words, so nothing was set"));
    }
    if !plugin_is_on() {
        return Err(PLUGIN_IS_OFF.to_string());
    }
    tree.run.alone(say_that_it_waits, || {
        let mut undo = Vec::new();
        tree.bind(&text, &mut undo).map_err(|problem| {
            for step in undo.into_iter().rev() {
                let _ = step();
            }
            let why = problem.said(|error| {
                format!("`git` could not be started or a file of the run could not be written ({error})")
            });
            format!("{why}, so nothing was set")
        })?;
        Ok(tree.run.marker())
    })
}

pub fn show(folder: &str) -> Result<Shown, String> {
    let Some(tree) = Tree::of(folder)?.filter(|tree| is_file(&tree.run.marker())) else {
        return Ok(Shown::NotBounded);
    };
    let marker = tree.run.marker();
    let why = match tree.hooks_folder_git_names() {
        Ok(named) if real(&named) == real(&tree.run.hooks()) => return Ok(Shown::Bounded(marker)),
        Ok(named) => format!("it names {named} as the hooks folder, and not the run's own"),
        Err(problem) => problem.said(|error| format!("`git` could not be started ({error})")),
    };
    Ok(Shown::NotHeldByGit { marker, why })
}

pub fn clear(folder: &str) -> Result<(), String> {
    if !is_folder(folder) {
        return Err(format!("{folder} is no folder, so nothing was cleared"));
    }
    let Some(tree) = Tree::of(folder)?.filter(|tree| !tree.is_a_main_checkout()) else {
        return Ok(());
    };
    let git_folder = tree.run.git_folder();
    tree.run.alone(say_that_it_waits, || {
        let left = [tree.run.hooks(), tree.run.config(), tree.run.marker()];
        if left.iter().any(|path| is_there(path)) && !is_allowed(git_folder, WRITE) {
            return Err(format!(
                "{git_folder} cannot be written to, so {folder} is still bounded and nothing was removed"
            ));
        }
        tree.take_out_the_include().map_err(|problem| {
            let why = problem
                .said(|error| format!("`git` could not be started or the config could not be written ({error})"));
            format!(
                "the run's include could not be taken out of the repository's config ({why}), \
                 so {folder} is still bounded and nothing was removed"
            )
        })?;
        left.iter().try_for_each(|path| remove(path)).map_err(|error| {
            format!(
                "the run's include is out of the repository's config, so git itself refuses no push from {folder} now, \
                 and what is left of the run there could not be removed ({error})"
            )
        })
    })
}

enum Problem {
    Said(String),
    Failed(io::Error),
}

impl Problem {
    fn said(self, of_a_failure: impl FnOnce(io::Error) -> String) -> String {
        match self {
            Problem::Said(words) => words,
            Problem::Failed(error) => of_a_failure(error),
        }
    }
}

impl From<io::Error> for Problem {
    fn from(error: io::Error) -> Problem {
        Problem::Failed(error)
    }
}

type Step = Box<dyn FnOnce() -> Result<(), Problem>>;

struct Tree {
    root: String,
    run: RunFolder,
}

impl Tree {
    fn of(folder: &str) -> Result<Option<Tree>, String> {
        Tree::above(folder).map_err(|problem| format!("the git work tree of {folder} could not be read: {problem}"))
    }

    fn above(folder: &str) -> io::Result<Option<Tree>> {
        let mut root = absolute(folder)?;
        if !is_folder(&root) {
            return Ok(None);
        }
        while !is_there(&join(&root, ".git")) {
            let parent = folder_of(&root).to_string();
            if parent == root {
                return Ok(None);
            }
            root = parent;
        }
        let git_folder = git_folder_at(&root)?.filter(|git_folder| is_folder(git_folder));
        Ok(git_folder.map(|git_folder| Tree {
            root,
            run: RunFolder::new(git_folder),
        }))
    }

    fn is_a_main_checkout(&self) -> bool {
        is_folder(&join(&self.root, ".git"))
    }

    fn bind(&self, text: &str, undo: &mut Vec<Step>) -> Result<(), Problem> {
        let (shared, name) = self.shared_config_and_name()?;
        let (hooks, config, marker) = (self.run.hooks(), self.run.config(), self.run.marker());
        let theirs = self.hooks_of_the_repository(folder_of(&shared))?;
        remove_if_undone(&hooks, undo);
        self.run.write_push_hook()?;
        for name in PASSED_THROUGH.into_iter().chain(theirs.iter().map(String::as_str)) {
            self.run.write_pass_through(name)?;
        }
        remove_if_undone(&config, undo);
        let written = git(&["config", "--file", &config, "core.hooksPath", &hooks])?;
        if written.code != 0 {
            return Err(Problem::Said(format!(
                "the run's config file could not be written ({})",
                written.said
            )));
        }
        let gone = names_of_trees_that_are_gone(&shared)?;
        self.put_in_the_include(&shared, &name, &gone, undo)?;
        let named = self.hooks_folder_git_names();
        if !named.as_ref().is_ok_and(|named| real(named) == real(&hooks)) {
            let named = match named {
                Err(Problem::Failed(error)) => return Err(Problem::Failed(error)),
                Ok(words) | Err(Problem::Said(words)) => words,
            };
            return Err(Problem::Said(format!(
                "git names {named} as the hooks folder of {} and not the run's own, so it would refuse no push",
                self.root
            )));
        }
        put_back_if_undone(&marker, undo)?;
        replace(&marker, text.as_bytes())?;
        for other in gone {
            if holds_include(&shared, &other)? {
                git(&["config", "--file", &shared, "--unset-all", &include_key(&other)])?;
            }
        }
        Ok(())
    }

    fn put_in_the_include(
        &self,
        shared: &str,
        name: &str,
        gone: &[String],
        undo: &mut Vec<Step>,
    ) -> Result<(), Problem> {
        let had = holds_include(shared, name)?;
        let rewritten = rewrite(shared, |config| {
            let kept = gone
                .iter()
                .fold(config.to_vec(), |config, other| without_include(&config, other));
            if had { kept } else { with_include(&kept, name) }
        });
        let (before, after) = rewritten.map_err(|problem| match problem {
            Problem::Said(why) => Problem::Said(format!("the repository's config could not be written: {why}")),
            failed => failed,
        })?;
        let (shared, name) = (shared.to_string(), name.to_string());
        undo.push(Box::new(move || {
            let as_it_was = |config: &[u8]| match config {
                config if config == after => before,
                config if had => config.to_vec(),
                config => without_include(config, &name),
            };
            rewrite(&shared, as_it_was).map(drop)
        }));
        Ok(())
    }

    fn take_out_the_include(&self) -> Result<(), Problem> {
        let (shared, name) = self.shared_config_and_name()?;
        if !holds_include(&shared, &name)? {
            return Ok(());
        }
        rewrite(&shared, |config| without_include(config, &name))?;
        if !holds_include(&shared, &name)? {
            return Ok(());
        }
        let unset = git(&["config", "--file", &shared, "--unset-all", &include_key(&name)])?;
        match unset.code {
            0 => Ok(()),
            code if unset.said.is_empty() => Err(Problem::Said(format!("git config exited {code}"))),
            _ => Err(Problem::Said(unset.said)),
        }
    }

    fn shared_config_and_name(&self) -> Result<(String, String), Problem> {
        let root = &self.root;
        let common = git(&["-C", root, "rev-parse", "--path-format=absolute", "--git-common-dir"])?;
        if common.code != 0 {
            return Err(Problem::Said(format!("git could not read {root} ({})", common.said)));
        }
        let (own, repositorys) = (real(self.run.git_folder()), real(&common.printed));
        let name = match own.strip_prefix(&repositorys) {
            Some("") => ".",
            Some(inside) if inside.starts_with('/') => &inside[1..],
            _ => {
                return Err(Problem::Said(format!(
                    "{root} keeps its git folder outside its repository's"
                )));
            }
        };
        Ok((join(&common.printed, "config"), name.to_string()))
    }

    fn hooks_folder_git_names(&self) -> Result<String, Problem> {
        let named = git(&[
            "-C",
            &self.root,
            "rev-parse",
            "--path-format=absolute",
            "--git-path",
            "hooks",
        ])?;
        if named.code == 0 {
            Ok(named.printed)
        } else {
            Err(Problem::Said(named.said))
        }
    }

    fn hooks_of_the_repository(&self, common: &str) -> io::Result<Vec<String>> {
        let listed = git(&["-C", &self.root, "config", "--type=path", "--get-all", "core.hooksPath"])?;
        let named = listed
            .printed
            .lines()
            .rfind(|path| !path.is_empty() && *path != self.run.hooks());
        let theirs = match named {
            Some(named) => join(&self.root, named),
            None => join(common, "hooks"),
        };
        let Ok(entries) = fs::read_dir(&theirs) else {
            return Ok(Vec::new());
        };
        Ok(entries
            .flatten()
            .filter_map(|entry| entry.file_name().into_string().ok())
            .filter(|name| name != "pre-push" && !name.ends_with(".sample"))
            .filter(|name| is_file(&join(&theirs, name)) && is_allowed(&join(&theirs, name), RUN))
            .collect())
    }
}

fn remove_if_undone(path: &str, undo: &mut Vec<Step>) {
    if !is_there(path) {
        let path = path.to_string();
        undo.push(Box::new(move || Ok(remove(&path)?)));
    }
}

fn put_back_if_undone(path: &str, undo: &mut Vec<Step>) -> io::Result<()> {
    match fs::read(path) {
        Ok(held) => {
            let path = path.to_string();
            undo.push(Box::new(move || Ok(replace(&path, &held)?)));
        }
        Err(problem) if problem.kind() == ErrorKind::NotFound => remove_if_undone(path, undo),
        Err(problem) => return Err(naming(path)(problem)),
    }
    Ok(())
}

fn say_that_it_waits() {
    eprintln!("pod-bounds: waits for another pod-bounds that is at work on this work tree");
}

fn plugin_is_on() -> bool {
    let Ok(program) = std::env::current_exe().and_then(|program| program.canonicalize()) else {
        return false;
    };
    let folders = std::env::var_os("PATH").unwrap_or_default();
    std::env::split_paths(&folders)
        .filter(|folder| !folder.as_os_str().is_empty())
        .any(|folder| {
            folder
                .canonicalize()
                .is_ok_and(|folder| Some(folder.as_path()) == program.parent())
        })
}

struct Git {
    code: i32,
    printed: String,
    said: String,
}

fn git(words: &[&str]) -> io::Result<Git> {
    let done = Command::new("git").args(words).output()?;
    let stripped = |bytes: &[u8]| without_white_space_around(&String::from_utf8_lossy(bytes)).to_string();
    Ok(Git {
        code: done.status.code().unwrap_or(-1),
        printed: stripped(&done.stdout),
        said: stripped(&done.stderr),
    })
}

fn names_of_trees_that_are_gone(shared: &str) -> io::Result<Vec<String>> {
    let own_includes = r"^includeif\.gitdir:\./.+\.path$";
    let listed = git(&["config", "--file", shared, "-z", "--get-regexp", own_includes])?;
    let names = listed.printed.split('\0').filter_map(|entry| {
        let (key, value) = entry.split_once('\n')?;
        let name = key.strip_prefix("includeif.gitdir:./")?.strip_suffix(".path")?;
        (value == format!("{name}/{CONFIG}")).then_some(name)
    });
    Ok(names
        .filter(|name| !is_folder(&join(folder_of(shared), name)))
        .map(str::to_string)
        .collect())
}

fn holds_include(shared: &str, name: &str) -> io::Result<bool> {
    Ok(git(&["config", "--file", shared, "--get", &include_key(name)])?.code == 0)
}

fn include_key(name: &str) -> String {
    format!("includeIf.gitdir:./{name}.path")
}

fn include_text(name: &str) -> String {
    if name
        .bytes()
        .all(|letter| letter.is_ascii_alphanumeric() || b"._/-".contains(&letter))
    {
        return format!("[includeIf \"gitdir:./{name}\"]\n\tpath = {name}/{CONFIG}");
    }
    let name = name.replace('\\', r"\\").replace('"', "\\\"");
    format!("[includeIf \"gitdir:./{name}\"]\n\tpath = \"{name}/{CONFIG}\"")
}

fn with_include(config: &[u8], name: &str) -> Vec<u8> {
    let section = include_text(name);
    let added = match config {
        [] | [.., b'\n'] => format!("{section}\n"),
        _ => format!("\n{section}"),
    };
    [config, added.as_bytes()].concat()
}

fn without_include(config: &[u8], name: &str) -> Vec<u8> {
    let section = include_text(name);
    if let Some(kept) = config.strip_suffix(format!("\n{section}").as_bytes()) {
        return kept.to_vec();
    }
    let section = format!("{section}\n");
    match config
        .windows(section.len())
        .position(|part| part == section.as_bytes())
    {
        Some(at) => [&config[..at], &config[at + section.len()..]].concat(),
        None => config.to_vec(),
    }
}

fn rewrite(path: &str, change: impl FnOnce(&[u8]) -> Vec<u8>) -> Result<(Vec<u8>, Vec<u8>), Problem> {
    let path = real(path);
    let lock = format!("{path}.lock");
    let held = OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(&lock)
        .map_err(|error| match error.kind() {
            ErrorKind::AlreadyExists => Problem::Said(format!("another program holds it, since {lock} is there")),
            _ => Problem::Failed(naming(&lock)(error)),
        })?;
    let rewritten = rewrite_through(held, &lock, &path, change);
    if !rewritten.as_ref().is_ok_and(|(before, after)| before != after) {
        fs::remove_file(&lock).map_err(naming(&lock))?;
    }
    Ok(rewritten.map_err(naming(&path))?)
}

fn rewrite_through(
    mut held: File,
    lock: &str,
    path: &str,
    change: impl FnOnce(&[u8]) -> Vec<u8>,
) -> io::Result<(Vec<u8>, Vec<u8>)> {
    let before = fs::read(path)?;
    let after = change(&before);
    if after != before {
        held.write_all(&after)?;
        fs::set_permissions(lock, fs::metadata(path)?.permissions())?;
        fs::rename(lock, path)?;
    }
    Ok((before, after))
}
