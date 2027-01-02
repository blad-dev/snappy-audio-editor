//! Cohere Transcribe 2.0, the large one and "nano": speech as text in 14 languages. What onnx-asr 0.14.0 does around the
//! model (cohere.py, cohere_alignment.py, ctc_alignment.py), for one clip.

use std::collections::HashMap;
use std::path::Path;
use std::sync::atomic::AtomicI32;

use serde_json::Value;
use unicode_normalization::char::is_combining_mark;
use unicode_normalization::UnicodeNormalization;

use crate::onnx::{watched, Graph, Run, Tensor};
use crate::speech::{encoder, failed, largest, part, pieces, vocabulary, Mel, SAMPLE_RATE};
use crate::{Card, NeuralError, Word};

const SHORTEST_SAMPLES: usize = SAMPLE_RATE / 10;
/// Frames of sound, a hundred a second, for one of the encoder's.
const SUBSAMPLING: usize = 8;

pub struct Cohere {
    mel: Mel,
    encoder: Graph,
    decoder: Graph,
    tokens: Tokens,
    alignment: Alignment,
    /// Language code: the token that asks for it.
    languages: HashMap<String, i64>,
    most_tokens: usize,
    /// The decoder's memory of what it wrote: layers, and numbers for each token.
    memory: [i64; 2],
}

/// What the decoder writes.
struct Tokens {
    /// None for those that are no text.
    bytes: Vec<Option<Vec<u8>>>,
    before: [i64; 5],
    end: usize,
}

impl Cohere {
    /// `folder` has encoder-model, decoder-model, vocab.txt, config.json and alignment.json of onnx-asr's export.
    /// `card`: where the encoder runs on the graphics card.
    pub fn load(folder: &Path, threads: usize, card: Option<&Card>) -> Result<Self, NeuralError> {
        let odd = || failed("The model could not be read.");
        let read = |name: &str| -> Option<Value> {
            serde_json::from_str(&std::fs::read_to_string(folder.join(name)).ok()?).ok()
        };
        let config = read("config.json").ok_or_else(odd)?;
        let number = |name: &str| config[name].as_i64().ok_or_else(odd);
        let slots = config["language_slots"].as_object().ok_or_else(odd)?;
        let languages = slots.iter().filter_map(|(code, id)| Some((code.clone(), id.as_i64()?)));
        Ok(Self {
            mel: Mel::load()?,
            tokens: Tokens::from(&vocabulary(folder)?).ok_or_else(odd)?,
            alignment: read("alignment.json")
                .as_ref()
                .and_then(Alignment::from)
                .ok_or_else(odd)?,
            languages: languages.collect(),
            most_tokens: number("max_sequence_length")? as usize,
            memory: [2 * number("decoder_layers")?, number("decoder_kv_size")?],
            decoder: Graph::open(&part(folder, "decoder-model")?, threads)?,
            encoder: encoder(folder, threads, card)?,
        })
    }

    /// As `TinyAsr::transcribe`.
    pub fn transcribe(
        &self,
        samples: &[f32],
        language: &str,
        cancel: &AtomicI32,
        tell: &mut dyn FnMut(f64),
    ) -> Result<Vec<Word>, NeuralError> {
        let language = language.split('-').next().unwrap_or_default();
        let Some(slot) = self.languages.get(language) else {
            return Err(failed(&format!("The model does not know the language \"{language}\".")));
        };
        watched(cancel, |run| {
            let mut words = Vec::new();
            for piece in pieces(samples) {
                let (start, end) = (piece.start as f64 / SAMPLE_RATE as f64, piece.end as f64);
                if piece.len() >= SHORTEST_SAMPLES {
                    let length = piece.len() as f64 / SAMPLE_RATE as f64;
                    for mut word in self.hear(run, &samples[piece], language, *slot)? {
                        word.start_seconds = start + word.start_seconds.min(length);
                        word.end_seconds = start + word.end_seconds.min(length);
                        words.push(word);
                    }
                }
                tell(end / samples.len().max(1) as f64);
            }
            Ok(words)
        })
    }

    fn hear(&self, run: &Run, samples: &[f32], language: &str, slot: i64) -> Result<Vec<Word>, NeuralError> {
        let odd = || failed("Recognition failed.");
        let [bands, count] = self.mel.of(run, samples)?;
        let inputs = [(c"audio_signal", &bands), (c"length", &count)];
        let names = [
            c"encoder_embeddings",
            c"encoder_mask",
            c"alignment_logits",
            c"word_boundary_logits",
        ];
        let [sound, mask, labels, edges] = self.encoder.run(run, &inputs, names)?;
        let sound = sound.whole(); // the decoder is always the processor's
        let [first, second, third, fourth, fifth] = self.tokens.before;
        let mut next = vec![first, second, third, fourth, fifth, slot];
        let mut length = next.len();
        let mut memory = Tensor::empty(self.decoder.input_kind(3), &[self.memory[0], 1, 0, self.memory[1]])?;
        let mut written: Vec<&[u8]> = Vec::new();
        while length < self.most_tokens {
            let [scores, grown] = {
                let ids = Tensor::of(&next, &[1, next.len() as i64])?;
                let inputs = [
                    (c"input_ids", &ids),
                    (c"encoder_embeddings", &sound),
                    (c"encoder_mask", &mask),
                    (c"decoder_mems", &memory),
                ];
                let names = [c"logits", c"decoder_hidden_states"];
                self.decoder.run(run, &inputs, names)?
            };
            let (shape, scores) = scores.look::<f32>().ok_or_else(odd)?;
            let count = *shape.last().ok_or_else(odd)? as usize;
            let token = largest(&scores[scores.len().checked_sub(count).ok_or_else(odd)?..]);
            if token == self.tokens.end {
                break;
            }
            if let Some(Some(bytes)) = self.tokens.bytes.get(token) {
                written.push(bytes);
            }
            (next, memory) = (vec![token as i64], grown);
            length += 1;
        }
        let words = words(&decoded(&written), matches!(language, "zh" | "ja"));
        let count = count
            .look::<i64>()
            .and_then(|(_, n)| n.first().copied())
            .ok_or_else(odd)? as usize;
        let (shape, labels) = labels.look::<f32>().ok_or_else(odd)?;
        let (_, edges) = edges.look::<f32>().ok_or_else(odd)?;
        let size = *shape.last().ok_or_else(odd)? as usize;
        let frames = (count.max(1) - 1) / SUBSAMPLING + 1;
        let labels = labels.get(..frames * size).ok_or_else(odd)?;
        let edges = &edges.as_chunks::<2>().0;
        let edges = edges.get(..count).ok_or_else(odd)?;
        let seconds = samples.len() as f64 / SAMPLE_RATE as f64;
        Ok(self.alignment.timed(words, labels, size, edges, seconds))
    }
}

impl Tokens {
    fn from(vocabulary: &[String]) -> Option<Self> {
        let place = |wanted: &str| vocabulary.iter().position(|token| token == wanted);
        let bytes = vocabulary.iter().map(|token| {
            if let Some(byte) = token.strip_prefix("<0x").and_then(|rest| rest.strip_suffix('>')) {
                return u8::from_str_radix(byte, 16).ok().map(|byte| vec![byte]);
            }
            let no_text = token.starts_with("<|") || token == "<unk>" || token == "<pad>";
            (!no_text).then(|| token.replace('\u{2581}', " ").into_bytes())
        });
        let before = [
            "\u{2581}",
            "<|startofcontext|>",
            "<|startoftranscript|>",
            "<|pnc|>",
            "<|verbatim|>",
        ];
        let mut ids = [0; 5];
        for (id, token) in ids.iter_mut().zip(before) {
            *id = place(token)? as i64;
        }
        Some(Self {
            bytes: bytes.collect(),
            before: ids,
            end: place("<|endoftext|>")?,
        })
    }
}

/// The text of each token. A character of several tokens belongs to the last of them.
fn decoded(written: &[&[u8]]) -> Vec<String> {
    let mut open: Vec<u8> = Vec::new();
    let mut texts = Vec::new();
    for (at, bytes) in written.iter().enumerate() {
        open.extend(*bytes);
        let mut text = String::new();
        loop {
            match std::str::from_utf8(&open) {
                Ok(whole) => {
                    text.push_str(whole);
                    open.clear();
                }
                Err(error) => {
                    let good = error.valid_up_to();
                    text.push_str(&String::from_utf8_lossy(&open[..good]));
                    open.drain(..good);
                    match error.error_len() {
                        Some(bad) => open.drain(..bad),
                        None if at + 1 == written.len() => open.drain(..),
                        None => break, // the next token goes on with it
                    };
                    text.push('\u{fffd}');
                }
            }
            if open.is_empty() {
                break;
            }
        }
        texts.push(text);
    }
    texts
}

/// Words with what stands before them: nothing, or a space. Chinese and Japanese (`apart`) stay token by token.
fn words(tokens: &[String], apart: bool) -> Vec<(String, bool)> {
    let mut words: Vec<(String, bool)> = Vec::new();
    for token in tokens.iter().filter(|token| !token.is_empty()) {
        let text = token.strip_prefix(' ');
        match words.last_mut() {
            Some((word, _)) if text.is_none() && !apart => word.push_str(token),
            last => {
                let joined = text.is_none() && last.is_some();
                words.push((text.unwrap_or(token).to_owned(), joined));
            }
        }
    }
    words
}

/// Finds when each word was said, by what the encoder heard.
struct Alignment {
    labels: HashMap<String, usize>,
    ranks: HashMap<(String, String), usize>,
    blank: usize,
    radius: usize,
    cost: f64,
    shortest: usize,
}

impl Alignment {
    fn from(config: &Value) -> Option<Self> {
        let number = |name: &str| config[name].as_u64().map(|n| n as usize);
        let labels = config["vocab"].as_object()?;
        let labels = labels
            .iter()
            .map(|(text, id)| Some((text.clone(), id.as_u64()? as usize)));
        let pairs = config["merges"].as_array()?.iter().enumerate();
        let pairs =
            pairs.map(|(rank, pair)| Some(((pair[0].as_str()?.to_owned(), pair[1].as_str()?.to_owned()), rank)));
        Some(Self {
            labels: labels.collect::<Option<_>>()?,
            ranks: pairs.collect::<Option<_>>()?,
            blank: number("blank_id")?,
            radius: number("word_boundary_window_frames")?,
            cost: config["word_boundary_penalty"].as_f64()?,
            shortest: number("word_boundary_min_duration_frames")?,
        })
    }

    /// `labels`: `size` scores for each of the encoder's frames; `edges`: for each frame of sound, how much it looks
    /// like a word's start and end. Without a fitting time the words share the clip evenly.
    fn timed(
        &self,
        words: Vec<(String, bool)>,
        labels: &[f32],
        size: usize,
        edges: &[[f32; 2]],
        seconds: f64,
    ) -> Vec<Word> {
        let (mut ids, mut ends, mut made): (Vec<usize>, Vec<usize>, Vec<Word>) = Default::default();
        let mut before = String::new();
        for (text, joined) in words {
            let heard = self.ids(&text);
            match made.last_mut() {
                // Punctuation belongs to the word before it, or to the first one.
                Some(word) if heard.is_empty() => {
                    word.text.push_str(if joined { "" } else { " " });
                    word.text.push_str(&text);
                }
                None if heard.is_empty() => before.push_str(&text),
                _ => {
                    ids.extend(heard);
                    ends.push(ids.len());
                    made.push(Word {
                        text: std::mem::take(&mut before) + &text,
                        start_seconds: 0.0,
                        end_seconds: 0.0,
                        joined,
                    });
                }
            }
        }
        let count = made.len().max(1) as f64;
        let times = self.times(&ids, &ends, labels, size, edges);
        for (at, word) in made.iter_mut().enumerate() {
            let evenly = (at as f64 * seconds / count, (at + 1) as f64 * seconds / count);
            let times = times.as_ref().and_then(|times| times.get(at));
            (word.start_seconds, word.end_seconds) =
                times.map_or(evenly, |[start, end]| (*start as f64 / 100.0, *end as f64 / 100.0));
        }
        made
    }

    fn times(
        &self,
        ids: &[usize],
        ends: &[usize],
        labels: &[f32],
        size: usize,
        edges: &[[f32; 2]],
    ) -> Option<Vec<[usize; 2]>> {
        let frames = labels.len() / size.max(1);
        let needed = ids.len() + ids.windows(2).filter(|pair| pair[0] == pair[1]).count();
        if ids.is_empty() || edges.is_empty() || needed > 2 * frames || ids.iter().any(|id| *id >= size) {
            return None;
        }
        // Each frame counts twice if a long text needs more steps.
        let factor = if needed > frames { 2 } else { 1 };
        let score = |frame: usize, label: usize| labels[frame / factor * size + label];
        let said = viterbi(frames * factor, ids, self.blank, score)?;
        let starts = std::iter::once(&0).chain(ends);
        let around = starts.zip(ends).map(|(first, end)| [said[*first].0, said[end - 1].1]);
        let around: Vec<_> = around.map(|pair| pair.map(|at| at * SUBSAMPLING / factor)).collect();
        let coarse = || around.iter().map(|pair| pair.map(|at| at.min(edges.len()))).collect();
        Some(self.refined(&around, edges).unwrap_or_else(coarse))
    }

    /// The likeliest starts and ends near `around`: no word overlaps the next, none is shorter than `shortest`.
    fn refined(&self, around: &[[usize; 2]], edges: &[[f32; 2]]) -> Option<Vec<[usize; 2]>> {
        let likely = |at: usize, end: usize| -f64::from(-edges[at.min(edges.len() - 1)][end]).exp().ln_1p();
        let mut before: Option<(usize, Vec<f64>)> = None; // the first frame looked at, and the best up to each
                                                          // For each place the first frame looked at, where it came from, and which of the frames until then is best.
        let mut trace: Vec<(usize, Vec<usize>, Vec<usize>)> = Vec::new();
        for (place, centre) in around.iter().flatten().enumerate() {
            let end = place % 2;
            let frames = centre.saturating_sub(self.radius)..(edges.len() + 1).min(centre + self.radius + 1);
            let first = frames.start;
            let mut from = Vec::new();
            let values = frames.map(|at| {
                let own = likely(at, end) - self.cost * at.abs_diff(*centre) as f64;
                let Some((start, values)) = &before else {
                    from.push(0);
                    return own;
                };
                let limit = at.checked_sub(if end == 1 { self.shortest } else { 0 });
                let Some(last) = limit
                    .and_then(|limit| limit.checked_sub(*start))
                    .filter(|_| !values.is_empty())
                else {
                    from.push(0);
                    return f64::NEG_INFINITY;
                };
                let last = last.min(values.len() - 1);
                from.push(last);
                own + values[last]
            });
            let mut values: Vec<f64> = values.collect();
            if !values.iter().any(|value| value.is_finite()) {
                return None;
            }
            // From here on each place has the best until then; of equals the latest, as the original has it.
            let mut best = 0;
            let own: Vec<usize> = (0..values.len())
                .map(|at| {
                    if values[at] >= values[best] {
                        best = at;
                    }
                    best
                })
                .collect();
            for (at, best) in own.iter().enumerate().rev() {
                values[at] = values[*best];
            }
            trace.push((first, from, own));
            before = Some((first, values));
        }
        // Back from the best end.
        let mut made = Vec::with_capacity(around.len() * 2);
        let mut at = usize::MAX;
        for (first, from, own) in trace.iter().rev() {
            let here = own[at.min(own.len() - 1)];
            made.push(first + here);
            at = from[here];
        }
        made.reverse();
        Some(made.as_chunks::<2>().0.to_vec())
    }

    /// The labels of a word, as the encoder's own small vocabulary spells it.
    fn ids(&self, word: &str) -> Vec<usize> {
        let mut parts: Vec<String> = Vec::new();
        for c in format!("\u{2581}{}", plain(word).replace(' ', "\u{2581}")).chars() {
            match self.labels.contains_key(c.encode_utf8(&mut [0; 4])) {
                true => parts.push(c.to_string()),
                false => parts.extend(c.to_string().bytes().map(|byte| format!("<0x{byte:02X}>"))),
            }
        }
        if parts.len() == 1 {
            return Vec::new(); // nothing but the sign for a word's beginning
        }
        while parts.len() > 1 {
            let rank = |at: usize| self.ranks.get(&(parts[at].clone(), parts[at + 1].clone()));
            let Some((_, at)) = (0..parts.len() - 1).filter_map(|at| Some((rank(at)?, at))).min() else {
                break;
            };
            let second = parts.remove(at + 1);
            parts[at].push_str(&second);
        }
        let known = parts.iter().filter_map(|part| self.labels.get(part).copied());
        known.filter(|id| *id != self.blank).collect()
    }
}

/// Small letters and digits only, and the point within a number.
fn plain(word: &str) -> String {
    let small = word
        .nfkc()
        .collect::<String>()
        .to_lowercase()
        .replace('ß', "ss")
        .replace('ς', "σ");
    let text: Vec<char> = small.nfkc().collect();
    let digit = |at: Option<usize>| at.and_then(|at| text.get(at)).is_some_and(|c| c.is_numeric());
    let mut made = String::new();
    for (at, c) in text.iter().enumerate() {
        if matches!(c, '.' | '\u{66b}') && digit(at.checked_sub(1)) && digit(Some(at + 1)) {
            made.push('.');
        } else if c.is_whitespace() {
            made.push(' ');
        } else if c.is_alphanumeric() || is_combining_mark(*c) {
            made.push(*c);
        }
    }
    made.split_whitespace().collect::<Vec<_>>().join(" ")
}

/// The frames of each label on the likeliest way through all of them, blanks between them allowed.
fn viterbi(
    frames: usize,
    ids: &[usize],
    blank: usize,
    score: impl Fn(usize, usize) -> f32,
) -> Option<Vec<(usize, usize)>> {
    if frames < ids.len() || frames == 0 {
        return None;
    }
    let mut labels = vec![blank; ids.len() * 2 + 1];
    for (at, id) in ids.iter().enumerate() {
        labels[at * 2 + 1] = *id;
    }
    let states = labels.len();
    let mut scores = vec![f32::NEG_INFINITY; states];
    (scores[0], scores[1]) = (score(0, labels[0]), score(0, labels[1]));
    let mut steps = vec![0u8; frames * states];
    for frame in 1..frames {
        for state in (0..states).rev() {
            let (mut best, mut step) = (scores[state], 0);
            if state >= 1 && scores[state - 1] > best {
                (best, step) = (scores[state - 1], 1);
            }
            // Over a blank only between different labels.
            if state >= 2 && labels[state] != labels[state - 2] && scores[state - 2] > best {
                (best, step) = (scores[state - 2], 2);
            }
            scores[state] = best + score(frame, labels[state]);
            steps[frame * states + state] = step;
        }
    }
    let mut state = states - 2 + usize::from(scores[states - 1] > scores[states - 2]);
    if !scores[state].is_finite() {
        return None;
    }
    let mut path = vec![0; frames];
    for frame in (0..frames).rev() {
        path[frame] = state;
        state -= usize::from(steps[frame * states + state]);
    }
    let first = |state: usize| path.partition_point(|at| *at < state);
    Some(
        (0..ids.len())
            .map(|at| (first(2 * at + 1), first(2 * at + 2)))
            .collect(),
    )
}
