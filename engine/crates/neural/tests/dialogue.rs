//! Dialogue gives the same sound as Anki Audio Quick Editor 2.0 did. The model (81 MB) is not in this repository:
//! SNAPPY_DIALOGUE_MODEL names it, and without it nothing is tested here. tests/goldens/dialogue.wav:
//! make_dialogue_goldens.py.

mod common;

use std::sync::atomic::{AtomicI32, Ordering};
use std::time::{Duration, Instant};

use common::{residual_dbfs, samples};
use snappy_neural::{Dialogue, NeuralError};

fn model() -> Option<Dialogue> {
    let path = std::env::var_os("SNAPPY_DIALOGUE_MODEL")?;
    Some(Dialogue::load(&std::fs::read(path).unwrap(), 4).unwrap())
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
fn any_length_stays_as_long_as_it_was() {
    let Some(model) = model() else { return };
    for length in [0, 1, 2, 511, 512, 1025, 20_000] {
        assert_eq!(
            extract(&model, &clip(length), &AtomicI32::new(0)).unwrap().len(),
            length
        );
    }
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
