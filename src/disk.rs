use std::ffi::{CString, c_char, c_int};
use std::fs::{self, Permissions};
use std::io::{self, ErrorKind};
use std::os::unix::fs::PermissionsExt;

pub const WRITE: c_int = 2;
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
    } else if folder.ends_with('/') {
        format!("{folder}{name}")
    } else {
        format!("{folder}/{name}")
    }
}

pub fn tidied(path: &str) -> String {
    let root = if path.starts_with("//") && !path.starts_with("///") {
        "//"
    } else {
        "/"
    };
    let mut kept = Vec::new();
    for part in path.split('/') {
        match part {
            "" | "." => {}
            ".." => drop(kept.pop()),
            _ => kept.push(part),
        }
    }
    format!("{root}{}", kept.join("/"))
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

pub fn real(path: &str) -> String {
    let mut there = path.trim_end_matches('/');
    while !there.is_empty() {
        if let Ok(found) = fs::canonicalize(there) {
            return tidied(&format!("{}{}", found.to_string_lossy(), &path[there.len()..]));
        }
        there = folder_of(there).trim_end_matches('/');
    }
    absolute(path).unwrap_or_else(|_| path.to_string())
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
    replace_by(path, text.as_bytes(), |own_copy| {
        fs::set_permissions(own_copy, Permissions::from_mode(0o755))
    })
}

pub fn replace(path: &str, text: &[u8]) -> io::Result<()> {
    replace_by(path, text, |_| Ok(()))
}

fn replace_by(path: &str, text: &[u8], finish: impl FnOnce(&str) -> io::Result<()>) -> io::Result<()> {
    let own_copy = join(folder_of(path), &format!(".pod-{}", std::process::id()));
    let written = fs::write(&own_copy, text)
        .and_then(|()| finish(&own_copy))
        .and_then(|()| fs::rename(&own_copy, path))
        .map_err(naming(&own_copy));
    if written.is_err() {
        let _ = fs::remove_file(&own_copy);
    }
    written
}

pub fn remove(path: &str) -> io::Result<()> {
    if is_folder(path) {
        fs::remove_dir_all(path).map_err(naming(path))
    } else if is_there(path) {
        fs::remove_file(path).map_err(naming(path))
    } else {
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_path_is_joined_tidied_and_cut_as_text() {
        for (folder, name, joined) in [
            ("/a", "b", "/a/b"),
            ("/a/", "b", "/a/b"),
            ("/", "b", "/b"),
            ("/a", "/b", "/b"),
            ("/a", "", "/a/"),
        ] {
            assert_eq!(join(folder, name), joined);
        }
        for (path, tidy) in [
            ("/", "/"),
            ("//", "//"),
            ("///", "/"),
            ("/a/", "/a"),
            ("//a//b", "//a/b"),
            ("///a", "/a"),
            ("/a/./b", "/a/b"),
            ("/a/../b", "/b"),
            ("/../a", "/a"),
            ("/a/b/../../c", "/c"),
            ("/a/...", "/a/..."),
        ] {
            assert_eq!(tidied(path), tidy);
        }
        for (path, folder) in [
            ("/a/b", "/a"),
            ("/a", "/"),
            ("/", "/"),
            ("//", "//"),
            ("a", ""),
            ("a/b", "a"),
            ("/a//b", "/a"),
            ("//a", "//"),
        ] {
            assert_eq!(folder_of(path), folder);
        }
    }

    #[test]
    fn the_real_path_of_what_is_not_there_is_that_of_the_nearest_folder_that_is() {
        let link = std::env::temp_dir().join(format!("a link to usr {}", std::process::id()));
        std::os::unix::fs::symlink("/usr", &link).unwrap();
        let named = link.to_str().unwrap();
        let found = (real(named), real(&format!("{named}/no such/folder/")));
        fs::remove_file(&link).unwrap();
        assert_eq!(found, ("/usr".to_string(), "/usr/no such/folder".to_string()));
        assert_eq!(real("/no such/folder"), "/no such/folder");
        assert_eq!(real("/"), "/");
        let here = std::env::current_dir().unwrap();
        assert_eq!(real("no such"), format!("{}/no such", here.to_str().unwrap()));
        assert_eq!(real("src"), format!("{}/src", here.to_str().unwrap()));
    }
}
