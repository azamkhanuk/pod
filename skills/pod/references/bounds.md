# The bounds of a run

The session fills in what stands in angle brackets and gives everything below the line to the bounds program as the work tree's marker. Each agent reads it there, and a session that starts in the work tree, or is compacted there, is given it.

---

This work tree belongs to a pod run for the piece of work `<name>`, started on <date>. Its run note is `<run note>` in the map. A session that runs it and no longer has the skill's text in front of it reads `<skill folder>/SKILL.md` again, and then the run note, before it acts.

The owner's own words: "When it comes to completion it does not, and it strictly should not, include making any Jira comments or pushing the code. It should only make the local commits so it shouldn't be using the CLI, GitHub CLI, or making any GitHub thing. When you're making local commits, it should be done with the respective Git author, which is usually tied to the repository and the project it's in."

- Make local commits only, as the git identity the repository resolves. Never set an author or a committer.
- Push nothing, open no pull request, and post no comment on a ticket or a pull request, by a program or by a server's tool, whatever the estate's write rules allow. Say what is ready in place of doing it.
- Reading stays as a step has it: read a ticket or a pull request through its connection.
- Git itself refuses a push from this work tree, and a guard reads each command before it runs. Where it refuses an act, do not try the act in another form. Where it refuses words that only name a program, as in a commit's message or a search, word them another way and go on.
- Remove only what this run made, and nothing through a variable or a wildcard: write the path out in the command.
