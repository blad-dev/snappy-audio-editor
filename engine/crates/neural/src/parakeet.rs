//! NVIDIA's Parakeet TDT 0.6b v3: speech as text in 25 languages of Europe, which it tells apart by itself. What onnx-asr
//! 0.14.0 does around the model (nemo.py, asr.py), for one clip.

use std::path::Path;
use std::sync::atomic::AtomicI32;

use crate::onnx::{watched, Graph, Run, Tensor};
use crate::speech::{encoder, failed, largest, part, pieces, vocabulary, Mel, SAMPLE_RATE};
use crate::{Card, NeuralError, Word};

/// The model's outputs come every 80 ms.
const FRAME_SECONDS: f64 = 0.08;
const MOST_TOKENS_PER_FRAME: usize = 10;
const STATE: [i64; 3] = [2, 1, 640];
const SHORTEST_SAMPLES: usize = SAMPLE_RATE / 10;

pub struct Parakeet {
    mel: Mel,
    encoder: Graph,
    decoder: Graph,
    tokens: Vec<String>,
    /// The token that says "nothing new here"; the numbers after it say how many frames to go on.
    blank: usize,
}

impl Parakeet {
    /// `folder` has encoder-model, decoder_joint-model and vocab.txt of onnx-asr's export. `card`: where the encoder
    /// runs on the graphics card.
    pub fn load(folder: &Path, threads: usize, card: Option<&Card>) -> Result<Self, NeuralError> {
        let tokens = vocabulary(folder)?;
        let blank = tokens.iter().position(|token| token == "<blk>");
        Ok(Self {
            mel: Mel::load()?,
            blank: blank.ok_or_else(|| failed("The model could not be read."))?,
            tokens,
            decoder: Graph::open(&part(folder, "decoder_joint-model")?, threads)?,
            encoder: encoder(folder, threads, card)?,
        })
    }

    /// As `TinyAsr::transcribe`, without a language: the model hears which one it is.
    pub fn transcribe(
        &self,
        samples: &[f32],
        cancel: &AtomicI32,
        tell: &mut dyn FnMut(f64),
    ) -> Result<Vec<Word>, NeuralError> {
        watched(cancel, |run| {
            let mut words = Vec::new();
            for piece in pieces(samples) {
                let (start, end) = (piece.start as f64, piece.end as f64);
                if piece.len() >= SHORTEST_SAMPLES {
                    let length = piece.len() as f64 / SAMPLE_RATE as f64;
                    let heard = self.hear(run, &samples[piece])?;
                    words.extend(self.words(&heard, start / SAMPLE_RATE as f64, length));
                }
                tell(end / samples.len().max(1) as f64);
            }
            Ok(words)
        })
    }

    /// The tokens with the frames that they begin and end at.
    fn hear(&self, run: &Run, samples: &[f32]) -> Result<Vec<(usize, usize, usize)>, NeuralError> {
        let [bands, count] = self.mel.of(run, samples)?;
        let inputs = [(c"audio_signal", &bands), (c"length", &count)];
        let [encoded, lengths] = self.encoder.run(run, &inputs, [c"outputs", c"encoded_lengths"])?;
        let odd = || failed("Recognition failed.");
        let (shape, encoded) = encoded.look::<f32>().ok_or_else(odd)?;
        let &[1, size, frames] = &shape[..] else {
            return Err(odd());
        };
        let (size, frames) = (size as usize, frames as usize);
        let length = lengths
            .look::<i64>()
            .and_then(|(_, n)| n.first().copied())
            .ok_or_else(odd)?;
        let length = frames.min(length.max(0) as usize); // some say one more than there are

        let zeros = vec![0f32; STATE.iter().product::<i64>() as usize];
        let mut state = [Tensor::of(&zeros, &STATE)?, Tensor::of(&zeros, &STATE)?];
        let one = [1i32];
        let (mut heard, mut last, mut at, mut here) = (Vec::new(), self.blank, 0, 0);
        while at < length {
            let frame: Vec<f32> = (0..size).map(|bin| encoded[bin * frames + at]).collect();
            let target = [last as i32];
            let inputs = [
                (c"encoder_outputs", &Tensor::of(&frame, &[1, size as i64, 1])?),
                (c"targets", &Tensor::of(&target, &[1, 1])?),
                (c"target_length", &Tensor::of(&one, &[1])?),
                (c"input_states_1", &state[0]),
                (c"input_states_2", &state[1]),
            ];
            let names = [c"outputs", c"output_states_1", c"output_states_2"];
            let [scores, first, second] = self.decoder.run(run, &inputs, names)?;
            let (_, scores) = scores.look::<f32>().ok_or_else(odd)?;
            if scores.len() <= self.tokens.len() {
                return Err(odd());
            }
            let (token, frames_on) = scores.split_at(self.tokens.len());
            let (token, step) = (largest(token), largest(frames_on));
            if token != self.blank {
                state = [first, second];
                heard.push((token, at, at + step));
                last = token;
                here += 1;
            }
            if step > 0 || token == self.blank || here == MOST_TOKENS_PER_FRAME {
                at += step.max(1);
                here = 0;
            }
        }
        Ok(heard)
    }

    fn words(&self, heard: &[(usize, usize, usize)], offset: f64, seconds: f64) -> Vec<Word> {
        let time = |frame: usize| offset + (frame as f64 * FRAME_SECONDS).min(seconds);
        words(
            heard
                .iter()
                .map(|&(token, start, end)| (&*self.tokens[token], time(start), time(end.max(start + 1)))),
        )
    }
}

/// Marks that belong to the word before them, also after a space.
const CLOSING: &str = ".,;:!?…)]}»”’";

/// One word for the pieces from one space to the next; the space may be a piece of its own.
fn words<'a>(pieces: impl Iterator<Item = (&'a str, f64, f64)>) -> Vec<Word> {
    let mut words: Vec<Word> = Vec::new();
    let mut begins = true;
    for (piece, start_seconds, end_seconds) in pieces {
        if piece.starts_with('<') && piece.ends_with('>') {
            continue; // a language, a speaker: nothing that is said
        }
        let text = piece.trim_start_matches('\u{2581}');
        begins |= text.len() < piece.len();
        if text.is_empty() {
            continue;
        }
        let said = text.chars().any(char::is_alphanumeric);
        let anew = std::mem::take(&mut begins);
        match words.last_mut() {
            Some(word) if !anew || text.chars().all(|c| CLOSING.contains(c)) => {
                word.text.push_str(text);
                if said {
                    word.end_seconds = end_seconds;
                }
            }
            _ => words.push(Word {
                text: text.to_owned(),
                start_seconds,
                end_seconds,
                joined: false,
            }),
        }
    }
    words
}

#[cfg(test)]
mod tests {
    use super::words;

    fn written(pieces: &[&str]) -> Vec<(String, f64, f64)> {
        let timed = pieces
            .iter()
            .enumerate()
            .map(|(n, piece)| (*piece, n as f64, n as f64 + 1.0));
        words(timed)
            .into_iter()
            .map(|word| (word.text, word.start_seconds, word.end_seconds))
            .collect()
    }

    #[test]
    fn a_word_goes_from_one_space_to_the_next() {
        let heard = written(&[
            "<ru>", "▁в", "▁", "7", "▁ча", "сов", "▁", ".", "▁", "«", "Да", "!", "»", "▁", "▁(", "нет", ")",
        ]);
        let wanted = [
            ("в", 1.0, 2.0),
            ("7", 3.0, 4.0),
            ("часов.", 4.0, 6.0),
            ("«Да!»", 9.0, 11.0),
            ("(нет)", 14.0, 16.0),
        ];
        let wanted: Vec<_> = wanted
            .iter()
            .map(|&(text, start, end)| (text.to_owned(), start, end))
            .collect();
        assert_eq!(heard, wanted);
    }
}
