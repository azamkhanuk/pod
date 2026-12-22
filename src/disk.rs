use std::fs;
use std::io::{self, ErrorKind};

pub fn is_file(path: &str) -> bool {
    fs::metadata(path).is_ok_and(|found| found.is_file())
}

pub fn is_folder(path: &str) -> bool {
    fs::metadata(path).is_ok_and(|found| found.is_dir())
}

pub fn is_there(path: &str) -> bool {
    fs::symlink_metadata(path).is_ok()
}

pub fn join(folder: &str, name: &str) -> String {
    if name.starts_with('/') {
        name.to_string()
    } else if folder.is_empty() || folder.ends_with('/') {
        format!("{folder}{name}")
    } else {
        format!("{folder}/{name}")
    }
}

pub fn tidied(path: &str) -> String {
    let root = match path.len() - path.trim_start_matches('/').len() {
        0 => "",
        2 => "//",
        _ => "/",
    };
    let mut kept: Vec<&str> = Vec::new();
    for part in path.split('/') {
        match part {
            "" | "." => {}
            ".." if kept.last().is_some_and(|last| *last != "..") => {
                kept.pop();
            }
            ".." if !root.is_empty() => {}
            _ => kept.push(part),
        }
    }
    let path = format!("{root}{}", kept.join("/"));
    if path.is_empty() { ".".to_string() } else { path }
}

pub fn absolute(path: &str) -> io::Result<String> {
    if path.starts_with('/') {
        return Ok(tidied(path));
    }
    let here = std::env::current_dir()?;
    Ok(tidied(&join(&here.to_string_lossy(), path)))
}

pub fn folder_of(path: &str) -> &str {
    let folder = &path[..path.rfind('/').map_or(0, |at| at + 1)];
    match folder.trim_end_matches('/') {
        "" => folder,
        trimmed => trimmed,
    }
}

pub fn read_text(path: &str) -> io::Result<String> {
    let text = String::from_utf8(fs::read(path)?).map_err(|problem| io::Error::new(ErrorKind::InvalidData, problem))?;
    Ok(text.replace("\r\n", "\n").replace('\r', "\n"))
}

pub fn without_white_space_around(text: &str) -> &str {
    text.trim_matches(|letter: char| letter.is_whitespace() || ('\x1c'..='\x1f').contains(&letter))
}
