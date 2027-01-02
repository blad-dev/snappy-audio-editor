//! What is said in a clip: words with their times.

use std::io::Read;
use std::path::{Path, PathBuf};
use std::sync::atomic::AtomicI32;

use snappy_neural::{TinyAsr, Word};
use snappy_ops::{resolve_output_policy, SourceMeta};
use snappy_protocol::{ErrorCode, OutputFormat, SpeechModel, SpokenWord, TranscribeParams, TranscribeResult};

use crate::denoise::Models;
use crate::export::wav_data;
use crate::jobs::{encode, Failure};

pub(crate) fn transcribe(
    p: &TranscribeParams,
    id: u64,
    models: &Models,
    cancel: &AtomicI32,
    tell: &dyn Fn(f64),
) -> Result<TranscribeResult, Failure> {
    let path = Path::new(&p.path);
    if !path.is_file() {
        let message = format!("Audio file not found: {}", path.display());
        return Err(Failure::new(ErrorCode::MediaMissing, message));
    }
    let model = match p.model {
        SpeechModel::Tinyasr => models.tiny_asr(&p.model_file)?,
    };
    let start_ms = p.start_ms.unwrap_or(0);
    let samples = samples(path, id, (start_ms, p.end_ms), cancel)?;
    let words = model.transcribe(&samples, &p.language, cancel, &mut |done| tell(done))?;
    Ok(TranscribeResult {
        words: words.into_iter().map(|word| spoken(word, start_ms)).collect(),
    })
}

fn spoken(word: Word, start_ms: u64) -> SpokenWord {
    let ms = |seconds: f64| start_ms + (seconds * 1000.0).round() as u64;
    SpokenWord {
        start_ms: ms(word.start_seconds),
        end_ms: ms(word.end_seconds),
        text: word.text,
        joined: word.joined,
    }
}

/// The part of a clip as the model hears it: one channel, 16 kHz.
fn samples(
    path: &Path,
    id: u64,
    (start_ms, end_ms): (u64, Option<u64>),
    cancel: &AtomicI32,
) -> Result<Vec<f32>, Failure> {
    let mono = SourceMeta {
        sample_rate: Some(TinyAsr::SAMPLE_RATE),
        channels: Some(1),
        ..SourceMeta::default()
    };
    let heard = Heard(std::env::temp_dir().join(format!("snappy-heard-{}-{id}.wav", std::process::id())));
    let policy = resolve_output_policy(OutputFormat::Wav, &mono);
    encode(path, None, &heard.0, "anull", &policy, cancel)?;
    let bytes_at = |ms: u64| ms.saturating_mul(u64::from(TinyAsr::SAMPLE_RATE)) / 1000 * 2;
    let unreadable = |error| Failure::audio(format!("Could not read the audio: {error}"));
    let mut wav = wav_data(&heard.0).map_err(unreadable)?;
    let skipped = bytes_at(start_ms);
    std::io::copy(&mut wav.by_ref().take(skipped), &mut std::io::sink()).map_err(unreadable)?;
    let wanted = end_ms.map_or(u64::MAX, |end| bytes_at(end).saturating_sub(skipped));
    let mut bytes = Vec::new();
    wav.take(wanted).read_to_end(&mut bytes).map_err(unreadable)?;
    let samples = bytes.as_chunks::<2>().0.iter();
    Ok(samples.map(|b| f32::from(i16::from_le_bytes(*b)) / 32768.0).collect())
}

/// A file of this job, gone with it.
struct Heard(PathBuf);

impl Drop for Heard {
    fn drop(&mut self) {
        let _ = std::fs::remove_file(&self.0);
    }
}
