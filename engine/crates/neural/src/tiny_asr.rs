//! TinyASR: speech as text, each word with its time. The models (32 to 39 MB, one for a few languages) are not in the
//! engine; the library is (engine/vendor/tinyasr).

use std::io::Read;
use std::sync::atomic::{AtomicI32, Ordering};

use flate2::read::GzDecoder;

use crate::NeuralError;

/// Silero VAD v6, which tells the library where somebody speaks. `Silero` runs another version.
const VAD: &[u8] = include_bytes!("../../../vendor/tinyasr/silero_vad.onnx.gz");
/// Unpacked, no model is larger than 44 MB (2027-01-02). More is no model.
const MOST_BYTES: u64 = 200 << 20;

/// A word as the model writes it, with its punctuation, and when it is said.
#[derive(Debug, Clone, PartialEq)]
pub struct Word {
    pub text: String,
    pub start_seconds: f64,
    pub end_seconds: f64,
    /// Without a space before it: Japanese and Chinese come character by character.
    pub joined: bool,
}

/// A loaded model, for any number of clips at the same time.
pub struct TinyAsr {
    models: tinyasr::Models,
}

impl TinyAsr {
    pub const SAMPLE_RATE: u32 = tinyasr::SAMPLE_RATE;

    /// `model`: a `.tzf.gz` as its project gives it out.
    pub fn load(model: &[u8], threads: usize) -> Result<Self, NeuralError> {
        let unreadable = |_| NeuralError::Failed("The model could not be read.".to_owned());
        let asr = unpack(model).map_err(unreadable)?;
        let vad = unpack(VAD).map_err(unreadable)?;
        let mut models = tinyasr::Models::load(tinyasr::Files { asr: &asr, vad: &vad })
            .map_err(|message| NeuralError::Failed(message.to_owned()))?;
        models.set_threads(threads);
        Ok(Self { models })
    }

    /// The codes of the languages it knows, as "de" or "ja-Hira".
    pub fn languages(&self) -> Vec<&str> {
        self.models.langs()
    }

    /// What is said in a clip (one channel), sentence by sentence; `tell` hears after each how much of the clip is done,
    /// 0 to 1. Heeds `cancel` between two of them: each has at most 20 s of sound.
    pub fn transcribe(
        &self,
        samples: &[f32],
        language: &str,
        cancel: &AtomicI32,
        tell: &mut dyn FnMut(f64),
    ) -> Result<Vec<Word>, NeuralError> {
        let seconds = samples.len() as f64 / f64::from(Self::SAMPLE_RATE);
        let mut run =
            tinyasr::Transcription::new(&self.models, language, tinyasr::DEFAULT_BEAM).map_err(NeuralError::Failed)?;
        run.push(samples);
        run.finish();
        let mut words = Vec::new();
        loop {
            if cancel.load(Ordering::SeqCst) != 0 {
                return Err(NeuralError::Cancelled);
            }
            let Some(sentence) = run.next() else { break };
            words.extend(sentence.into_iter().map(|word| Word {
                text: word.text,
                start_seconds: f64::from(word.start).clamp(0.0, seconds),
                end_seconds: f64::from(word.end).clamp(0.0, seconds),
                joined: word.join,
            }));
            tell((f64::from(run.position()) / seconds.max(f64::MIN_POSITIVE)).clamp(0.0, 1.0));
        }
        Ok(words)
    }
}

/// Hears which language is spoken: TinyASR's models only know what they are told.
pub struct TinyLid {
    model: tinyasr::lid::Model,
}

impl TinyLid {
    /// It hears no more than that much speech; music and silence around it do not count.
    pub const SECONDS: u64 = 60;

    pub fn load(model: &[u8]) -> Result<Self, NeuralError> {
        let unreadable = |_| NeuralError::Failed("The model could not be read.".to_owned());
        let refused = |message: &str| NeuralError::Failed(message.to_owned());
        let mut model = tinyasr::lid::Model::from_bytes(&unpack(model).map_err(unreadable)?).map_err(refused)?;
        model.set_vad(&unpack(VAD).map_err(unreadable)?).map_err(refused)?;
        Ok(Self { model })
    }

    /// The likeliest of `among`, and how likely it is among them; None if nobody speaks.
    pub fn language(&self, samples: &[f32], among: &[&str]) -> Option<(String, f32)> {
        self.model.detect(samples, among)
    }

    /// Whether it can hear `language` at all.
    pub fn knows(&self, language: &str) -> bool {
        let base = |code: &str| code.split('-').next().unwrap_or_default().to_owned();
        self.model.languages().iter().any(|known| base(known) == base(language))
    }
}

fn unpack(packed: &[u8]) -> std::io::Result<Vec<u8>> {
    let mut whole = Vec::new();
    GzDecoder::new(packed).take(MOST_BYTES).read_to_end(&mut whole)?;
    Ok(whole)
}
