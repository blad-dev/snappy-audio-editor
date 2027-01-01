//! Dialogue gives the same sound as Anki Audio Quick Editor 2.0 did. The model (81 MB) is not in this repository:
//! SNAPPY_DIALOGUE_MODEL names it, and without it only what is around it is tested, with a model that changes nothing
//! (make_unchanged_model.py). tests/goldens/dialogue.wav: make_dialogue_goldens.py.

mod common;

use std::sync::atomic::{AtomicI32, Ordering};
use std::time::{Duration, Instant};

use common::{residual_dbfs, samples};
use snappy_neural::{Dialogue, NeuralError};

fn model() -> Option<Dialogue> {
    let path = std::env::var_os("SNAPPY_DIALOGUE_MODEL")?;
    Some(Dialogue::load(&std::fs::read(path).unwrap(), 4).unwrap())
}

/// Gives back what it gets.
fn unchanged() -> Dialogue {
    Dialogue::load(include_bytes!("goldens/unchanged.onnx"), 1).unwrap()
}

fn extract(model: &Dialogue, samples: &[i16], cancel: &AtomicI32) -> Result<Vec<i16>, NeuralError> {
    let mut speech = Vec::new();
    model.extract(samples, cancel, &mut |piece| speech.extend_from_slice(piece))?;
    Ok(speech)
}

/// Longer than the stretch the model hears at once.
fn clip(length: usize) -> Vec<i16> {
    let speech = samples("deep_filter_in.wav");
    (0..length).map(|i| speech[i % speech.len()]).collect()
}

#[test]
fn extracts_the_speech_as_the_original_does() {
    let Some(model) = model() else { return };
    let want = samples("dialogue.wav");
    let got = extract(&model, &clip(420_001), &AtomicI32::new(0)).unwrap();
    assert_eq!(got.len(), 420_001);
    for (part, want) in [0, 340_000, 400_001].into_iter().zip(want.chunks(20_000)) {
        let residual = residual_dbfs(&got[part..][..20_000], want);
        assert!(residual <= -80.0, "from {part}: {residual:.1} dBFS");
    }
}

#[test]
fn what_is_around_the_model_changes_nothing() {
    let clip = clip(800_001); // three stretches
    let got = extract(&unchanged(), &clip, &AtomicI32::new(0)).unwrap();
    assert_eq!(got.len(), clip.len());
    let want: Vec<f64> = clip.iter().map(|s| f64::from(*s)).collect();
    assert!(got
        .iter()
        .zip(&want)
        .all(|(got, want)| (f64::from(*got) - want).abs() <= 2.0));
}

#[test]
fn any_length_stays_as_long_as_it_was() {
    let model = unchanged();
    for length in [0, 1, 2, 511, 512, 1025, 20_000] {
        let mut got = 0;
        let ended = model.extract(&clip(length), &AtomicI32::new(0), &mut |piece| got += piece.len());
        assert_eq!(got, length);
        assert!(matches!(ended, Ok(()) | Err(NeuralError::NoSpeech)), "{ended:?}");
    }
}

#[test]
fn a_clip_without_speech_says_so() {
    let tone = |i: usize| ((i as f64 * 440.0 * std::f64::consts::TAU / 48_000.0).sin() * 8000.0) as i16;
    let silence = [0; 50_000];
    assert_eq!(
        extract(&unchanged(), &silence, &AtomicI32::new(0)),
        Err(NeuralError::NoSpeech)
    );
    let Some(model) = model() else { return };
    let tone: Vec<i16> = (0..100_000).map(tone).collect();
    assert_eq!(extract(&model, &tone, &AtomicI32::new(0)), Err(NeuralError::NoSpeech));
}

/// Loud enough for the other check, but there is no word in it any more.
#[test]
fn a_voice_that_goes_with_the_noise_is_missed() {
    let rumble = Dialogue::load(include_bytes!("goldens/rumble.onnx"), 1).unwrap();
    let clip = clip(200_000);
    assert_eq!(extract(&rumble, &clip, &AtomicI32::new(0)), Err(NeuralError::VoiceLost));
    assert!(extract(&unchanged(), &clip, &AtomicI32::new(0)).is_ok());
    assert!(extract(&rumble, &clip[..20_000], &AtomicI32::new(0)).is_ok()); // too short to tell
}

#[test]
fn a_cancelled_job_stops_within_a_stretch() {
    let Some(model) = model() else { return };
    let cancel = AtomicI32::new(0);
    std::thread::scope(|scope| {
        scope.spawn(|| {
            std::thread::sleep(Duration::from_millis(300));
            cancel.store(1, Ordering::Relaxed);
        });
        let began = Instant::now();
        let ended = extract(&model, &clip(380_000), &cancel);
        assert_eq!(ended, Err(NeuralError::Cancelled));
        assert!(began.elapsed() < Duration::from_secs(3), "{:?}", began.elapsed());
    });
}
