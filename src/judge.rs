use crate::reader::{self, Opening, TooDeep};
use crate::rules::{self, Refusal};

pub fn refusal_of_text(text: &str, opening: Opening) -> Result<Option<Refusal>, TooDeep> {
    if rules::spells_a_push(text) {
        return Ok(Some(Refusal::Push));
    }
    reader::first_refused(text, opening, rules::of_command)
}
