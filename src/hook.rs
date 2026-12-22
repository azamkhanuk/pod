use std::io::ErrorKind;
use std::panic::{UnwindSafe, catch_unwind};

use serde_json::{Deserializer, Map, Value, json};

use crate::disk::read_text;
use crate::judge::refusal_of_text;
use crate::reader::{Opening, TooDeep};
use crate::refusal;
use crate::rules::{self, Refusal};
use crate::session::{bounds_in_force, put_back};

#[derive(Debug, Default, PartialEq)]
pub struct Answer {
    pub printed: Option<String>,
    pub problem: Option<String>,
}

pub fn answer(raw: &[u8], project: Option<String>, started_in: Option<String>) -> Answer {
    let raw = String::from_utf8_lossy(raw);
    let call = serde_json::from_str::<Map<String, Value>>(&raw).ok();
    let named = match &call {
        Some(call) => call
            .get("cwd")
            .and_then(Value::as_str)
            .map(str::to_string)
            .into_iter()
            .collect(),
        None => folders_named_in(&raw),
    };
    let folders: Vec<String> = [project, started_in].into_iter().flatten().chain(named).collect();
    let Some(run) = bounds_in_force(&folders) else {
        return Answer::default();
    };
    let hook_put_back = put_back(&run, || ());
    let Some(call) = call else {
        return denied(&run.marker(), refusal::NOT_A_CALL);
    };
    match call.get("hook_event_name").and_then(Value::as_str) {
        Some("SessionStart") => bounds_given(&run.marker()),
        Some("PreToolUse") => {
            let why = match hook_put_back {
                Ok(()) => why_refused(move || refusal_of_call(&call)),
                Err(problem) => Some(refusal::of_a_push_hook_not_put_back(&problem)),
            };
            why.map_or_else(Answer::default, |why| denied(&run.marker(), &why))
        }
        _ => Answer::default(),
    }
}

fn folders_named_in(input_that_is_no_call: &str) -> Vec<String> {
    input_that_is_no_call
        .split("\"cwd\"")
        .skip(1)
        .filter_map(|after| after.trim_start().strip_prefix(':'))
        .filter_map(|value| Deserializer::from_str(value).into_iter().next()?.ok())
        .collect()
}

#[derive(Debug, PartialEq)]
struct NotRead;

impl From<TooDeep> for NotRead {
    fn from(_: TooDeep) -> NotRead {
        NotRead
    }
}

fn why_refused(judge: impl FnOnce() -> Result<Option<Refusal>, NotRead> + UnwindSafe) -> Option<String> {
    match catch_unwind(judge) {
        Ok(Ok(refused)) => refused.map(|refusal| match refusal {
            Refusal::Push => refusal::PUSH.to_string(),
            Refusal::Program(name) => refusal::of_a_program(name),
            Refusal::ServerTool(tool) => refusal::of_a_server_tool(&tool),
        }),
        Ok(Err(NotRead)) | Err(_) => Some(refusal::NOT_READ.to_string()),
    }
}

fn refusal_of_call(call: &Map<String, Value>) -> Result<Option<Refusal>, NotRead> {
    let tool = match call.get("tool_name") {
        None | Some(Value::Null) => "",
        Some(name) => name.as_str().ok_or(NotRead)?,
    };
    if tool.starts_with("mcp__") {
        return Ok(rules::of_tool(tool));
    }
    let input = call.get("tool_input").and_then(Value::as_object).ok_or(NotRead)?;
    for (field, opening) in [("command", Opening::Command), ("code", Opening::Code)] {
        if let Some(text) = input.get(field) {
            let refused = refusal_of_text(text.as_str().ok_or(NotRead)?, opening)?;
            if refused.is_some() {
                return Ok(refused);
            }
        }
    }
    Ok(None)
}

fn denied(marker: &str, why: &str) -> Answer {
    printed(json!({
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": refusal::words(marker, why),
    }))
}

fn bounds_given(marker: &str) -> Answer {
    match read_text(marker) {
        Ok(text) => printed(json!({"hookEventName": "SessionStart", "additionalContext": text})),
        Err(problem) if problem.kind() == ErrorKind::InvalidData => Answer {
            printed: None,
            problem: Some(format!("the bounds in {marker} could not be read: {problem}")),
        },
        Err(_) => Answer::default(),
    }
}

fn printed(output: Value) -> Answer {
    Answer {
        printed: Some(json!({"hookSpecificOutput": output}).to_string()),
        problem: None,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_fault_while_a_call_is_judged_is_a_refusal() {
        assert_eq!(why_refused(|| panic!("on purpose")).as_deref(), Some(refusal::NOT_READ));
        assert_eq!(why_refused(|| Err(NotRead)).as_deref(), Some(refusal::NOT_READ));
        assert_eq!(why_refused(|| Ok(None)), None);
    }
}
