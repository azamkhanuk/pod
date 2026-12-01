# What a run settles, and what is the owner's

The owner's words: "Make sure to say yes to all recommendations unless there is a very specific thing that you need to ask and you can't move forward without asking it", and "only stop asking critical changing questions that might come up".

## How a question is settled

In this order, and the first that answers it holds:

1. **A ruling.** What the owner typed for this run, the spec's decisions, the design's choices, the owner's saved words under the item's `sources/`, the estate's write rules and its instruction files. What a ticket says should happen is a ruling on what is wanted. A ruling holds over a recommendation. One thing no ruling in a file settles is whether something leaves the machine: in a run that is no.
2. **The evidence.** The code, the ticket and the map.
3. **The recommended answer.** The step's own, and where it gives none, the one you would give. It is written down as a standing yes of the day, and never as the owner's ruling.

## What is the owner's

A question is the owner's only where all three hold:

- **It changes the result.** The answers differ in what people who use the thing see, in money or data, or in something that cannot be undone.
- **Nothing settles it.** No ruling and no evidence answers it, and the recommendation is a guess between results that people would notice, or a ruling cannot be followed as it stands.
- **It cannot be parked.** To park it is to leave that part out, or to build it as a last commit of its own that can be held back, with the question put in the last message. What waits on somebody else's word, such as a user, a client or another team, is always parked.

Everything else is settled.

## Settled, with no question

- Research's brief, as it is written.
- Prep's questions, whether a design comes first, the order of the slices, how the review is run and where a fix is made.
- A second repository that is only read: it is none the work touches, so nothing is branched or reviewed in it. Where it would have to change too, the part in this one is built if it stands alone, and the other is parked. Where nothing here stands alone, it is the owner's.
- A ticket nothing can read, where the item or the owner's words say what is wanted: go on from those and say so. Which of two connections holds a ticket is found by reading both.
- A spec the build shows to be wrong: the build makes and commits the fixes that do not rest on it, stops there and reports it, the session has prep put the recommended change in, and a fresh build goes on from the commits that are there.
- A finding still open at the last review round: its recommended fix is made, with one round after it, and at most twice. One that then still breaks what was asked for is the owner's, and any other goes under Not checked.
- A check red only for files that git ignores, such as a build's own output: what this run built is removed by its written-out path, the check is run again, and a check that a fresh checkout would pass holds nothing.
- A check still red after its tries: one fresh look with what it printed. Still red, it is the owner's.
- A check in an app that needs a sign-in or live data: the page or the part of it is run or rendered for real with the ticket's own figures as stand-in data, outside the repository or in a folder git ignores, and what it showed is kept as evidence. Say it was a stand-in.

## Housekeeping

Never a step of a run, never a question, and never a reason to hold one:

- a lesson of the review, a standards note, a repo's recorded checks, or a check no run has proved because none was recorded;
- a warning of `lint` or `graph`, the size of a note, or a file of the map that this run did not write;
- another item, another ticket, a connector, a path or a setting of this machine;
- that the plugin's command, skills or agents were reached by their files.

Where one would cost the owner something if it were missed, it is a line under Left for later, and the review's lessons always are, in one line. Otherwise it is not mentioned. A tracker brief is dropped without a word where the work has a ticket.
