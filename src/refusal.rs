pub const NOT_A_CALL: &str = "the hook could not read the tool call, so it fails closed";
pub const NOT_READ: &str = "the guard could not read this call, so it fails closed";
pub const PUSH: &str = "a push does not leave this machine in a pod run, and a push named inside another command is refused too, \
     so reword a command that only names one, or give a commit its message in a file";
pub const PUSH_HOOK: &str = "a push does not leave this machine in a pod run, and here git itself refuses one";

pub fn of_a_program(program: &str) -> String {
    format!(
        "a call of `{program}` is let through only where it is a known read: \
         read a ticket or a pull request with `context-central fetch`, \
         and reword a command that only names the program"
    )
}

pub fn of_a_server_tool(tool: &str) -> String {
    format!(
        "a tool of a server is let through only where its name says that it reads, and that of `{tool}` does not: \
         read with another tool, or read a ticket or a pull request with `context-central fetch`"
    )
}

pub fn of_a_push_hook_not_put_back(problem: &dyn std::fmt::Display) -> String {
    format!("the push hook could not be put back ({problem}), so the guard fails closed")
}

pub fn words(marker: &str, why: &str) -> String {
    format!(
        "Refused by the bounds of this pod run ({marker}): {why}. \
         The owner's words: \"it strictly should not, include making any Jira comments or pushing the code. \
         It should only make the local commits\". \
         Commit locally, as the git identity the repository resolves, and stop there. \
         Where this was a write or a push, look for no other way to do it: tell the owner what was refused."
    )
}
