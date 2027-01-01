//! decode gives the samples the ffmpeg CLI (built from the same static libraries) decodes, for
//! the formats Praat cannot read itself. That build has no f64 output, so the reference is the
//! CLI's 24-bit WAV: the same frames, each sample within one 24-bit step; 16-bit WAV is exact.

use std::path::{Path, PathBuf};
use std::process::Command;
use std::sync::atomic::{AtomicI32, Ordering};
use std::sync::Barrier;
use std::time::{Duration, Instant};

fn tools() -> PathBuf {
    let prefix = std::env::var("SNAPPY_FFMPEG_PREFIX")
        .map(PathBuf::from)
        .unwrap_or_else(|_| {
            let os = if cfg!(target_os = "macos") {
                "darwin"
            } else {
                std::env::consts::OS
            };
            Path::new(env!("CARGO_MANIFEST_DIR")).join(format!(
                "../../third_party/build/{}-{os}/prefix",
                std::env::consts::ARCH
            ))
        });
    prefix.join("bin")
}

fn ffmpeg(args: &[&str]) -> Vec<u8> {
    let out = Command::new(tools().join("ffmpeg"))
        .args(["-nostdin", "-hide_banner", "-loglevel", "error", "-y"])
        .args(args)
        .output()
        .unwrap();
    assert!(
        out.status.success(),
        "ffmpeg {args:?}: {}",
        String::from_utf8_lossy(&out.stderr)
    );
    out.stdout
}

fn temp_dir() -> PathBuf {
    let dir = std::env::temp_dir().join(format!("snappy-decode-{}", std::process::id()));
    std::fs::create_dir_all(&dir).unwrap();
    dir
}

/// The CLI's decode as 24-bit little-endian PCM, one Vec per channel, scaled to [-1, 1).
fn reference(path: &Path, channels: usize) -> Vec<Vec<f64>> {
    let wav = ffmpeg(&["-i", path.to_str().unwrap(), "-f", "wav", "-c:a", "pcm_s24le", "-"]);
    let data = wav.windows(4).position(|w| w == b"data").unwrap() + 8;
    let samples: Vec<f64> = wav[data..]
        .as_chunks::<3>()
        .0
        .iter()
        .map(|[a, b, c]| f64::from(i32::from_le_bytes([0, *a, *b, *c]) >> 8) / f64::from(1 << 23))
        .collect();
    (0..channels)
        .map(|c| samples.iter().skip(c).step_by(channels).copied().collect())
        .collect()
}

#[test]
fn decoded_samples_equal_the_ffmpeg_cli() {
    let dir = temp_dir();
    let ogg = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../../tests/e2e/fixtures/audio/forvo_Vertrag.ogg");
    let source = "sine=frequency=330:duration=1.3:sample_rate=44100";
    let cases: Vec<(PathBuf, usize, u32)> = vec![
        (ogg, 2, 0),
        (dir.join("stereo.m4a"), 2, 44100),
        (dir.join("stereo.opus"), 2, 48000),
        (dir.join("mono.webm"), 1, 44100),
        (dir.join("s16.wav"), 1, 22050),
    ];
    let encode = |out: &Path, args: &[&str]| {
        let mut all = vec!["-f", "lavfi", "-i", source];
        all.extend_from_slice(args);
        all.push(out.to_str().unwrap());
        ffmpeg(&all);
    };
    encode(&cases[1].0, &["-ac", "2", "-c:a", "aac", "-b:a", "96k"]);
    encode(&cases[2].0, &["-ac", "2", "-c:a", "libopus"]);
    encode(&cases[3].0, &["-ac", "1", "-c:a", "libvorbis"]);
    encode(&cases[4].0, &["-ac", "1", "-ar", "22050", "-c:a", "pcm_s16le"]);
    for (path, channels, rate) in &cases {
        let pcm = snappy_media::decode(path, &AtomicI32::new(0)).unwrap();
        assert_eq!(pcm.channels.len(), *channels, "{}", path.display());
        if *rate > 0 {
            assert_eq!(pcm.sample_rate, *rate, "{}", path.display());
        }
        let want = reference(path, *channels);
        assert!(want[0].len() > 10_000, "{}", path.display());
        for (c, (got, want)) in pcm.channels.iter().zip(&want).enumerate() {
            assert_eq!(got.len(), want.len(), "{} channel {c}: frames", path.display());
            let step = 1.0 / f64::from(1 << 23);
            let tolerance = if path.extension().unwrap() == "wav" { 0.0 } else { step };
            let worst = got
                .iter()
                .zip(want)
                .map(|(a, b)| (a.clamp(-1.0, 1.0 - step) - b).abs())
                .fold(0.0, f64::max);
            assert!(worst <= tolerance, "{} channel {c}: off by {worst}", path.display());
        }
    }
    let _ = std::fs::remove_dir_all(&dir);
}

#[test]
fn decode_reports_missing_files_and_cancellation() {
    let missing = snappy_media::decode(Path::new("/nonexistent/a.ogg"), &AtomicI32::new(0));
    assert!(
        matches!(missing, Err(snappy_media::MediaError::Failed(_))),
        "{missing:?}"
    );
    let ogg = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../../tests/e2e/fixtures/audio/forvo_Vertrag.ogg");
    let cancelled = snappy_media::decode(&ogg, &AtomicI32::new(1));
    assert_eq!(cancelled, Err(snappy_media::MediaError::Cancelled));
}

/// FFmpeg gives up reading the stream's data then and says nothing of it: the clip seemed to have no audio.
#[test]
fn a_clip_that_is_cancelled_while_it_is_opened_is_never_said_to_be_broken() {
    let dir = temp_dir().with_extension("cancelled"); // of its own: the other test removes its folder
    std::fs::create_dir_all(&dir).unwrap();
    let mp3 = dir.join("clip.mp3");
    let tone = "sine=frequency=300:duration=3";
    ffmpeg(&["-f", "lavfi", "-i", tone, "-c:a", "libmp3lame", mp3.to_str().unwrap()]);
    let mut cancelled = 0;
    for turn in 0..600 {
        let cancel = AtomicI32::new(0);
        let start = Barrier::new(2);
        let decoded = std::thread::scope(|threads| {
            threads.spawn(|| {
                start.wait();
                let begun = Instant::now();
                while begun.elapsed() < Duration::from_micros(turn * 5) {
                    std::hint::spin_loop();
                }
                cancel.store(1, Ordering::SeqCst);
            });
            start.wait();
            snappy_media::decode(&mp3, &cancel)
        });
        match decoded {
            Ok(_) => {}
            Err(snappy_media::MediaError::Cancelled) => cancelled += 1,
            Err(broken) => panic!("cancelled after {} us: {broken}", turn * 5),
        }
    }
    assert!(cancelled > 0);
    std::fs::remove_dir_all(&dir).unwrap();
}

/// A sine at 1/8 of full scale (the filter's own) has -21.07 dB; only its loudest 400 ms count, and of stereo the mean.
#[test]
fn the_loudest_moment_is_measured() {
    let dir = temp_dir().join("loudest"); // its own: the tests run at once
    std::fs::create_dir_all(&dir).unwrap();
    let tone = "sine=frequency=500:duration=3:sample_rate=48000";
    let measure = |name: &str, filter: &str| {
        let path = dir.join(name);
        ffmpeg(&["-f", "lavfi", "-i", tone, "-af", filter, path.to_str().unwrap()]);
        snappy_media::loudest_db(&path, &AtomicI32::new(0)).unwrap()
    };
    for (name, filter, expected) in [
        ("loudest-all.wav", "anull", -21.07),
        ("loudest-start.flac", "volume=0.01:enable='gte(t,0.5)'", -21.07),
        ("loudest-short.wav", "atrim=0:0.2", -24.08),
        ("loudest-loud.flac", "volume=4", -9.03),
    ] {
        let db = measure(name, filter);
        assert!((db - expected).abs() < 0.3, "{name}: {db}");
    }
    assert!(measure("loudest-none.wav", "volume=0") < -100.0);

    // 16-bit stereo, a square wave of 1/4 of full scale on the left: the mean of both.
    let samples = (0..8000).flat_map(|n| [if n % 40 < 20 { 8192_i16 } else { -8192 }, 0]);
    let mut file = b"RIFF\0\0\0\0WAVEfmt \x10\0\0\0\x01\0\x02\0".to_vec();
    file.extend([8000_u32, 32000, 0x0010_0004].into_iter().flat_map(u32::to_le_bytes));
    file.extend(b"data\0\x7d\0\0");
    file.extend(samples.flat_map(i16::to_le_bytes));
    let wav = dir.join("loudest-left.wav");
    std::fs::write(&wav, file).unwrap();
    let db = snappy_media::loudest_db(&wav, &AtomicI32::new(0)).unwrap();
    assert!((db + 15.05).abs() < 0.1, "{db}");
    std::fs::remove_dir_all(dir).ok();
}
