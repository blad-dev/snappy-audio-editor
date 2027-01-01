//! Echo taken out of speech by WPE, "weighted prediction error" (Nakatani et al. 2010): what can be told from the
//! sound a little earlier is echo. Each band of the spectrum and each channel stands for itself.

use std::sync::atomic::{AtomicBool, AtomicUsize, Ordering};
use std::sync::Mutex;

use realfft::num_complex::Complex64;
use realfft::RealFftPlanner;

/// How many earlier frames foretell the echo, and how far back the nearest of them is: the voice itself, which goes on
/// for some frames, must not count as its own echo.
const TAPS: usize = 10;
const DELAY: usize = 3;
const ROUNDS: usize = 3;
const WINDOW_S: f64 = 0.032;
/// A long sound is cleaned in pieces of at most this, or the memory would grow with it: 1.5 MB for each second at
/// 48 kHz. Each piece fades into the next.
const PIECE_S: usize = 60;
const FADE_S: usize = 1;

/// `channels` with less echo, each as long as before; None once `stop` says so. `threads` work at once.
pub fn dereverb(
    channels: &[Vec<f64>],
    sample_rate: u32,
    threads: usize,
    stop: &(dyn Fn() -> bool + Sync),
) -> Option<Vec<Vec<f64>>> {
    channels
        .iter()
        .map(|samples| channel(samples, sample_rate, threads, stop))
        .collect()
}

fn channel(samples: &[f64], sample_rate: u32, threads: usize, stop: &(dyn Fn() -> bool + Sync)) -> Option<Vec<f64>> {
    let (longest, fade) = (PIECE_S * sample_rate as usize, FADE_S * sample_rate as usize);
    if samples.len() <= longest {
        return piece(samples, sample_rate, threads, stop);
    }
    // All of about the same length, so that the last is long enough to learn its echo from.
    let pieces = (samples.len() - fade).div_ceil(longest - fade);
    let step = (samples.len() - fade).div_ceil(pieces);
    let mut whole: Vec<f64> = Vec::with_capacity(samples.len());
    for start in (0..pieces).map(|n| n * step) {
        let end = (start + step + fade).min(samples.len());
        let clean = piece(&samples[start..end], sample_rate, threads, stop)?;
        let shared = whole.len() - start;
        for (n, (old, new)) in whole[start..].iter_mut().zip(&clean).enumerate() {
            *old += (new - *old) * (n as f64 + 0.5) / shared as f64;
        }
        whole.extend_from_slice(&clean[shared..]);
    }
    Some(whole)
}

fn piece(samples: &[f64], sample_rate: u32, threads: usize, stop: &(dyn Fn() -> bool + Sync)) -> Option<Vec<f64>> {
    let size = (f64::from(sample_rate) * WINDOW_S) as usize / 4 * 4;
    let hop = size / 4;
    let window: Vec<f64> = (0..size)
        .map(|n| 0.5 - 0.5 * (std::f64::consts::TAU * n as f64 / size as f64).cos())
        .collect();
    let mut planner = RealFftPlanner::<f64>::new();
    let (forward, inverse) = (planner.plan_fft_forward(size), planner.plan_fft_inverse(size));
    // A window of silence on both sides, so that each sample is in four frames.
    let at = |index: usize| {
        index
            .checked_sub(size)
            .and_then(|n| samples.get(n))
            .copied()
            .unwrap_or(0.0)
    };
    let frames = 1 + (samples.len() + size + hop) / hop;
    let bands = size / 2 + 1;

    // Band after band, as WPE goes through them.
    let mut spectrum = vec![Complex64::ZERO; bands * frames];
    let (mut time, mut bins) = (forward.make_input_vec(), forward.make_output_vec());
    for frame in 0..frames {
        for (n, sample) in time.iter_mut().enumerate() {
            *sample = at(frame * hop + n) * window[n];
        }
        forward.process(&mut time, &mut bins).expect("sizes fit");
        for (band, bin) in bins.iter().enumerate() {
            spectrum[band * frames + frame] = *bin;
        }
        if frame % 256 == 0 && stop() {
            return None;
        }
    }

    let (next, stopped) = (AtomicUsize::new(0), AtomicBool::new(false));
    let waiting: Vec<Mutex<&mut [Complex64]>> = spectrum.chunks_mut(frames).map(Mutex::new).collect();
    std::thread::scope(|scope| {
        for _ in 0..threads.max(1) {
            scope.spawn(|| {
                let mut work = Work::new(frames);
                while let Some(band) = waiting.get(next.fetch_add(1, Ordering::Relaxed)) {
                    if stopped.load(Ordering::Relaxed) || stop() {
                        stopped.store(true, Ordering::Relaxed);
                        return;
                    }
                    work.clean(&mut band.lock().unwrap());
                }
            });
        }
    });
    drop(waiting);
    if stopped.into_inner() {
        return None;
    }

    let mut sound = vec![0.0; size + hop * (frames - 1)];
    let mut weight = vec![0.0; sound.len()];
    for frame in 0..frames {
        for (band, bin) in bins.iter_mut().enumerate() {
            *bin = spectrum[band * frames + frame];
        }
        // These two have no phase.
        bins[0].im = 0.0;
        bins[bands - 1].im = 0.0;
        inverse.process(&mut bins, &mut time).expect("sizes fit");
        for n in 0..size {
            sound[frame * hop + n] += time[n] * window[n] / size as f64;
            weight[frame * hop + n] += window[n] * window[n];
        }
    }
    let clean = sound[size..].iter().zip(&weight[size..]).take(samples.len());
    Some(clean.map(|(s, w)| s / w.max(1e-8)).collect())
}

type Matrix = [[Complex64; TAPS]; TAPS];

/// What one band needs, kept for the next.
struct Work {
    clean: Vec<Complex64>,
    power: Vec<f64>,
}

impl Work {
    fn new(frames: usize) -> Self {
        Self {
            clean: vec![Complex64::ZERO; frames],
            power: vec![0.0; frames],
        }
    }

    fn clean(&mut self, band: &mut [Complex64]) {
        let frames = band.len();
        self.clean.copy_from_slice(band);
        for _ in 0..ROUNDS {
            let power = |frame: usize| self.clean.get(frame).map_or(0.0, |c| c.norm_sqr());
            for frame in 0..frames {
                let before = if frame == 0 { 0.0 } else { power(frame - 1) };
                self.power[frame] = (before + power(frame) + power(frame + 1)) / 3.0;
            }
            let least = 1e-10 * self.power.iter().copied().fold(1e-20, f64::max) + 1e-20;
            // How the earlier frames go with each other, and with the sound now; loud frames say less about the echo.
            let mut matrix: Matrix = [[Complex64::ZERO; TAPS]; TAPS];
            let mut goal = [Complex64::ZERO; TAPS];
            for frame in DELAY..frames {
                let weight = 1.0 / self.power[frame].max(least);
                let past = &band[(frame + 1 - DELAY).saturating_sub(TAPS)..=frame - DELAY];
                let now = band[frame].conj();
                for (row, earlier) in past.iter().rev().enumerate() {
                    let weighted = earlier * weight;
                    goal[row] += weighted * now;
                    for (cell, other) in matrix[row][..=row].iter_mut().zip(past.iter().rev()) {
                        *cell += weighted * other.conj();
                    }
                }
            }
            let mean = (0..TAPS).map(|n| matrix[n][n].re).sum::<f64>() / TAPS as f64;
            for (n, row) in matrix.iter_mut().enumerate() {
                row[n] += 1e-10 * mean + 1e-20;
            }
            let Some(echo) = solved(&mut matrix, goal) else { return };
            for frame in 0..frames {
                let past = (frame + 1).saturating_sub(DELAY);
                let past = &band[past.saturating_sub(TAPS)..past];
                let told: Complex64 = past
                    .iter()
                    .rev()
                    .zip(&echo)
                    .map(|(earlier, g)| g.conj() * earlier)
                    .sum();
                self.clean[frame] = band[frame] - told;
            }
        }
        band.copy_from_slice(&self.clean);
    }
}

/// x in `matrix` x = `goal`, by Cholesky's way; only the matrix's lower half is read. None when it has no answer.
fn solved(matrix: &mut Matrix, mut goal: [Complex64; TAPS]) -> Option<[Complex64; TAPS]> {
    for column in 0..TAPS {
        for row in column..TAPS {
            let known: Complex64 = (0..column).map(|n| matrix[row][n] * matrix[column][n].conj()).sum();
            let left = matrix[row][column] - known;
            if row > column {
                matrix[row][column] = left / matrix[column][column].re;
            } else if left.re > 0.0 && left.re.is_finite() {
                matrix[row][column] = Complex64::new(left.re.sqrt(), 0.0);
            } else {
                return None;
            }
        }
    }
    for row in 0..TAPS {
        let known: Complex64 = (0..row).map(|n| matrix[row][n] * goal[n]).sum();
        goal[row] = (goal[row] - known) / matrix[row][row].re;
    }
    for row in (0..TAPS).rev() {
        let known: Complex64 = (row + 1..TAPS).map(|n| matrix[n][row].conj() * goal[n]).sum();
        goal[row] = (goal[row] - known) / matrix[row][row].re;
    }
    Some(goal)
}
