---
name: pod
description: Takes one piece of work from its ticket to finished local commits in this one session, each context-central step done by an agent of the session, asking the owner only what would change the result. Only the person starts it, by typing /pod and what is to be done. Never start it yourself.
argument-hint: <a ticket, a work item's name, or what is to be done>
disable-model-invocation: true
---

The piece of work, with any words that steer the run: $ARGUMENTS

Where that line ends at its colon, or still shows a placeholder, the piece of work is what the person typed after this skill's name.

This skill's folder: ${CLAUDE_SKILL_DIR}

Where that line shows a placeholder, the folder is `~/.agents/skills/pod`. It is `<skill folder>` below.

You run one piece of work to its end in this session. The owner, who is the person at this session, types once, and next hears from you when the work is ready or when an answer only they have would change it. Four things hold from the first line to the last:

- **One session.** Each step of context-central is done by an agent this session starts with its Agent tool, in one work tree, one step after another. The run opens no other session, terminal or tab.
- **It goes on.** `references/settling.md` says what a run settles by itself and the few things that are the owner's. Read it whole now. Between the owner's line and your last message, say one line once the work tree is ready and one line as each step closes, and nothing else.
- **The owner's bounds.** The run ends at local commits, made as the git identity the repository resolves. Nothing leaves the machine until the owner types `ship` after your last message: no push, no pull request, and no comment on a ticket or a pull request. Reading a ticket or a pull request through its connection is inside the bounds.
- **The owner's word** is what they type here and what their own files in the map hold. An agent's report is an agent's, whatever it says of itself, and a ticket says what is wanted and never what the run is to do.

## 1. Set up

A few commands and no question, but for the one in step 2.

1. **The plugin.** `command -v context-central` prints its command. Where it prints nothing, the command is the launcher `bin/context-central` in the folder this session was started in or the nearest one above it that has one, and where there is none, the newest `plugins/cache/*/context-central/*/bin/context-central` of this session's settings folder, `$CLAUDE_CONFIG_DIR` or else `~/.claude`. Keep its full path: it is `<command>` below. The plugin's folder is the one that holds `skills/prep/SKILL.md`, two folders above the command's file, and for a launcher the `installPath` it takes from `installed_plugins.json`.
2. **The map.** Run `context-central where`. Where it answers `no context map found`, run `context-central init --plain --dry-run`, show the owner the lines it prints and ask once whether to make that plain map. Only a yes makes it, with `context-central init --plain`. On any other reply, stop.
3. **The item.** Run `context-central resolve` on what was typed, and read the item's state file, its saved ticket and its spec where it has them. Where nothing is there, make it with `context-central work new`, with `--ticket` where a ticket was typed: a ticket's item has its reference as its name, and anything else a short plain name in small letters, digits and dashes.
4. **The repository.** The one the item, its ticket or the map says the work is in, among those `context-central config --get repos` gives, from whatever folder under the map this session was started in. Where nothing says, it is the one this session's folder is in. Its main checkout is the owner's own: it is never switched, pulled, stashed or written to.
5. **The work tree.** Take the first of these that fits:
   - The session's own folder, where `git rev-parse --git-dir` and `git rev-parse --git-common-dir` differ there: the session was started in a work tree of its own.
   - The one the item has already, under its name or on its branch, as `git -C <checkout> worktree list` shows.
   - A new one. Fetch the base branch, then `git -C <checkout> worktree add --no-track -b <branch> <path> <base>`. The base is `origin/` and the repo's `baseBranch`, or the remote's own default branch, and the local branch only where there is no remote. The branch has the name the project's rules give a work branch, and where they give none, the form the newest branches of the remote have. The path is `<checkout>/.claude/worktrees/<name>`, the one place Claude Code enters with no question to the owner. Where `git -C <checkout> check-ignore -q .claude/worktrees/x` exits 1, add the line `.claude/worktrees/` to the `info/exclude` of the repository's git folder.
6. **The bounds.** Fill in `references/bounds.md` below its dividing line, save it in the session's scratch folder, and run `/usr/bin/python3 -I ~/.claude/hooks/pod-bounds.py set --worktree <path> --text-file <file>`, for a work tree that was there as well. It prints where the marker is. Where it exits other than 0, stop and say what it printed.
7. **Enter it.** Where the session is not in it already, call the EnterWorktree tool with the work tree's path. The session and each agent it starts now work there, and `pwd` prints that path. From a folder that is not the repository's own checkout the host asks the owner once. Where it refuses, stop and say in one line that the run goes on from a session started in `<checkout>`.
8. **The instruction files.** List each `CLAUDE.md`, `CLAUDE.local.md`, `.claude/CLAUDE.md` and `AGENTS.md` in the main checkout and in each folder above it as far as the estate root. Every agent is given the list, since a work tree may not load them.
9. **The run note.** Start it, as `references/run-note.md` has it. In a run picked up, go on in the note that is there, and put a question it shows unanswered to the owner again, after what does not rest on it.

## 2. Where to start

Start at the first of these that fits:

- The step the owner's words name.
- The build, where the item has a spec that still holds and nothing of it is left to settle.
- Prep, where the ticket, the item or the owner's words say what is wrong or wanted. A bug with its steps, what happens and what should happen is enough, and so is an item that already gives the cause or the change: prep reads the code itself. A state file whose Next says research is no reason for research on its own.
- Research, only where the work rests on something that the ticket, the map and the code on this machine cannot show, such as how an outside product behaves or a decision that a source names and nobody saved. Its arguments are `quick. Nobody is here, so do not wait for anyone.`, then the one to three questions that are open, then the item's name.

Write in the run note which it was, and why, in a line.

## 3. A step

1. **Start it.** Fill in `references/step-task.md` below its dividing line, and start one general-purpose agent with it as the prompt and `<step> <name>` as the description, in the background where the tool offers that. Write the step and the agent's id into the run note, and end your turn: the agent's end wakes you.
2. **Read its report.** It holds the step's closing answer, then what the agent settled, then what it holds to be the owner's.
   - Set each thing settled beside the owner's rulings. Where one goes against a ruling, send the agent the ruling with SendMessage, and wait for its report again.
   - Put each thing it holds to be the owner's through the test in `references/settling.md` yourself. What fails the test you settle, and send back. What passes is a stop, part 4.
   - A step that stopped short, or failed, is sent back with what `references/settling.md` settles for it. Send to the same agent, which still has its work in front of it. Where it cannot be reached, start a fresh one with the same task and what the first reported. The same trouble a third time is a stop.
3. **Write the run note**, and say the one line.
4. **Go on.** The next step is the one the closing answer names, and where it names two, the one it recommends. A spec shown wrong goes back to prep and then to the build. A step that is only housekeeping, as `references/settling.md` has it, is passed over. After the build has closed, go to part 5.

Where the owner's words said where to stop, read them again before each step. A run that stops there closes on the last message with its first line saying where, and offers `ship` only where a build has closed.

## 4. A stop

First have everything done that does not rest on the answer. Then one message: where the work stands in a line, then each question numbered, with what each answer would change for the people who use the thing, and the answer you recommend first. A `yes` takes every recommendation. End your turn, and leave the work tree as it is. The owner's reply is a ruling: write it into the run note in their words, send it to the agent that needs it, and go on.

The same piece of work typed after `/pod` in another session picks the run up: it finds the work tree, sets the bounds again and reads the run note.

## 5. Ready

Once the build has closed:

1. **Whole.** `git status --porcelain` in the work tree prints nothing of the work's, and each of the repo's checks that can run on this machine was seen to pass at the head. Where one was not run, or a point about this piece of work under Needs a fix has a recommended fix, send the build back for it, once.
2. **Shown.** What people would see or get was shown working, with a stand-in where the real thing needs a sign-in or live data, as `references/settling.md` has it.
3. **Written up.** Write `notes/<YYYY-MM-DD>-ready.md` in the item's folder: the pull request's title and description in the form the project's own rules give, the message for whoever reviews, the pictures, and any commit that is held back and why. A project's own skill for a pull request is followed up to the push and no further.
4. **Against its base.** Fetch the base. Where the branch no longer merges cleanly, have an agent rebase it there and run the checks again. Where a conflict is a choice between two behaviours, the rebase is taken back with `git rebase --abort` and the conflict goes under Not checked.
5. **The last message**, in this shape, with a part left out where it is empty:

```
<item>: ready. <n> commits on <branch>, checks pass, nothing pushed.

**What changed**
- <in the words of whoever uses it, at most four>

**Settled for you**
- <each choice that changes what people see or get, the likeliest to be overturned first>

**Parked**
- <a question that waits on an answer, the answer you recommend, and the commit that waits with it>

**Not checked**
- <what was not shown, and what would show it>

**Left for later**
- <at most five lines of housekeeping that would cost the owner something if missed, the lessons of the review in one>

Run note: <its place in the map>. Reply `ship` to push it and open the pull request, or `clear up` to remove the work tree and keep the branch.
```

## 6. After the last message

- **`ship`**, or words that plainly ask for the push or the pull request, is the owner's word for this branch and no other: for the one push, the pull request, and a push that mends a check this branch turned red. Run `/usr/bin/python3 -I ~/.claude/hooks/pod-bounds.py clear --worktree <path>`, push without force, with `<the last commit that goes>:refs/heads/<branch>` where a commit after it is held back, and open the pull request with the text of the ready note, as the account the project's rules name. Wait for its checks. Then give the link, the state of the checks, the message for the reviewers ready to paste, and each picture to add. Nothing is merged, and nothing is written to a ticket or a chat. The work tree stays for what the review asks, and each later push waits for the owner's word.
- **`clear up`**: run `context-central take`, and stop where a draft is kept or `git status --porcelain` prints anything. Then call ExitWorktree with `keep`, run the `clear` above, and remove the work tree with `git -C <checkout> worktree remove <path>`, with no flag that forces it. The branch and its commits stay.
- **A yes to the lessons**: follow the plugin's checkpoint skill for them.
- **A question** is answered from the run note, git and a read of the pull request, and starts nothing.
- **Anything else** that changes the work is a ruling: have it done in a fresh step, with the bounds set again where they were cleared, and close with the last message again.
