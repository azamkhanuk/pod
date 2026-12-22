pub const NOT_A_CALL: &str = "the hook could not read the tool call, so it fails closed";

pub fn words(marker: &str, why: &str) -> String {
    format!(
        "Refused by the bounds of this pod run ({marker}): {why}. \
         The owner's words: \"it strictly should not, include making any Jira comments or pushing the code. \
         It should only make the local commits\". \
         Commit locally, as the git identity the repository resolves, and stop there. \
         Where this was a write or a push, look for no other way to do it: tell the owner what was refused."
    )
}
