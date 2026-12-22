use std::ffi::{CString, c_char, c_int};
use std::fs::{self, Permissions};
use std::io::{self, ErrorKind};
use std::os::unix::fs::PermissionsExt;

pub const RUN: c_int = 1;

pub fn is_allowed(path: &str, mode: c_int) -> bool {
    #[allow(unsafe_code)]
    unsafe extern "C" {
        fn access(path: *const c_char, mode: c_int) -> c_int;
    }
    let Ok(path) = CString::new(path) else { return false };
    #[allow(unsafe_code)]
    unsafe {
        access(path.as_ptr(), mode) == 0
    }
}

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

pub fn name_part_of(path: &str) -> &str {
    path.rsplit('/').next().unwrap_or_default()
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

pub fn naming(path: &str) -> impl Fn(io::Error) -> io::Error {
    move |problem| io::Error::new(problem.kind(), format!("{problem}: {path}"))
}

pub fn replace_with_a_script(path: &str, text: &str) -> io::Result<()> {
    let own_copy = join(
        folder_of(path),
        &format!(".pod-{}-{}", std::process::id(), name_part_of(path)),
    );
    let written = fs::write(&own_copy, text)
        .and_then(|()| fs::set_permissions(&own_copy, Permissions::from_mode(0o755)))
        .and_then(|()| fs::rename(&own_copy, path))
        .map_err(naming(&own_copy));
    if written.is_err() {
        let _ = fs::remove_file(&own_copy);
    }
    written
}
