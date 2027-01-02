//! The readings of a Japanese text's kanji (C88). The dictionary, MeCab's IPADIC in vibrato's form, is a file of its
//! own that is downloaded with the Japanese model. What it reads wrong in everyday words is put right here.

use std::io::Read;
use std::path::Path;

use vibrato::{Dictionary, Tokenizer};

/// A piece of the text; `reading` in hiragana, if it is kanji that the dictionary knows.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Part {
    pub text: String,
    pub reading: Option<String>,
}

pub struct Japanese(Tokenizer);

struct Word {
    text: String,
    reading: Option<String>,
}

/// The column of IPADIC's features with the reading, in katakana.
const READING: usize = 7;
const NUMERALS: &str = "〇一二三四五六七八九十百千万";
/// The days of a month that are not read as their number and にち.
const DAYS: [(&str, &str); 12] = [
    ("二", "ふつか"),
    ("三", "みっか"),
    ("四", "よっか"),
    ("五", "いつか"),
    ("六", "むいか"),
    ("七", "なのか"),
    ("八", "ようか"),
    ("九", "ここのか"),
    ("十", "とおか"),
    ("十四", "じゅうよっか"),
    ("二十", "はつか"),
    ("二十四", "にじゅうよっか"),
];

impl Japanese {
    /// `file`: vibrato's dictionary, packed with Zstandard.
    pub fn load(file: &Path) -> Result<Self, String> {
        let packed = std::fs::File::open(file).map_err(|error| error.to_string())?;
        let mut stream = ruzstd::decoding::StreamingDecoder::new(packed).map_err(|error| error.to_string())?;
        let mut plain = Vec::new();
        stream.read_to_end(&mut plain).map_err(|error| error.to_string())?;
        let dictionary = Dictionary::read(&plain[..]).map_err(|error| error.to_string())?;
        Ok(Self(Tokenizer::new(dictionary)))
    }

    /// The text in pieces; put together, they are the text again.
    pub fn read(&self, text: &str) -> Vec<Part> {
        let mut worker = self.0.new_worker();
        let mut parts: Vec<Part> = Vec::new();
        for line in text.split_inclusive('\n') {
            worker.reset_sentence(line);
            worker.tokenize();
            let words = worker
                .token_iter()
                .map(|token| Word {
                    text: token.surface().to_owned(),
                    reading: token.feature().split(',').nth(READING).map(hiragana),
                })
                .collect();
            for part in put_right(words).iter().flat_map(furigana) {
                match parts.last_mut() {
                    Some(last) if last.reading.is_none() && part.reading.is_none() => last.text += &part.text,
                    _ => parts.push(part),
                }
            }
        }
        parts
    }
}

fn is_kanji(c: char) -> bool {
    matches!(c, '々' | '〆' | 'ヶ' | '\u{3400}'..='\u{4dbf}' | '\u{4e00}'..='\u{9fff}' | '\u{f900}'..='\u{faff}')
}

fn hiragana(text: &str) -> String {
    let small = |c| match c {
        'ァ'..='ヶ' => char::from_u32(c as u32 - 96).unwrap_or(c),
        _ => c,
    };
    text.chars().map(small).collect()
}

fn is_number(word: &Word) -> bool {
    !word.text.is_empty() && word.text.chars().all(|c| NUMERALS.contains(c))
}

/// What IPADIC reads in another way than people do.
fn put_right(words: Vec<Word>) -> Vec<Word> {
    let mut right: Vec<Word> = Vec::with_capacity(words.len());
    let mut words = words.into_iter().peekable();
    while let Some(mut word) = words.next() {
        let before = right.last().map_or("", |word| &word.text);
        let after = words.peek().map_or("", |word| &word.text);
        if is_number(&word) {
            let mut number = word.text.clone();
            let mut reading = word.reading.clone().unwrap_or_default();
            let mut digits = vec![word];
            while let Some(next) = words.next_if(is_number) {
                number += &next.text;
                reading += next.reading.as_deref().unwrap_or_default();
                digits.push(next);
            }
            let whole = match words.peek().map(|word| &*word.text) {
                Some("人") if number == "一" => Some("ひとり"),
                Some("人") if number == "二" => Some("ふたり"),
                Some("日") => DAYS.iter().find(|(day, _)| *day == number).map(|(_, reading)| *reading),
                _ => None,
            };
            if let (Some(whole), Some(counted)) = (whole, words.next_if(|_| whole.is_some())) {
                right.push(Word {
                    text: number + &counted.text,
                    reading: Some(whole.to_owned()),
                });
            } else {
                right.append(&mut digits);
            }
            continue;
        }
        let reading = word.reading.as_deref().unwrap_or_default();
        let other = match (&*word.text, reading) {
            ("行っ", "おこなっ") if before != "を" => Some("いっ".to_owned()),
            ("後", _) if matches!(before, "その" | "この") => Some("ご".to_owned()),
            ("後", "のち") if matches!(after, "" | "で" | "、" | "。" | "\n") => Some("あと".to_owned()),
            (text, _) if text.starts_with("日本") => {
                reading.strip_prefix("にっぽん").map(|rest| format!("にほん{rest}"))
            }
            _ => None,
        };
        if other.is_some() {
            word.reading = other;
        }
        right.push(word);
    }
    right
}

/// The word in pieces: the kana in it stand for themselves, and only its kanji get the rest of the reading.
fn furigana(word: &Word) -> Vec<Part> {
    let plain = |text: &str| Part {
        text: text.to_owned(),
        reading: None,
    };
    let Some(reading) = word.reading.as_deref().filter(|_| word.text.chars().any(is_kanji)) else {
        return vec![plain(&word.text)];
    };
    let mut runs: Vec<(bool, String)> = Vec::new();
    for c in word.text.chars() {
        match runs.last_mut() {
            Some((kanji, run)) if *kanji == is_kanji(c) => run.push(c),
            _ => runs.push((is_kanji(c), c.to_string())),
        }
    }
    match divide(&runs, reading) {
        Some(readings) => runs
            .iter()
            .zip(readings)
            .map(|((kanji, text), reading)| Part {
                text: text.clone(),
                reading: kanji.then(|| reading.to_owned()),
            })
            .collect(),
        None if runs.len() == 1 => vec![plain(&word.text)],
        None => vec![Part {
            text: word.text.clone(),
            reading: Some(reading.to_owned()),
        }],
    }
}

/// The part of `reading` for each run: kana are their own, kanji have at least one sound for each two of them.
fn divide<'a>(runs: &[(bool, String)], reading: &'a str) -> Option<Vec<&'a str>> {
    let Some(((kanji, run), rest)) = runs.split_first() else {
        return reading.is_empty().then(Vec::new);
    };
    if !kanji {
        let own = hiragana(run);
        let after = reading.strip_prefix(&*own)?;
        let mut found = vec![&reading[..own.len()]];
        found.extend(divide(rest, after)?);
        return Some(found);
    }
    let least = run.chars().count().div_ceil(2);
    let ends = reading.char_indices().map(|(at, c)| at + c.len_utf8()).skip(least - 1);
    for end in ends {
        if let Some(others) = divide(rest, &reading[end..]) {
            let mut found = vec![&reading[..end]];
            found.extend(others);
            return Some(found);
        }
    }
    None
}

#[cfg(test)]
mod tests {
    use super::*;

    fn word(text: &str, reading: &str) -> Word {
        Word {
            text: text.to_owned(),
            reading: (!reading.is_empty()).then(|| reading.to_owned()),
        }
    }

    fn shown(parts: &[Part]) -> String {
        let one = |part: &Part| match &part.reading {
            Some(reading) => format!("{}[{reading}]", part.text),
            None => part.text.clone(),
        };
        parts.iter().map(one).collect()
    }

    #[test]
    fn kana_stand_for_themselves() {
        for (text, reading, wanted) in [
            ("食べ", "たべ", "食[た]べ"),
            ("買い物", "かいもの", "買[か]い物[もの]"),
            ("お母さん", "おかあさん", "お母[かあ]さん"),
            ("聞き", "きき", "聞[き]き"),
            ("一ヶ月", "いっかげつ", "一ヶ月[いっかげつ]"),
            ("コーヒー豆", "こーひーまめ", "コーヒー豆[まめ]"),
            ("ひらがな", "ひらがな", "ひらがな"),
            ("龘", "", "龘"),
            ("今日", "きょう", "今日[きょう]"),
            ("大人気ない", "おとなげない", "大人気[おとなげ]ない"),
            ("食べ", "くう", "食べ[くう]"), // never seen; the reading is not lost
        ] {
            assert_eq!(shown(&furigana(&word(text, reading))), wanted);
        }
    }

    #[test]
    fn everyday_words_are_put_right() {
        for (words, wanted) in [
            (vec![("一", "いち"), ("人", "にん"), ("で", "で")], "一人[ひとり]で"),
            (
                vec![("十", "じゅう"), ("一", "いち"), ("人", "にん")],
                "十[じゅう]一[いち]人[にん]",
            ),
            (vec![("二", "に"), ("十", "じゅう"), ("日", "にち")], "二十日[はつか]"),
            (
                vec![("十", "じゅう"), ("二", "に"), ("日", "にち")],
                "十[じゅう]二[に]日[にち]",
            ),
            (
                vec![("見", "み"), ("に", "に"), ("行っ", "おこなっ")],
                "見[み]に行[い]っ",
            ),
            (
                vec![("会議", "かいぎ"), ("を", "を"), ("行っ", "おこなっ")],
                "会議[かいぎ]を行[おこな]っ",
            ),
            (vec![("その", "その"), ("後", "のち")], "その後[ご]"),
            (vec![("た", "た"), ("後", "のち"), ("で", "で")], "た後[あと]で"),
            (vec![("日本人", "にっぽんじん")], "日本人[にほんじん]"),
            (vec![("一", "いち")], "一[いち]"),
        ] {
            let words = words.into_iter().map(|(text, reading)| word(text, reading)).collect();
            let parts: Vec<Part> = put_right(words).iter().flat_map(furigana).collect();
            assert_eq!(shown(&parts), wanted);
        }
    }
}
