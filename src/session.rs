use std::io::{self, ErrorKind};

use crate::disk::{
    absolute, folder_of, is_file, is_folder, is_there, join, read_text, tidied, without_white_space_around,
};
use crate::run_files::{PASSED_THROUGH, RunFolder};

pub fn git_folder_at(folder: &str) -> io::Result<Option<String>> {
    let dot_git = join(folder, ".git");
    if is_folder(&dot_git) {
        return Ok(Some(dot_git));
    }
    if !is_file(&dot_git) {
        return Ok(None);
    }
    let text = match read_text(&dot_git) {
        Ok(text) => text,
        Err(problem) if problem.kind() == ErrorKind::InvalidData => return Err(problem),
        Err(_) => return Ok(None),
    };
    let first = without_white_space_around(text.split('\n').next().unwrap_or_default());
    Ok(first
        .strip_prefix("gitdir:")
        .map(|named| tidied(&join(folder, without_white_space_around(named)))))
}

fn git_folder_above(start: &str) -> io::Result<Option<String>> {
    let mut folder = absolute(start)?;
    loop {
        let found = git_folder_at(&folder)?;
        if found.is_some() || is_there(&join(&folder, ".git")) {
            return Ok(found);
        }
        let parent = folder_of(&folder).to_string();
        if parent == folder {
            return Ok(None);
        }
        folder = parent;
    }
}

pub fn bounds_in_force(folders: &[String]) -> Option<RunFolder> {
    folders
        .iter()
        .filter(|folder| !folder.is_empty())
        .filter_map(|folder| git_folder_above(folder).ok().flatten())
        .map(RunFolder::new)
        .find(|run| is_file(&run.marker()))
}

pub fn put_back(run: &RunFolder, before_a_wait: impl FnOnce()) -> io::Result<()> {
    if !is_file(&run.config()) || run.has_its_push_hook() {
        return Ok(());
    }
    run.alone(before_a_wait, || {
        if !is_file(&run.config()) {
            return Ok(());
        }
        run.write_push_hook()?;
        PASSED_THROUGH
            .iter()
            .filter(|name| !is_there(&run.hook(name)))
            .try_for_each(|name| run.write_pass_through(name))
    })
}
