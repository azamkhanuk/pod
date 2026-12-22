use std::io::ErrorKind;
use std::panic::{UnwindSafe, catch_unwind};

use serde_json::{Map, Value, json};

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
    let call = serde_json::from_str::<Map<String, Value>>(&String::from_utf8_lossy(raw)).ok();
    let named = call.as_ref().and_then(|call| call.get("cwd")?.as_str());
    let folders: Vec<String> = [project, started_in, named.map(str::to_string)]
        .into_iter()
        .flatten()
        .collect();
    let Some(run) = bounds_in_force(&folders) else {
        return Answer::default();
    };
    let hook_put_back = put_back(&run);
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
