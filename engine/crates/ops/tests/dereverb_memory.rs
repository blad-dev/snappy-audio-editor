//! How much memory De-reverb takes; alone in its program, since the system counts for the whole program.
#![cfg(target_os = "linux")]

use snappy_ops::dereverb::dereverb;

fn megabytes(line: &str) -> usize {
    let status = std::fs::read_to_string("/proc/self/status").unwrap();
    let found = status.lines().find(|l| l.starts_with(line)).unwrap();
    found.split_whitespace().nth(1).unwrap().parse::<usize>().unwrap() / 1024
}

#[test]
fn a_long_sound_takes_little_more_than_one_minute() {
    let three_minutes: Vec<f64> = (0..8000 * 180)
        .map(|n| f64::from(n % 2003 * 7919 % 2003) / 4000.0 - 0.25)
        .collect();
    let before = megabytes("VmRSS:");
    let clean = dereverb(&[three_minutes], 8000, 2, &|| false).unwrap();
    // The sound itself is 11 MB; in one piece it was about 78.
    let taken = megabytes("VmHWM:") - before;
    assert!(taken < 50, "{taken} MB for {} samples", clean[0].len());
}
