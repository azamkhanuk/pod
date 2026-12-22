use crate::disk::join;

pub struct RunFolder {
    git_folder: String,
}

impl RunFolder {
    pub fn new(git_folder: String) -> RunFolder {
        RunFolder { git_folder }
    }

    pub fn marker(&self) -> String {
        join(&self.git_folder, "pod-bounds.md")
    }
}
