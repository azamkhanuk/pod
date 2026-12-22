---
name: tidy
description: Removes the work tree of the pod run this session has finished, and keeps its branch and commits. Only the person starts it, by typing /tidy after the run's last message. Never start it yourself.
disable-model-invocation: true
---

This is the owner's word to remove the work tree of the pod run this session has finished and no other. The branch and its commits stay.

Where this session has run no `/pod`, or its run has not come to its last message, remove nothing. Say in one line which of the two it is, and stop.

1. Run `context-central take`. Stop where a draft is kept or `git status --porcelain` prints anything, and say what it was.
2. Call ExitWorktree with `keep`.
3. Run `pod-bounds clear --worktree <path>`, for the run's work tree.
4. Remove it with `git -C <checkout> worktree remove <path>`, with no flag that forces it.
5. Write into the run note that the work tree is removed.
