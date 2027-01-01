//! Mouth De-click (original: `audio_declick.py`): the clip without the clicks of lips and tongue, as long as before.

use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicI32, Ordering};

use snappy_ops::declick::{declick, Algorithm, Declick};
use snappy_ops::{resolve_output_policy, SourceMeta};
use snappy_protocol::{DeclickAlgorithm, ErrorCode, RenderParams};

use crate::denoise::{argv, text};
use crate::jobs::{encode, Failure};
use crate::loudness::float_wav;

pub(crate) struct Repaired {
    pub(crate) output: PathBuf,
    pub(crate) format: String,
    pub(crate) command: Vec<String>,
}

pub(crate) fn settings(
    algorithm: DeclickAlgorithm,
    sensitivity: f64,
    strength: f64,
    max_click_ms: f64,
) -> Result<Declick, Failure> {
    let percent = 0.0..=100.0;
    if !percent.contains(&sensitivity) || !percent.contains(&strength) || !(0.1..=5.0).contains(&max_click_ms) {
        return Err(Failure::new(
            ErrorCode::Protocol,
            "a number of declick is out of its range",
        ));
    }
    let algorithm = match algorithm {
        DeclickAlgorithm::Speech => Algorithm::Speech,
        DeclickAlgorithm::Decrackle => Algorithm::Decrackle,
        DeclickAlgorithm::Declicker => Algorithm::Declicker,
    };
    Ok(Declick {
        algorithm,
        sensitivity,
        strength,
        max_click_ms,
    })
}

pub(crate) fn without_clicks(
    p: &RenderParams,
    settings: &Declick,
    always: bool,
    source: &SourceMeta,
    cancel: &AtomicI32,
    announce: &dyn Fn(&[String]),
) -> Result<Repaired, Failure> {
    let clip = snappy_media::decode(Path::new(&p.source), cancel)?;
    if !(1..=2).contains(&clip.channels.len()) || !(8000..=192_000).contains(&clip.sample_rate) {
        return Err(Failure::audio(
            "Mouth De-click requires mono or stereo audio between 8 and 192 kHz.",
        ));
    }
    let stop = || cancel.load(Ordering::SeqCst) != 0;
    let samples = declick(&clip.channels, clip.sample_rate, settings, &stop)
        .ok_or_else(|| Failure::new(ErrorCode::Cancelled, "cancelled"))?;
    if !always && samples == clip.channels {
        return Err(Failure::unchanged("No mouth clicks were found in this audio."));
    }
    drop(clip.channels);
    encode_samples(p, source, "declick.wav", clip.sample_rate, samples, cancel, announce)
}

/// Writes the samples as the render's output, in the source's format; `made` is the name ffmpeg's command gives them.
pub(crate) fn encode_samples(
    p: &RenderParams,
    source: &SourceMeta,
    made: &str,
    sample_rate: u32,
    samples: Vec<Vec<f64>>,
    cancel: &AtomicI32,
    announce: &dyn Fn(&[String]),
) -> Result<Repaired, Failure> {
    let policy = resolve_output_policy(p.format, source);
    let output = Path::new(&p.output_dir).join(format!("{}{}", p.output_stem, policy.extension));
    let made = Path::new(&p.output_dir).join(made);
    let mut command = argv(&["ffmpeg", "-y", "-i", &text(&made), "-vn"]);
    command.extend(policy.codec_args.iter().cloned());
    command.push(text(&output));
    announce(&command);
    let bytes = float_wav(sample_rate, &samples);
    drop(samples);
    let mut rest = bytes.as_slice();
    let mut read = |buf: &mut [u8]| {
        let count = buf.len().min(rest.len());
        buf[..count].copy_from_slice(&rest[..count]);
        rest = &rest[count..];
        Some(count)
    };
    encode(&made, Some(&mut read), &output, "anull", &policy, cancel)?;
    Ok(Repaired {
        output,
        format: policy.format,
        command,
    })
}
