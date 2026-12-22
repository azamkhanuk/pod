use std::io::ErrorKind;

use serde_json::{Map, Value, json};

use crate::disk::read_text;
use crate::refusal;
use crate::session::bounds_in_force;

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
    let Some(call) = call else {
        return denied(&run.marker(), refusal::NOT_A_CALL);
    };
    match call.get("hook_event_name").and_then(Value::as_str) {
        Some("SessionStart") => bounds_given(&run.marker()),
        _ => Answer::default(),
    }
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
