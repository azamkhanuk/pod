---
name: rollout
description: Pushes the branch of the pod run this session has finished, and opens its pull request. Only the person starts it, by typing /rollout after the run's last message. Never start it yourself.
disable-model-invocation: true
---

This is the owner's word for the branch of the pod run this session has finished and no other: for the one push, the pull request, and a push that mends a check this branch turned red.

Where this session has run no `/pod`, or its build has not closed, push nothing and open nothing. Say in one line which of the two it is, and that `/pod` with the piece of work starts a run or picks one up. Then stop.

1. Run `pod-bounds clear --worktree <path>`, for the run's work tree.
2. Push without force, with `<the last commit that goes>:refs/heads/<branch>` where a commit after it is held back.
3. Open the pull request with the text of the ready note, as the account the project's rules name. Wait for its checks.
4. Give the link, the state of the checks, the message for the reviewers ready to paste, and each picture to add.
5. Write what was pushed into the run note, and run `context-central take`.

Nothing is merged, and nothing is written to a ticket or a chat. The work tree stays for what the review asks, and each later push waits for the owner's word.
