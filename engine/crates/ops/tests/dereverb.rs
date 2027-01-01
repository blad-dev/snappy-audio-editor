//! De-reverb's WPE against the same written in NumPy (make_dereverb_goldens.py).

use std::sync::atomic::{AtomicUsize, Ordering};

use snappy_ops::dereverb::dereverb;

fn golden(name: &str) -> Vec<f64> {
    let path = format!("{}/tests/goldens/dereverb_{name}.f64", env!("CARGO_MANIFEST_DIR"));
    let bytes = std::fs::read(path).unwrap();
    bytes
        .as_chunks::<8>()
        .0
        .iter()
        .map(|b| f64::from_le_bytes(*b))
        .collect()
}

fn clean(samples: &[f64], rate: u32, threads: usize) -> Vec<f64> {
    dereverb(&[samples.to_vec()], rate, threads, &|| false)
        .unwrap()
        .remove(0)
}

fn farthest(a: &[f64], b: &[f64]) -> f64 {
    assert_eq!(a.len(), b.len());
    a.iter().zip(b).map(|(a, b)| (a - b).abs()).fold(0.0, f64::max)
}

#[test]
fn it_is_wpe_however_many_threads_work() {
    let (echo, wanted) = (golden("echo"), golden("clean"));
    for threads in [1, 3] {
        assert!(farthest(&clean(&echo, 8000, threads), &wanted) < 1e-6);
    }
}

#[test]
fn the_pauses_get_quieter_and_the_voice_stays() {
    let (dry, echo) = (golden("dry"), golden("echo"));
    let clean = clean(&echo, 8000, 1);
    let level = |sound: &[f64], voiced: bool| -> f64 {
        let chosen = sound.iter().zip(&dry).filter(|(_, d)| (d.abs() > 1e-9) == voiced);
        chosen.map(|(s, _)| s * s).sum::<f64>()
    };
    let in_db = |voiced| 10.0 * (level(&clean, voiced) / level(&echo, voiced)).log10();
    assert!(in_db(false) < -0.5, "pauses {:.1} dB", in_db(false));
    assert!(in_db(true).abs() < 1.5, "voice {:.1} dB", in_db(true));
}

#[test]
fn silence_and_the_shortest_clips_stay_sound_of_the_same_length() {
    for samples in [vec![], vec![0.5], vec![0.0; 5000], vec![0.1; 300]] {
        let clean = clean(&samples, 8000, 2);
        assert_eq!(clean.len(), samples.len());
        assert!(clean.iter().all(|s| s.is_finite() && s.abs() <= 0.6), "{samples:?}");
    }
    assert_eq!(clean(&[0.0; 5000], 48_000, 1), [0.0; 5000]);
}

#[test]
fn each_channel_stands_for_itself() {
    let echo = golden("echo");
    let quiet: Vec<f64> = echo.iter().rev().map(|s| s / 10.0).collect();
    let both = dereverb(&[echo.clone(), quiet.clone()], 8000, 2, &|| false).unwrap();
    assert_eq!(both, [clean(&echo, 8000, 1), clean(&quiet, 8000, 1)]);
}

#[test]
fn it_ends_soon_when_told_to() {
    let asked = AtomicUsize::new(0);
    let stop = || asked.fetch_add(1, Ordering::SeqCst) >= 3;
    assert_eq!(dereverb(&[golden("echo")], 8000, 2, &stop), None);
    assert!(asked.into_inner() < 8);
}

#[test]
fn a_long_sound_in_pieces_has_no_seam() {
    // The same speech again and again: wherever the seams are, each round sounds like the one before.
    let echo = golden("echo");
    let long: Vec<f64> = echo.iter().copied().cycle().take(8000 * 150).collect();
    let clean = clean(&long, 8000, 2);
    assert_eq!(clean.len(), long.len());
    let settled = 2 * echo.len();
    let end = long.len() - 8000;
    let apart = farthest(&clean[settled..end], &clean[settled - echo.len()..end - echo.len()]);
    let loudest = echo.iter().fold(0.0, |most: f64, s| most.max(s.abs()));
    assert!(apart < 0.05 * loudest, "{apart} of {loudest}");
}
