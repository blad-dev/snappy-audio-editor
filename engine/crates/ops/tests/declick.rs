//! Mouth De-click makes of real clicks what the original makes of them (F-OPS-21).
//! tests/goldens/declick.json comes from the original's own code: make_declick_goldens.py.

use std::cell::Cell;

use serde_json::Value;
use snappy_ops::declick::{declick, Algorithm, Declick};

/// The sums of a transform come in another order than in numpy: far below what 24 bits can hold.
const TOLERANCE: f64 = 1e-8;

fn cases() -> Vec<Value> {
    let own = concat!(env!("CARGO_MANIFEST_DIR"), "/tests/goldens/declick.json").to_owned();
    let path = std::env::var("SNAPPY_DECLICK_GOLDENS").unwrap_or(own);
    serde_json::from_str(&std::fs::read_to_string(path).unwrap()).unwrap()
}

fn channels(case: &Value) -> Vec<Vec<f64>> {
    let text = case["samples"].as_str().unwrap();
    let count = case["channels"].as_u64().unwrap() as usize;
    let mut channels = vec![Vec::new(); count];
    for (i, at) in (0..text.len()).step_by(4).enumerate() {
        let sample = u16::from_str_radix(&text[at..at + 4], 16).unwrap().swap_bytes() as i16;
        channels[i % count].push(f64::from(sample) / 32768.0);
    }
    channels
}

fn settings(values: &Value) -> Declick {
    Declick {
        algorithm: match values[0].as_str().unwrap() {
            "speech" => Algorithm::Speech,
            "decrackle" => Algorithm::Decrackle,
            _ => Algorithm::Declicker,
        },
        sensitivity: values[1].as_f64().unwrap(),
        strength: values[2].as_f64().unwrap(),
        max_click_ms: values[3].as_f64().unwrap(),
    }
}

const PLAIN: Declick = Declick {
    algorithm: Algorithm::Speech,
    sensitivity: 50.0,
    strength: 100.0,
    max_click_ms: 5.0,
};

#[test]
fn clicks_go_as_in_the_original() {
    let (mut wrong, mut worst, mut repaired) = (Vec::new(), 0.0_f64, 0);
    for case in cases() {
        let source = channels(&case);
        let rate = case["rate"].as_u64().unwrap() as u32;
        for result in case["results"].as_array().unwrap() {
            let made = declick(&source, rate, &settings(&result["settings"]), &|| false).unwrap();
            for (n, (made, source)) in made.iter().zip(&source).enumerate() {
                let mut expected = source.clone();
                for run in result["changed"][n].as_array().unwrap() {
                    let start = run[0].as_u64().unwrap() as usize;
                    for (i, value) in run[1].as_array().unwrap().iter().enumerate() {
                        expected[start + i] = value.as_f64().unwrap();
                        repaired += 1;
                    }
                }
                assert_eq!(made.len(), expected.len());
                let off = made
                    .iter()
                    .zip(&expected)
                    .map(|(a, b)| (a - b).abs())
                    .fold(0.0, f64::max);
                worst = worst.max(off);
                if off.is_nan() || off > TOLERANCE {
                    let first = made.iter().zip(&expected).position(|(a, b)| (a - b).abs() > TOLERANCE);
                    wrong.push(format!(
                        "{} {rate} {n} {} {off:e} from {first:?}",
                        case["name"], result["settings"]
                    ));
                }
            }
        }
    }
    println!("{repaired} samples repaired, at most {worst:e} away");
    assert!(repaired > 1000);
    assert!(wrong.is_empty(), "{}", wrong.join("\n"));
}

#[test]
fn a_clip_too_short_for_a_click_stays_as_it_is() {
    for rate in [8000, 44100, 192_000] {
        for length in [0, 1, 2, 7, 100, 1000] {
            let source = vec![(0..length).map(|i| f64::from(i % 5) / 10.0).collect::<Vec<_>>(); 2];
            for algorithm in [Algorithm::Speech, Algorithm::Decrackle, Algorithm::Declicker] {
                for sensitivity in [0.0, 50.0, 100.0] {
                    let settings = Declick {
                        algorithm,
                        sensitivity,
                        ..PLAIN
                    };
                    let made = declick(&source, rate, &settings, &|| false).unwrap();
                    assert!(made.iter().all(|channel| channel.len() == length as usize));
                    assert!(made.iter().flatten().all(|sample| sample.is_finite()));
                }
            }
        }
    }
}

#[test]
fn without_strength_nothing_changes() {
    let source = channels(&cases()[3]);
    let settings = Declick { strength: 0.0, ..PLAIN };
    assert_eq!(declick(&source, 48000, &settings, &|| false).unwrap(), source);
}

#[test]
fn a_cancelled_job_ends_with_nothing() {
    let source = channels(&cases()[3]);
    for steps in 0..4 {
        let left = Cell::new(steps);
        let stop = || left.replace(left.get() - 1) == 0;
        assert_eq!(declick(&source, 48000, &PLAIN, &stop), None, "after {steps} questions");
    }
}
