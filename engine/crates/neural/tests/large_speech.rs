//! Parakeet and Cohere, with SNAPPY_SPEECH_MODELS=<folder with parakeet, cohere-nano, cohere> and the clips beside them.

use std::path::{Path, PathBuf};
use std::sync::atomic::AtomicI32;
use std::time::Instant;

use snappy_neural::{Card, Cohere, NeuralError, Parakeet, Word};

fn model(name: &str) -> Option<PathBuf> {
    let folder = PathBuf::from(std::env::var_os("SNAPPY_SPEECH_MODELS")?).join(name);
    folder.is_dir().then_some(folder)
}

/// With SNAPPY_WEBGPU=<the plugin's file>, and encoder-model.fp16.onnx in the model's folder "card": on the graphics card.
fn card(folder: &Path) -> Option<Card> {
    let library = PathBuf::from(std::env::var_os("SNAPPY_WEBGPU")?);
    let encoder = folder.join("card/encoder-model.fp16.onnx");
    Some(Card { encoder, library })
}

fn clip(name: &str) -> Vec<f32> {
    let folder = PathBuf::from(std::env::var_os("SNAPPY_SPEECH_CLIPS").expect("SNAPPY_SPEECH_CLIPS"));
    let bytes = std::fs::read(folder.join(name)).unwrap();
    bytes
        .as_chunks::<4>()
        .0
        .iter()
        .map(|b| f32::from_le_bytes(*b))
        .collect()
}

fn told(what: &str, begun: Instant, words: &[Word]) -> String {
    let mut text = String::new();
    for word in words {
        text += if word.joined || text.is_empty() { "" } else { " " };
        text += &word.text;
    }
    let times: Vec<String> = words
        .iter()
        .map(|w| format!("{}@{:.2}-{:.2}", w.text, w.start_seconds, w.end_seconds))
        .collect();
    println!(
        "{what}: {:.2} s\n{text}\n{}",
        begun.elapsed().as_secs_f64(),
        times.join(" ")
    );
    assert!(words.iter().all(|w| w.start_seconds <= w.end_seconds), "{times:?}");
    text
}

#[test]
fn parakeet_writes_down_what_is_said() {
    let Some(folder) = model("parakeet") else { return };
    let begun = Instant::now();
    let model = Parakeet::load(&folder, 4, card(&folder).as_ref()).unwrap();
    println!("loaded: {:.2} s", begun.elapsed().as_secs_f64());
    for name in std::env::var("CLIPS").unwrap_or("vertrag.f32".to_owned()).split(',') {
        let begun = Instant::now();
        let words = model.transcribe(&clip(name.split(':').next().unwrap()), &AtomicI32::new(0), &mut |_| {});
        told(name, begun, &words.unwrap());
    }
    let stopped = model.transcribe(&clip("vertrag.f32"), &AtomicI32::new(1), &mut |_| {});
    assert_eq!(stopped, Err(NeuralError::Cancelled));
}

#[test]
fn cohere_writes_down_what_is_said() {
    let Some(folder) = model("cohere") else { return };
    let begun = Instant::now();
    let model = Cohere::load(&folder, 4, card(&folder).as_ref()).unwrap();
    println!("loaded: {:.2} s", begun.elapsed().as_secs_f64());
    for name in std::env::var("CLIPS").unwrap_or("vertrag.f32:de".to_owned()).split(',') {
        let (file, language) = name.split_once(':').unwrap_or((name, "de"));
        let begun = Instant::now();
        let words = model.transcribe(&clip(file), language, &AtomicI32::new(0), &mut |_| {});
        told(name, begun, &words.unwrap());
    }
    let stopped = model.transcribe(&clip("vertrag.f32"), "de", &AtomicI32::new(1), &mut |_| {});
    assert_eq!(stopped, Err(NeuralError::Cancelled));
    assert!(model.transcribe(&[], "ru", &AtomicI32::new(0), &mut |_| {}).is_err());
}
