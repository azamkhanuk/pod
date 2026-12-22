import json
import sys
from pathlib import Path

PROGRAM = Path(__file__).resolve().parent.parent / "hooks" / "pod-bounds.py"
source = PROGRAM.read_text(encoding="utf-8").rstrip()[: -len("sys.exit(main())")]
bounds = {"__name__": "pod_bounds", "__file__": str(PROGRAM)}
exec(compile(source, str(PROGRAM), "exec"), bounds)


def outcome(read_as, text):
    if read_as == "tool":
        return "tool" if bounds["tool_writes"](text) else "pass"
    try:
        why = bounds["refusal_of_text"](text, read_as == "command")
    except RecursionError:
        return "unread"
    if why is None:
        return "pass"
    return "push" if why == bounds["PUSH_REFUSED"] else why.split("`")[1]


with open(sys.argv[1], encoding="utf-8") as rows:
    for row in map(json.loads, rows):
        print(outcome(row["as"], row["text"]))
