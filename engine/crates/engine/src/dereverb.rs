//! De-reverb (SPEC C80): WPE, DeepFilterNet3 (the same as Denoise, Standard), or one after the other.

use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicI32, Ordering};

use snappy_ops::dereverb::dereverb;
use snappy_ops::SourceMeta;
use snappy_protocol::{DenoiseAlgorithm, DereverbMethod, ErrorCode, Lane, RenderParams};

use crate::declick::{encode_samples, Repaired};
use crate::denoise::{denoise, text, Models, Tool};
use crate::jobs::Failure;
use crate::loudness::float_wav;

/// The sound between the two methods, removed when the job ends in any way.
struct Between(PathBuf);

impl Drop for Between {
    fn drop(&mut self) {
        let _ = std::fs::remove_file(&self.0);
    }
}

pub(crate) fn without_echo(
    p: &RenderParams,
    method: DereverbMethod,
    source: &SourceMeta,
    lane: Lane,
    models: &Models,
    cancel: &AtomicI32,
    announce: &dyn Fn(&[String]),
) -> Result<Repaired, Failure> {
    let filtered = |p: &RenderParams| {
        let tool = Tool {
            algorithm: DenoiseAlgorithm::Standard,
            post_filter: false,
            limit_db: 0.0, // not Standard's
            model_file: None,
            on_part: &|_| (),
        };
        denoise(p, source, tool, lane, models, cancel, announce).map(|made| Repaired {
            output: made.output,
            format: made.format,
            command: made.command,
        })
    };
    if method == DereverbMethod::DeepFilter {
        return filtered(p);
    }
    let clip = snappy_media::decode(Path::new(&p.source), cancel)?;
    if !(1..=2).contains(&clip.channels.len()) || !(8000..=192_000).contains(&clip.sample_rate) {
        return Err(Failure::audio(
            "De-reverb requires mono or stereo audio between 8 and 192 kHz.",
        ));
    }
    // Several files at once are enough in the background.
    let threads = match lane {
        Lane::Interactive => std::thread::available_parallelism().map_or(1, |n| n.get().min(4)),
        Lane::Background => 1,
    };
    let stop = || cancel.load(Ordering::SeqCst) != 0;
    let samples = dereverb(&clip.channels, clip.sample_rate, threads, &stop)
        .ok_or_else(|| Failure::new(ErrorCode::Cancelled, "cancelled"))?;
    drop(clip.channels);
    if method == DereverbMethod::Wpe {
        return encode_samples(p, source, "wpe.wav", clip.sample_rate, samples, cancel, announce);
    }
    let between = Between(Path::new(&p.output_dir).join(format!("{}_wpe.wav", p.output_stem)));
    std::fs::write(&between.0, float_wav(clip.sample_rate, &samples))
        .map_err(|error| Failure::audio(format!("Could not write the audio: {error}")))?;
    drop(samples);
    filtered(&RenderParams {
        source: text(&between.0),
        ..p.clone()
    })
}
