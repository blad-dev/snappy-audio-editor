//! Bandit v2's speech stem, the Dialogue of Anki Audio Quick Editor 2.0, with that version's processing around it: the
//! clip in windows of 8 s that share a second. The model is not in the engine: 81 MB that few need.

use std::f32::consts::TAU;
use std::ops::Range;
use std::sync::atomic::{AtomicBool, AtomicI32, Ordering};
use std::sync::{Arc, Mutex};
use std::time::Duration;

use realfft::num_complex::Complex;
use realfft::{ComplexToReal, RealFftPlanner, RealToComplex};

use crate::onnx::{Run, Session};
use crate::{NeuralError, Silero, SileroSettings};

const WINDOW: usize = 2048;
const HOP: usize = 512;
const BINS: usize = WINDOW / 2 + 1;
/// What the model hears at once, and how much of it the next stretch hears, too.
const STRETCH: usize = 8 * 48_000;
const SHARED: usize = 48_000;
/// What is left is no speech if it is quieter than this, or by this much quieter than the clip, as in the original.
const LEAST_DBFS: f64 = -70.0;
const MOST_DROP_DB: f64 = 35.0;
/// With a strong echo the model takes the voice for noise. Of 21 sounds, 0 to 18 % of the speech was left in those whose
/// voice was gone, and 79 to 100 % in the others, music included (2027-01-01).
const LEAST_SPEECH_KEPT: f64 = 0.4;
/// Less speech than this tells nothing.
const SPEECH_TO_JUDGE: usize = Silero::SAMPLE_RATE as usize / 2;
const FOR_JUDGING: SileroSettings = SileroSettings {
    threshold: 0.5,
    min_silence_seconds: 0.1,
    min_speech_seconds: 0.1,
};
const CANCEL_POLL: Duration = Duration::from_millis(5);

/// The loaded model, for any number of clips.
pub struct Dialogue {
    model: Session,
    /// One stretch at a time: it takes 500 MB and all the threads.
    turn: Mutex<()>,
    forward: Arc<dyn RealToComplex<f32>>,
    inverse: Arc<dyn ComplexToReal<f32>>,
    window: Vec<f32>,
    /// The square root of the sum of the window's squares, by which the model wants its spectra divided.
    scale: f32,
}

impl Dialogue {
    pub const SAMPLE_RATE: u32 = 48_000;

    /// `model`: the file `bandit_v2_speech.onnx`.
    pub fn load(model: &[u8], threads: i32) -> Result<Self, NeuralError> {
        let mut planner = RealFftPlanner::new();
        let turn = |i: usize| TAU * i as f32 / WINDOW as f32;
        let window: Vec<f32> = (0..WINDOW).map(|i| 0.5 - 0.5 * turn(i).cos()).collect();
        Ok(Self {
            model: Session::load(model, [c"spec", c"speech"], threads)?,
            turn: Mutex::new(()),
            forward: planner.plan_fft_forward(WINDOW),
            inverse: planner.plan_fft_inverse(WINDOW),
            scale: window.iter().map(|w| w * w).sum::<f32>().sqrt(),
            window,
        })
    }

    /// Gives `sink` the speech of a clip (48 kHz, one channel) stretch by stretch, as long as the clip. Heeds `cancel`
    /// within a few milliseconds.
    pub fn extract(
        &self,
        samples: &[i16],
        cancel: &AtomicI32,
        sink: &mut dyn FnMut(&[i16]),
    ) -> Result<(), NeuralError> {
        let mut shared: Vec<f32> = Vec::new();
        let mut left = 0.0;
        let mut heard = Thirds::default();
        let mut start = 0;
        while start < samples.len() {
            let stretch = &samples[start..samples.len().min(start + STRETCH)];
            let mut speech = self.stretch(stretch, cancel)?;
            for (i, (new, old)) in speech.iter_mut().zip(&shared).enumerate() {
                let share = i as f32 / (SHARED - 1) as f32;
                *new = *new * share + old * (1.0 - share);
            }
            let last = start + stretch.len() == samples.len();
            shared = speech.split_off(speech.len() - if last { 0 } else { SHARED });
            let piece: Vec<i16> = speech.iter().map(|s| (s * 32767.0).round() as i16).collect();
            left += energy(&piece);
            heard.add(&piece);
            sink(&piece);
            if last {
                break;
            }
            start += STRETCH - SHARED;
        }
        let dbfs = |energy: f64| 10.0 * (energy / samples.len().max(1) as f64 / 32768f64.powi(2)).log10();
        if dbfs(left) <= LEAST_DBFS.max(dbfs(energy(samples)) - MOST_DROP_DB) {
            return Err(NeuralError::NoSpeech);
        }
        let mut before = Thirds::default();
        before.add(samples);
        let mut silero = Silero::load(FOR_JUDGING)?;
        let speech = silero.speech(&before.made, cancel)?;
        let total: usize = speech.iter().map(ExactSizeIterator::len).sum();
        if total < SPEECH_TO_JUDGE {
            return Ok(());
        }
        let still = silero.speech(&heard.made, cancel)?;
        let shared = |a: &Range<usize>, b: &Range<usize>| a.end.min(b.end).saturating_sub(a.start.max(b.start));
        let kept: usize = speech
            .iter()
            .flat_map(|a| still.iter().map(move |b| shared(a, b)))
            .sum();
        if (kept as f64) < LEAST_SPEECH_KEPT * total as f64 {
            return Err(NeuralError::VoiceLost);
        }
        Ok(())
    }

    fn stretch(&self, samples: &[i16], cancel: &AtomicI32) -> Result<Vec<f32>, NeuralError> {
        // The sound goes on mirrored before and after the stretch.
        let (last, round) = (samples.len() - 1, 2 * samples.len().max(2) - 2);
        let sample = |at: usize| {
            let at = (at + round * WINDOW - WINDOW / 2) % round;
            f32::from(samples[at.min(round - at).min(last)]) / 32768.0
        };
        let frames = 1 + samples.len() / HOP;
        let mut frame = vec![0.0; WINDOW];
        let mut spectrum = self.forward.make_output_vec();
        let mut mixed = vec![0.0; frames * BINS * 2];
        for (index, row) in mixed.as_chunks_mut::<{ BINS * 2 }>().0.iter_mut().enumerate() {
            for (i, (value, weight)) in frame.iter_mut().zip(&self.window).enumerate() {
                *value = sample(index * HOP + i) * weight;
            }
            let done = self.forward.process(&mut frame, &mut spectrum);
            done.expect("the plan's lengths");
            for (pair, bin) in row.as_chunks_mut::<2>().0.iter_mut().zip(&spectrum) {
                *pair = [bin.re / self.scale, bin.im / self.scale];
            }
        }
        let speech = self.run(&mixed, frames, cancel)?;
        let mut sum = vec![0.0; samples.len() + 2 * WINDOW];
        let mut weights = vec![0.0; sum.len()];
        for index in 0..frames {
            for (bin, value) in spectrum.iter_mut().enumerate() {
                let at = 2 * (bin * frames + index); // the model's output has the frames of a bin side by side
                *value = Complex::new(speech[at], speech[at + 1]) * self.scale;
            }
            (spectrum[0].im, spectrum[BINS - 1].im) = (0.0, 0.0);
            let done = self.inverse.process(&mut spectrum, &mut frame);
            done.expect("the plan's lengths");
            let (sum, weights) = (&mut sum[index * HOP..], &mut weights[index * HOP..]);
            for (((sum, total), value), weight) in sum.iter_mut().zip(weights).zip(&frame).zip(&self.window) {
                *sum += value / WINDOW as f32 * weight;
                *total += weight * weight;
            }
        }
        let whole = sum.iter().zip(&weights).skip(WINDOW / 2).take(samples.len());
        Ok(whole.map(|(sum, weight)| (sum / weight).clamp(-1.0, 1.0)).collect())
    }

    fn run(&self, mixed: &[f32], frames: usize, cancel: &AtomicI32) -> Result<Vec<f32>, NeuralError> {
        let _turn = self.turn.lock().unwrap();
        let run = Run::new()?;
        let mut speech = vec![0.0; mixed.len()];
        let [frames, bins] = [frames as i64, BINS as i64];
        let (caller, working) = (std::thread::current(), AtomicBool::new(true));
        let ran = std::thread::scope(|scope| {
            let model = scope.spawn(|| {
                let shapes = [&[1, frames, bins, 2], &[1, bins, frames, 2]];
                let ran = self.model.run(&run, mixed, &mut speech, shapes);
                working.store(false, Ordering::SeqCst);
                caller.unpark();
                ran
            });
            while working.load(Ordering::SeqCst) {
                if cancel.load(Ordering::Relaxed) != 0 {
                    run.stop();
                    break;
                }
                std::thread::park_timeout(CANCEL_POLL);
            }
            model.join().expect("model thread")
        });
        if cancel.load(Ordering::Relaxed) != 0 {
            return Err(NeuralError::Cancelled);
        }
        if !ran {
            return Err(NeuralError::Failed("Dialogue extraction failed.".to_owned()));
        }
        Ok(speech)
    }
}

/// A third of the samples, each the mean of three: 48 kHz as Silero wants it, good enough to find speech.
#[derive(Default)]
struct Thirds {
    made: Vec<i16>,
    sum: i32,
    count: i32,
}

impl Thirds {
    fn add(&mut self, samples: &[i16]) {
        for sample in samples {
            self.sum += i32::from(*sample);
            self.count += 1;
            if self.count == 3 {
                self.made.push((self.sum / 3) as i16);
                (self.sum, self.count) = (0, 0);
            }
        }
    }
}

fn energy(samples: &[i16]) -> f64 {
    samples.iter().map(|s| f64::from(*s).powi(2)).sum()
}
