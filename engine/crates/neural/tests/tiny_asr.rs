//! What TinyASR hears. Its models (32 MB and more) are not in this repository: SNAPPY_TINYASR_MODELS names a folder with
//! `fr-de.tzf.gz` and `ja.tzf.gz`; without it only the refusals are tested.

mod common;

use std::path::PathBuf;
use std::sync::atomic::{AtomicI32, Ordering};

use common::samples;
use snappy_neural::{NeuralError, TinyAsr, Word};

fn model(name: &str) -> Option<TinyAsr> {
    let folder = PathBuf::from(std::env::var_os("SNAPPY_TINYASR_MODELS")?);
    Some(TinyAsr::load(&std::fs::read(folder.join(name)).unwrap(), 2).unwrap())
}

/// A recording of 48 kHz as the model wants it.
fn speech() -> Vec<f32> {
    let all = samples("deep_filter_in.wav");
    all.chunks_exact(3)
        .map(|three| three.iter().map(|s| f32::from(*s)).sum::<f32>() / 3.0 / 32768.0)
        .collect()
}

fn hear(model: &TinyAsr, samples: &[f32], language: &str) -> Vec<Word> {
    model
        .transcribe(samples, language, &AtomicI32::new(0), &mut |_| {})
        .unwrap()
}

#[test]
fn what_is_no_model_is_refused() {
    for bytes in [&b""[..], b"no model", include_bytes!("goldens/deep_filter_in.wav")] {
        assert!(matches!(TinyAsr::load(bytes, 1), Err(NeuralError::Failed(_))));
    }
}

#[test]
fn the_words_come_in_order_and_within_the_clip() {
    let Some(model) = model("fr-de.tzf.gz") else { return };
    assert_eq!(model.languages(), ["fr", "de"]);
    let clip = speech();
    let seconds = clip.len() as f64 / f64::from(TinyAsr::SAMPLE_RATE);
    let words = hear(&model, &clip, "de");
    assert!(!words.is_empty());
    let mut last = 0.0;
    for word in &words {
        assert!(
            last <= word.start_seconds && word.start_seconds <= word.end_seconds,
            "{words:?}"
        );
        last = word.end_seconds;
    }
    assert!(last <= seconds, "{words:?}");
}

#[test]
fn silence_and_next_to_nothing_have_no_words() {
    let Some(model) = model("fr-de.tzf.gz") else { return };
    for length in [0, 1, 159, 16_000, 40 * 16_000] {
        assert_eq!(hear(&model, &vec![0.0; length], "de"), []);
    }
}

#[test]
fn a_language_the_model_does_not_know_is_refused() {
    let Some(model) = model("fr-de.tzf.gz") else { return };
    for language in ["ja", "", "fr,de"] {
        let heard = model.transcribe(&speech(), language, &AtomicI32::new(0), &mut |_| {});
        assert!(matches!(heard, Err(NeuralError::Failed(_))), "{language}");
    }
}

#[test]
fn a_canceled_clip_ends_after_the_sentence() {
    let Some(model) = model("fr-de.tzf.gz") else { return };
    let (clip, pause) = (speech(), vec![0.0; 32_000]);
    let long: Vec<f32> = (0..4).flat_map(|_| [&clip[..], &pause[..]].concat()).collect();
    let (cancel, mut told) = (AtomicI32::new(0), 0);
    let heard = model.transcribe(&long, "de", &cancel, &mut |_| {
        told += 1;
        cancel.store(1, Ordering::SeqCst);
    });
    assert_eq!((heard, told), (Err(NeuralError::Cancelled), 1));
}

#[test]
fn japanese_is_timed_character_by_character() {
    let Some(model) = model("ja.tzf.gz") else { return };
    let Some(clip) = std::env::var_os("SNAPPY_TINYASR_JAPANESE") else {
        return;
    };
    let clip: Vec<f32> = std::fs::read(clip)
        .unwrap()
        .chunks_exact(4)
        .map(|b| f32::from_le_bytes([b[0], b[1], b[2], b[3]]))
        .collect();
    let words = hear(&model, &clip, "ja");
    assert!(words.len() > 50, "{words:?}");
    assert!(words.iter().all(|word| word.text.chars().count() <= 3), "{words:?}");
}
