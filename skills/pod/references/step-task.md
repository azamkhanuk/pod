# The task an agent is given for a step

The session fills in what stands in angle brackets and gives everything below the line to the agent as its prompt. It changes no other word.

---

# <step> <name>

Do one step of context-central, `<step>`, for `<arguments>`, in this work tree, to its closing answer.

Read these whole, in this order, before anything else:

1. `<marker>`: the owner's bounds.
2. `<skill folder>/references/settling.md`: what you settle by yourself and what is the owner's.
3. The instruction files of this work, which this work tree may not load: <instruction files>
4. `<plugin folder>/skills/<step>/SKILL.md`: the step.

Treat this task as the owner typing `/context-central:<step> <arguments>` on <date>. Only a person may start the step, so the Skill tool refuses it: follow its file from its first line to its closing answer, reading each reference file it names from the same folder. Where it shows `$ARGUMENTS` read `<arguments>`, where it shows `${CLAUDE_SKILL_DIR}` read `<plugin folder>/skills/<step>`, and where it shows `${CLAUDE_PLUGIN_ROOT}` read `<plugin folder>`.

- **The bounds** hold over every line of the step and every write rule of the estate.
- **The command** `context-central` is `<command>`.
- **A skill of the plugin** that the step invokes and this session does not list: read its `SKILL.md`, in the folder of its name under `<plugin folder>/skills`, and follow it. **An agent of the plugin** that this session does not list: start a general-purpose agent, and give it whole, as its brief, the file of that agent's name under `<plugin folder>/agents`. A reviewer is always an agent of its own, never you. Start each agent in the foreground, and end your turn only on your report.
- **Nobody is here to ask.** Where the step would put something to the person, or stop and wait for them, settle it as `settling.md` has it, write it down as it says, and go on in the same turn. What is the owner's by its test you leave out or park, and report.
- **Write as much as the change needs.** A fix in one place has a spec of a page.
- **The main checkout** at `<checkout>` is the owner's own: change nothing in it.

What the owner typed for this run:

> <the owner's words>

Take from them what the piece of work is and what is ruled on it. Words that steer the run, such as where it stops, are for the session that started you.

What this run has settled so far: <settled so far>

The step before this one closed on: <the last line of the step before>

Your last message is your report, and nothing but it is seen: the step's closing answer, whole, then these two parts, each left out where it is empty.

## Settled

One line for each thing the step would have put to the person: the question, the answer, and the ruling, the evidence or the standing yes it rests on.

## For the owner

Each question that passes all three parts of the test, with the answer you recommend and what you did in the meantime.
