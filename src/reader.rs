const LEVELS_OF_QUOTES_READ: usize = 4;
const OPEN_SUBSTITUTIONS_FOLLOWED: usize = 4;
const SUBSTITUTIONS_NESTED_IN_QUOTES: usize = 400;
const LOCATORS: [&[&str]; 4] = [&["command", "-v"], &["which"], &["type", "-P"], &["type", "-p"]];

#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Opening {
    Command,
    Code,
}

#[derive(Debug, PartialEq)]
pub struct SimpleCommand {
    pub words: Vec<String>,
    pub has_a_head: bool,
}

#[derive(Debug, PartialEq)]
pub struct TooDeep;

pub fn first_refused<R>(
    text: &str,
    opening: Opening,
    judge: impl Fn(&SimpleCommand) -> Option<R>,
) -> Result<Option<R>, TooDeep> {
    first_refused_at(0, text, opening, &judge)
}

fn first_refused_at<R>(
    level: usize,
    text: &str,
    opening: Opening,
    judge: &impl Fn(&SimpleCommand) -> Option<R>,
) -> Result<Option<R>, TooDeep> {
    let text = text.replace(['[', ']', ','], " ");
    let has_a_head = opening == Opening::Command;
    let (mut commands, quoted) = Reader::new(&text, has_a_head).read()?;
    if holds_a_long_sign(&text) {
        commands.extend(Reader::new(&text, has_a_head).with_long_signs(true).read()?.0);
    }
    if let Some(refused) = commands.iter().find_map(judge) {
        return Ok(Some(refused));
    }
    if level == LEVELS_OF_QUOTES_READ {
        return Ok(None);
    }
    for body in &quoted {
        let read_again = body
            .contains([' ', '\t', '\n', ';', '&', '|'])
            .then_some((body.as_str(), Opening::Code));
        let substituted = substitutions_in(body)
            .into_iter()
            .map(|inside| (inside, Opening::Command));
        for (inner, opening) in read_again.into_iter().chain(substituted) {
            if let Some(refused) = first_refused_at(level + 1, inner, opening, judge)? {
                return Ok(Some(refused));
            }
        }
    }
    Ok(None)
}

fn holds_a_long_sign(text: &str) -> bool {
    ["&>", ">!", ">&!", ">&|"].iter().any(|sign| text.contains(sign))
}

fn substitutions_in(text: &str) -> Vec<&str> {
    let mut found = Vec::new();
    let mut rest = text;
    while let Some(start) = rest.find("$(") {
        rest = &rest[start + 2..];
        let mut depth = 1;
        let close = rest.bytes().position(|letter| {
            match letter {
                b'(' => depth += 1,
                b')' => depth -= 1,
                _ => {}
            }
            depth == 0
        });
        found.push(&rest[..close.unwrap_or(rest.len())]);
        rest = &rest[close.map_or(rest.len(), |close| close + 1)..];
    }
    found.extend(text.split('`').skip(1).step_by(2));
    found
}

fn end_of_quotes(text: &str, mut at: usize, nested: usize) -> Result<Option<usize>, TooDeep> {
    let letters = text.as_bytes();
    while at < letters.len() {
        match letters[at] {
            b'"' => return Ok(Some(at + 1)),
            b'\\' => at += 2,
            _ if opens_a_substitution(text, at) => match end_of_substitution(text, at, nested)? {
                Some(end) => at = end,
                None => return Ok(None),
            },
            _ => at += 1,
        }
    }
    Ok(None)
}

fn opens_a_substitution(text: &str, at: usize) -> bool {
    let rest = &text.as_bytes()[at..];
    rest.starts_with(b"`") || rest.starts_with(b"$(")
}

fn end_of_substitution(text: &str, start: usize, nested: usize) -> Result<Option<usize>, TooDeep> {
    if nested == SUBSTITUTIONS_NESTED_IN_QUOTES {
        return Err(TooDeep);
    }
    let letters = text.as_bytes();
    if letters[start] == b'`' {
        return Ok(end_of_backticks(letters, start + 1));
    }
    let (mut at, mut depth) = (start + 2, 1);
    while at < letters.len() {
        match letters[at] {
            b'\\' => at += 2,
            b'\'' => match letters[at + 1..].iter().position(|letter| *letter == b'\'') {
                Some(length) => at += length + 2,
                None => return Ok(None),
            },
            b'"' => match end_of_quotes(text, at + 1, nested + 1)? {
                Some(end) => at = end,
                None => return Ok(None),
            },
            letter => {
                at += 1;
                match letter {
                    b'(' => depth += 1,
                    b')' if depth == 1 => return Ok(Some(at)),
                    b')' => depth -= 1,
                    _ => {}
                }
            }
        }
    }
    Ok(None)
}

fn end_of_backticks(letters: &[u8], mut at: usize) -> Option<usize> {
    while at < letters.len() {
        match letters[at] {
            b'`' => return Some(at + 1),
            b'\\' => at += 2,
            _ => at += 1,
        }
    }
    None
}

fn located_program(command: &SimpleCommand) -> Option<&str> {
    let (program, locator) = command.words.split_last()?;
    (LOCATORS.contains(&&*locator.iter().map(String::as_str).collect::<Vec<_>>()) && !program.is_empty())
        .then_some(program)
}

#[derive(Default)]
struct Word {
    text: String,
    last_piece: usize,
}

impl Word {
    fn add(&mut self, piece: &str) {
        self.last_piece = self.text.len();
        self.text.push_str(piece);
    }

    fn ends_in_a_sign(&self) -> bool {
        &self.text[self.last_piece..] == "$"
    }

    fn replace_last_piece(&mut self, piece: &str) {
        self.text.truncate(self.last_piece);
        self.text.push_str(piece);
    }

    fn is_a_number(&self) -> bool {
        !self.text.is_empty() && self.text.bytes().all(|letter| letter.is_ascii_digit())
    }
}

struct Place {
    command: SimpleCommand,
    holds_a_word: bool,
    word: Option<Word>,
    target_due: bool,
}

impl Place {
    fn new(has_a_head: bool) -> Place {
        Place {
            command: SimpleCommand {
                words: Vec::new(),
                has_a_head,
            },
            holds_a_word: false,
            word: None,
            target_due: false,
        }
    }

    fn add(&mut self, piece: &str) {
        self.word.get_or_insert_default().add(piece);
    }

    fn close_word(&mut self) {
        if let Some(word) = self.word.take() {
            self.holds_a_word = true;
            if !std::mem::take(&mut self.target_due) {
                self.command.words.push(word.text);
            }
        }
    }

    fn redirect(&mut self) {
        if self.word.as_ref().is_some_and(Word::is_a_number) {
            self.target_due = true;
        }
        self.close_word();
        self.target_due = true;
    }
}

struct Outer {
    place: Place,
    closed_by: char,
    found_before: usize,
}

struct Reader<'a> {
    text: &'a str,
    at: usize,
    long_signs: bool,
    follows_locators_in_quotes: bool,
    here: Place,
    outer: Vec<Outer>,
    left_open: usize,
    found: Vec<SimpleCommand>,
    quoted: Vec<String>,
}

impl<'a> Reader<'a> {
    fn new(text: &'a str, has_a_head: bool) -> Reader<'a> {
        Reader {
            text,
            at: 0,
            long_signs: false,
            follows_locators_in_quotes: true,
            here: Place::new(has_a_head),
            outer: Vec::new(),
            left_open: 0,
            found: Vec::new(),
            quoted: Vec::new(),
        }
    }

    fn with_long_signs(mut self, long_signs: bool) -> Reader<'a> {
        self.long_signs = long_signs;
        self
    }

    fn read(mut self) -> Result<(Vec<SimpleCommand>, Vec<String>), TooDeep> {
        while let Some(letter) = self.letter_at(self.at) {
            let start = self.at;
            self.at += letter.len_utf8();
            let next = self.letter_at(self.at);
            match letter {
                '\\' => self.read_escaped(next),
                '\'' => self.read_single_quotes(),
                '"' => self.read_double_quotes()?,
                '$' if next == Some('(') => {
                    self.here.add("$");
                    self.at += 1;
                    let target_due = self.here.target_due;
                    self.enter(')', true, target_due);
                }
                '(' => {
                    let has_a_head = self.here.command.has_a_head && self.here.word.is_none();
                    self.enter(')', has_a_head, false);
                }
                ')' | '`' if self.outer.last().is_some_and(|outer| outer.closed_by == letter) => self.leave(),
                ')' => self.close_command(),
                '`' => {
                    let target_due = self.here.target_due;
                    if target_due && self.here.word.is_none() {
                        self.here.add("");
                    }
                    self.enter('`', true, target_due);
                }
                '<' => {
                    self.here.redirect();
                    self.pass_over(['&', '|']);
                }
                '>' => self.redirect_out(),
                '&' if self.long_signs && next == Some('>') => {
                    self.at += 1;
                    self.redirect_out();
                }
                ' ' | '\t' => self.here.close_word(),
                '\n' if !self.outer.is_empty() => self.here.close_word(),
                ';' | '&' | '|' | '\n' => self.close_command(),
                _ => self.here.add(&self.text[start..self.at]),
            }
        }
        self.close_command();
        while let Some(outer) = self.outer.pop() {
            self.here = outer.place;
            self.here.target_due = false;
            self.close_command();
        }
        Ok((self.found, self.quoted))
    }

    fn letter_at(&self, at: usize) -> Option<char> {
        self.text[at..].chars().next()
    }

    fn pass_over<const N: usize>(&mut self, letters: [char; N]) {
        if self.text[self.at..].starts_with(letters) {
            self.at += 1;
        }
    }

    fn redirect_out(&mut self) {
        self.here.redirect();
        if self.long_signs {
            self.pass_over(['&']);
            self.pass_over(['|', '!']);
        } else {
            self.pass_over(['&', '|']);
        }
    }

    fn read_escaped(&mut self, escaped: Option<char>) {
        let start = self.at;
        self.at += escaped.map_or(0, char::len_utf8);
        if escaped != Some('\n') {
            self.here.add(&self.text[start..self.at]);
        }
    }

    fn read_single_quotes(&mut self) {
        let rest = &self.text[self.at..];
        let body = &rest[..rest.find('\'').unwrap_or(rest.len())];
        self.here.add(body);
        self.quoted.push(body.to_string());
        self.at += body.len();
        self.pass_over(['\'']);
    }

    fn read_double_quotes(&mut self) -> Result<(), TooDeep> {
        let mut body = String::new();
        while let Some(letter) = self.letter_at(self.at).filter(|letter| *letter != '"') {
            let start = self.at;
            self.at += letter.len_utf8();
            if letter == '\\'
                && let Some(escaped) = self.letter_at(self.at)
            {
                self.at += escaped.len_utf8();
                body.push(escaped);
                continue;
            }
            if self.left_open < OPEN_SUBSTITUTIONS_FOLLOWED && opens_a_substitution(self.text, start) {
                match end_of_substitution(self.text, start, 0)? {
                    Some(end) => self.at = end,
                    None => self.left_open += 1,
                }
            }
            body.push_str(&self.text[start..self.at]);
        }
        self.pass_over(['"']);
        match self.program_located_in(&body)? {
            Some(program) => self.here.add(&program),
            None => self.here.add(&body),
        }
        self.quoted.push(body);
        Ok(())
    }

    fn program_located_in(&self, body: &str) -> Result<Option<String>, TooDeep> {
        let inside = body.strip_prefix("$(").and_then(|rest| rest.strip_suffix(')'));
        let inside = inside.or_else(|| body.strip_prefix('`').and_then(|rest| rest.strip_suffix('`')));
        let Some(inside) = inside.filter(|_| self.follows_locators_in_quotes) else {
            return Ok(None);
        };
        let mut reader = Reader::new(inside, true).with_long_signs(self.long_signs);
        reader.follows_locators_in_quotes = false;
        Ok(match reader.read()?.0.as_slice() {
            [only] => located_program(only).map(str::to_string),
            _ => None,
        })
    }

    fn enter(&mut self, closed_by: char, has_a_head: bool, target_due: bool) {
        let mut place = std::mem::replace(&mut self.here, Place::new(has_a_head));
        place.target_due = target_due;
        self.outer.push(Outer {
            place,
            closed_by,
            found_before: self.found.len(),
        });
    }

    fn leave(&mut self) {
        self.close_command();
        let Some(outer) = self.outer.pop() else { return };
        self.here = outer.place;
        let [only] = &self.found[outer.found_before..] else {
            return;
        };
        let Some(program) = located_program(only) else { return };
        if outer.closed_by == '`' {
            self.here.add(program);
        } else if let Some(word) = self.here.word.as_mut().filter(|word| word.ends_in_a_sign()) {
            word.replace_last_piece(program);
        }
    }

    fn close_command(&mut self) {
        self.here.close_word();
        let next = Place::new(self.here.command.has_a_head);
        let done = std::mem::replace(&mut self.here, next);
        if done.holds_a_word {
            self.found.push(done.command);
        }
    }
}
