use pod_bounds::judge::refusal_of_text;
use pod_bounds::reader::{Opening, TooDeep};
use pod_bounds::rules::{Refusal, of_tool};
use serde_json::Value;

fn outcome(read_as: &str, text: &str) -> &'static str {
    let refused = match read_as {
        "tool" => Ok(of_tool(text)),
        "command" => refusal_of_text(text, Opening::Command),
        "code" => refusal_of_text(text, Opening::Code),
        other => panic!("a row is read as {other}"),
    };
    match refused {
        Ok(None) => "pass",
        Ok(Some(Refusal::Push)) => "push",
        Ok(Some(Refusal::Program(name))) => name,
        Ok(Some(Refusal::ServerTool(_))) => "tool",
        Err(TooDeep) => "unread",
    }
}

#[test]
fn each_example_comes_to_what_its_row_says() {
    let rows: Vec<Value> = include_str!("examples.jsonl")
        .lines()
        .map(|line| serde_json::from_str(line).unwrap())
        .collect();
    assert!(rows.len() > 400);
    let field = |row: &Value, name: &str| row[name].as_str().unwrap().to_string();
    let wrong: Vec<String> = rows
        .iter()
        .map(|row| (row, outcome(&field(row, "as"), &field(row, "text"))))
        .filter(|(row, came_to)| field(row, "comes_to") != *came_to)
        .map(|(row, came_to)| format!("{row} came to {came_to}"))
        .collect();
    assert!(wrong.is_empty(), "{}", wrong.join("\n"));
}

#[test]
fn substitutions_nested_in_quotes_are_read_to_400_and_no_deeper() {
    let nested = |levels| format!("echo {}{}", "\"$(a ".repeat(levels), ")\"".repeat(levels));
    assert_eq!(outcome("command", &nested(400)), "pass");
    assert_eq!(outcome("command", &nested(401)), "unread");
    assert_eq!(outcome("command", &format!("{} ; git push", nested(401))), "push");
}

#[test]
fn a_push_is_seen_where_a_letter_from_outside_ascii_touches_it() {
    for text in ["echo git push\u{e9}", "echo \u{e9}git push", "echo git push\u{4e2d}"] {
        assert_eq!(outcome("command", text), "push");
    }
}
