//! What is said in a clip: words with their times.

use std::io::Read;
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicI32, Ordering};

use snappy_neural::{TinyAsr, TinyLid, Word};
use snappy_ops::{resolve_output_policy, SourceMeta};
use snappy_protocol::{
    CardFiles, ErrorCode, OutputFormat, ReadPart, ReadingsParams, ReadingsResult, SpeechModel, SpokenLanguageParams,
    SpokenLanguageResult, SpokenWord, TranscribeParams, TranscribeResult,
};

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
    let path = there(&p.path)?;
    let start_ms = p.start_ms.unwrap_or(0);
    let samples = samples(path, id, (start_ms, p.end_ms), cancel)?;
    if p.model != SpeechModel::Tinyasr && !models.anybody_speaks(&samples, cancel)? {
        return Ok(TranscribeResult {
            words: Vec::new(),
            card_failed: None,
        });
    }
    let heard = |card: Option<&CardFiles>| -> Result<Vec<Word>, Failure> {
        let model = models.speech(p.model, &p.model_file, card)?;
        let words = model.transcribe(&samples, &p.language, cancel, &mut |done| tell(done));
        drop(model);
        models.speech_used();
        Ok(words?)
    };
    let (words, card_failed) = match heard(p.card.as_ref()) {
        Err(failure) if p.card.is_some() && cancel.load(Ordering::SeqCst) == 0 => (heard(None)?, Some(failure.message)),
        words => (words?, None),
    };
    Ok(TranscribeResult {
        words: words.into_iter().map(|word| spoken(word, start_ms)).collect(),
        card_failed,
    })
}

pub(crate) fn readings(p: &ReadingsParams, models: &Models) -> Result<ReadingsResult, Failure> {
    let parts = models.japanese(&p.dictionary)?.read(&p.text);
    let part = |part: snappy_readings::Part| ReadPart {
        text: part.text,
        reading: part.reading,
    };
    Ok(ReadingsResult {
        parts: parts.into_iter().map(part).collect(),
    })
}

pub(crate) fn spoken_language(
    p: &SpokenLanguageParams,
    id: u64,
    models: &Models,
    cancel: &AtomicI32,
) -> Result<SpokenLanguageResult, Failure> {
    let path = there(&p.path)?;
    let model = models.tiny_lid(&p.model_file)?;
    let among: Vec<&str> = p.among.iter().map(String::as_str).collect();
    let heard = match among.is_empty() {
        true => None, // the library would choose from all it knows
        false => model.language(&samples(path, id, (0, Some(TinyLid::SECONDS * 1000)), cancel)?, &among),
    };
    let (language, sure) = heard.map_or((None, 0.0), |(language, sure)| (Some(language), f64::from(sure)));
    Ok(SpokenLanguageResult { language, sure })
}

fn there(path: &str) -> Result<&Path, Failure> {
    let path = Path::new(path);
    if path.is_file() {
        return Ok(path);
    }
    let message = format!("Audio file not found: {}", path.display());
    Err(Failure::new(ErrorCode::MediaMissing, message))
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
