//! De-reverb (SPEC C81): WPE, DeepFilterNet3 (Denoise's Standard without its after-filter), or one after the other. The
//! voice stays as loud as before (SPEC C83), unless the setting is off.

use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicI32, Ordering};

use snappy_neural::DeepFilter;
use snappy_ops::dereverb::dereverb;
use snappy_ops::SourceMeta;
use snappy_protocol::{DereverbMethod, ErrorCode, Lane, RenderParams};

use crate::declick::{encode_samples, Repaired};
use crate::denoise::{prepare, voice_gain, Models};
use crate::jobs::Failure;
use crate::loudness::float_wav;

/// The sound between the two methods, removed when the job ends in any way.
struct Between(PathBuf);

impl Drop for Between {
    fn drop(&mut self) {
        let _ = std::fs::remove_file(&self.0);
    }
}

/// The filter's sound ends this much too early; silence behind the clip is lost in its place.
const LATE: usize = DeepFilter::SAMPLE_RATE as usize * 30 / 1000;

/// How much louder the result has to be for its voice to be as loud as in the source: what both share is the voice,
/// without its echo (as in Denoise, SPEC C82).
fn missing_gain(before: &[Vec<f64>], after: &[Vec<f64>]) -> f64 {
    let (mut shared, mut power, mut peak) = (0.0, 0.0, 0.0f64);
    for (before, after) in before.iter().flatten().zip(after.iter().flatten()) {
        shared += before * after;
        power += after * after;
        peak = peak.max(after.abs());
    }
    voice_gain(shared, power, peak)
}

pub(crate) fn without_echo(
    p: &RenderParams,
    (method, keep_loudness): (DereverbMethod, bool),
    source: &SourceMeta,
    lane: Lane,
    models: &Models,
    cancel: &AtomicI32,
    announce: &dyn Fn(&[String]),
) -> Result<Repaired, Failure> {
    let clip = snappy_media::decode(Path::new(&p.source), cancel)?;
    if !(1..=2).contains(&clip.channels.len()) || !(8000..=192_000).contains(&clip.sample_rate) {
        return Err(Failure::audio(
            "De-reverb requires mono or stereo audio between 8 and 192 kHz.",
        ));
    }
    let (mut samples, mut rate) = (clip.channels, clip.sample_rate);
    let mut before = if keep_loudness { samples.clone() } else { Vec::new() };
    if method != DereverbMethod::DeepFilter {
        // Several files at once are enough in the background.
        let threads = match lane {
            Lane::Interactive => std::thread::available_parallelism().map_or(1, |n| n.get().min(4)),
            Lane::Background => 1,
        };
        let stop = || cancel.load(Ordering::SeqCst) != 0;
        samples =
            dereverb(&samples, rate, threads, &stop).ok_or_else(|| Failure::new(ErrorCode::Cancelled, "cancelled"))?;
    }
    if method != DereverbMethod::Wpe {
        let named = |name: &str| Path::new(&p.output_dir).join(format!("{}_{name}.wav", p.output_stem));
        let between = Between(named("echo"));
        std::fs::write(&between.0, float_wav(rate, &samples))
            .map_err(|error| Failure::audio(format!("Could not write the audio: {error}")))?;
        drop(samples);
        rate = DeepFilter::SAMPLE_RATE;
        let mut noisy = prepare(&between.0, &named("noisy"), (rate, 1), cancel)?;
        if keep_loudness {
            // The source in the filter's form, and not what WPE has left of it.
            let as_noisy = |samples: &[i16]| vec![samples.iter().map(|s| f64::from(*s) / 32_768.0).collect()];
            before = if method == DereverbMethod::Both {
                as_noisy(&prepare(Path::new(&p.source), &named("noisy"), (rate, 1), cancel)?)
            } else {
                as_noisy(&noisy)
            };
        }
        let length = noisy.len();
        noisy.resize(length + LATE, 0);
        let (model, releases) = models.take_deep_filter(false)?;
        let mut clean = Vec::with_capacity(noisy.len());
        let result = model.clean(&noisy, cancel, &mut |piece| {
            clean.extend(piece.iter().map(|s| f64::from(*s) / 32_768.0));
        });
        models.put_back_deep_filter(false, model, releases);
        result?;
        clean.resize(length, 0.0);
        samples = vec![clean];
    }
    if keep_loudness {
        let gain = missing_gain(&before, &samples);
        if gain > 1.0 {
            samples.iter_mut().flatten().for_each(|s| *s *= gain);
        }
    }
    encode_samples(p, source, "dereverb.wav", rate, samples, cancel, announce)
}
