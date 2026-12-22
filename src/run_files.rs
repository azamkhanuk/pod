use std::fs::{self, File, TryLockError};
use std::io;

use crate::disk::{RUN, is_allowed, join, naming, replace_with_a_script};
use crate::refusal;

pub const CONFIG: &str = "pod-bounds.gitconfig";
const PUSH_HOOK: &str = "pre-push";
pub const PASSED_THROUGH: [&str; 27] = [
    "applypatch-msg",
    "pre-applypatch",
    "post-applypatch",
    "pre-commit",
    "pre-merge-commit",
    "prepare-commit-msg",
    "commit-msg",
    "post-commit",
    "pre-rebase",
    "post-checkout",
    "post-merge",
    "pre-receive",
    "update",
    "proc-receive",
    "post-receive",
    "post-update",
    "reference-transaction",
    "push-to-checkout",
    "pre-auto-gc",
    "post-rewrite",
    "sendemail-validate",
    "fsmonitor-watchman",
    "p4-changelist",
    "p4-prepare-changelist",
    "p4-post-changelist",
    "p4-pre-submit",
    "post-index-change",
];

pub struct RunFolder {
    git_folder: String,
}

impl RunFolder {
    pub fn new(git_folder: String) -> RunFolder {
        RunFolder { git_folder }
    }

    pub fn git_folder(&self) -> &str {
        &self.git_folder
    }

    pub fn alone<Done>(&self, before_a_wait: impl FnOnce(), work: impl FnOnce() -> Done) -> Done {
        let _until_the_work_is_done = self.held(before_a_wait);
        work()
    }

    fn held(&self, before_a_wait: impl FnOnce()) -> io::Result<File> {
        let folder = File::open(&self.git_folder)?;
        match folder.try_lock() {
            Ok(()) => {}
            Err(TryLockError::WouldBlock) => {
                before_a_wait();
                folder.lock()?;
            }
            Err(TryLockError::Error(problem)) => return Err(problem),
        }
        Ok(folder)
    }

    pub fn marker(&self) -> String {
        join(&self.git_folder, "pod-bounds.md")
    }

    pub fn config(&self) -> String {
        join(&self.git_folder, CONFIG)
    }

    pub fn hooks(&self) -> String {
        join(&self.git_folder, "pod-hooks")
    }

    pub fn hook(&self, name: &str) -> String {
        join(&self.hooks(), name)
    }

    pub fn has_its_push_hook(&self) -> bool {
        let path = self.hook(PUSH_HOOK);
        fs::read(&path).is_ok_and(|held| held == self.push_hook_text().as_bytes()) && is_allowed(&path, RUN)
    }

    pub fn write_push_hook(&self) -> io::Result<()> {
        fs::create_dir_all(self.hooks()).map_err(naming(&self.hooks()))?;
        replace_with_a_script(&self.hook(PUSH_HOOK), &self.push_hook_text())
    }

    pub fn write_pass_through(&self, name: &str) -> io::Result<()> {
        replace_with_a_script(&self.hook(name), &pass_through_text(&self.hooks()))
    }

    fn push_hook_text(&self) -> String {
        let words = refusal::words(&self.marker(), refusal::PUSH_HOOK) + " Only the owner lifts these bounds.";
        format!("#!/bin/sh\nprintf '%s\\n' {} >&2\nexit 1\n", quoted_for_a_shell(&words))
    }
}

fn pass_through_text(hooks: &str) -> String {
    let own = quoted_for_a_shell(hooks);
    format!(
        r#"#!/bin/sh
own={own}
folder=
while IFS= read -r path; do
  [ "$path" = "$own" ] || folder=$path
done <<POD
$(git config --type=path --get-all core.hooksPath)
POD
[ -n "$folder" ] || folder=$(git rev-parse --git-common-dir)/hooks
hook=$folder/${{0##*/}}
[ -f "$hook" ] && [ -x "$hook" ] || exit 0
exec "$hook" "$@"
"#
    )
}

fn quoted_for_a_shell(words: &str) -> String {
    format!("'{}'", words.replace('\'', r"'\''"))
}
