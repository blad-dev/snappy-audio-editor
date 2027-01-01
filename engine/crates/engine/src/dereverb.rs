//! De-reverb (SPEC C81): WPE, DeepFilterNet3 (Denoise's Standard without its after-filter), or one after the other. The
//! voice is as loud as before, so that the two can be compared.

use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicI32, Ordering};

use snappy_neural::DeepFilter;
use snappy_ops::dereverb::dereverb;
use snappy_ops::loudness::{from_db, loudness, peak};
use snappy_ops::SourceMeta;
use snappy_protocol::{DereverbMethod, ErrorCode, Lane, RenderParams};

use crate::declick::{encode_samples, Repaired};
use crate::denoise::{prepare, Models};
use crate::jobs::Failure;
use crate::loudness::float_wav;

/// The sound between the two methods, removed when the job ends in any way.
struct Between(PathBuf);

impl Drop for Between {
    fn drop(&mut self) {
        let _ = std::fs::remove_file(&self.0);
    }
}

/// DeepFilterNet3 makes a voice in a strong echo up to 13 dB quieter; where it leaves next to nothing, that is not
/// made loud.
const MOST_GAIN_DB: f64 = 15.0;
const PEAK: f64 = 0.97;
/// The filter's sound ends this much too early; silence behind the clip is lost in its place.
const LATE: usize = DeepFilter::SAMPLE_RATE as usize * 30 / 1000;

pub(crate) fn without_echo(
    p: &RenderParams,
    method: DereverbMethod,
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
    let before = loudness(&clip.channels, clip.sample_rate);
    let (mut samples, mut rate) = (clip.channels, clip.sample_rate);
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
    if let (Some(before), Some(after)) = (before, loudness(&samples, rate)) {
        let gain = from_db((before - after).clamp(0.0, MOST_GAIN_DB)).min(PEAK / peak(&samples));
        if gain > 1.0 {
            samples.iter_mut().flatten().for_each(|s| *s *= gain);
        }
    }
    encode_samples(p, source, "dereverb.wav", rate, samples, cancel, announce)
}
