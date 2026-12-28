//! Mouth De-click: takes the clicks of lips and tongue out of a recording, as the original add-on's three filters do.
//!
//! A port of its `audio_declick*.py`, which are ports of Anti-Chavk Open's SpeechDeclick and of its mixer (MIT, see
//! THIRD_PARTY_NOTICES.md). Silence around the clip takes the place of the live filter's delay of 12 ms. There is
//! exactly one sample out for each one in.

mod filters;
mod spectral;

/// Quarters of a millisecond.
const BEFORE: usize = 48;
const BURST: usize = 20;
const AFTER: usize = 22;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Algorithm {
    Speech,
    Decrackle,
    Declicker,
}

#[derive(Debug, Clone, PartialEq)]
pub struct Declick {
    pub algorithm: Algorithm,
    /// 0 to 100.
    pub sensitivity: f64,
    /// 0 to 100: how much of the repair goes into the result.
    pub strength: f64,
    /// 0.1 to 5.
    pub max_click_ms: f64,
}

/// Whether the job was cancelled.
pub type Stop<'a> = &'a dyn Fn() -> bool;

fn dot(a: &[f64], b: &[f64]) -> f64 {
    a.iter().zip(b).map(|(a, b)| a * b).sum()
}

/// To the nearest whole number, a half to the even one, as Python does it.
fn round(value: f64) -> usize {
    value.round_ties_even() as usize
}

struct Burst {
    first: usize,
    last: usize,
    peak: f64,
}

/// How loud it is around, or None where the click does not stand out.
fn background(peaks: &[f64], index: usize, threshold: f64) -> Option<f64> {
    let before = &peaks[index - BEFORE..index];
    let after = &peaks[index + BURST..index + BURST + AFTER];
    if before.iter().chain(after).any(|peak| 0.4 * peak > threshold) {
        return None;
    }
    let level = (dot(before, before) / BEFORE as f64)
        .max(dot(after, after) / AFTER as f64)
        .sqrt();
    (level <= threshold).then_some(level)
}

/// The bins of one clip, and what a click may be there.
struct Bins {
    width: usize,
    stride: usize,
    limit: f64,
}

impl Bins {
    fn edges(&self, changes: &[f64], start: usize, edge: f64) -> Option<(usize, usize)> {
        let mut first = start - self.width;
        let mut last = start + BURST * self.width - 1;
        while first <= last && changes[first] < edge {
            first += 1;
        }
        while last > first && changes[last] < edge {
            last -= 1;
        }
        // Two samples only measure the slope: they are not part of the click's length.
        let count = (last + 1)
            .checked_sub(first)
            .filter(|&count| count > 0 && count < BURST * self.width)?;
        (count as f64 - 2.0 * self.stride as f64 <= self.limit).then(|| (first - self.stride, last + self.stride))
    }

    fn detect(&self, samples: &[f64], sensitivity: f64) -> Vec<Burst> {
        let Self { width, stride, .. } = *self;
        let floor = 0.0005 + 0.005 * (1.0 - sensitivity).powi(2);
        // How the slope changes, before any repair. Each bin lies as in the live detector, which looks ahead by one
        // stride.
        let mut changes = vec![0.0; stride];
        let bend = |i: usize| (samples[i - stride] - 2.0 * samples[i] + samples[i + stride]).abs();
        changes.extend((stride..samples.len() - stride).map(bend));
        let mut peaks: Vec<f64> = changes[width - stride..]
            .chunks(width)
            .map(|bin| bin.iter().copied().fold(0.0, f64::max))
            .collect();
        let mut found = Vec::new();
        let mut index = BEFORE;
        while index + BURST + AFTER <= peaks.len() {
            let threshold = (peaks[index] - floor) / (8.0 - 5.0 * sensitivity);
            let start = (index + 1) * width - stride;
            let burst = (threshold >= 0.0)
                .then(|| background(&peaks, index, threshold))
                .flatten()
                .and_then(|level| {
                    let peak = peaks[index..index + BURST].iter().copied().fold(0.0, f64::max);
                    let edge = (floor * 0.5).max(1.65 * level).max(0.025 * peak);
                    let (first, last) = self.edges(&changes, start, edge)?;
                    Some((level, Burst { first, last, peak }))
                });
            let Some((level, burst)) = burst else {
                index += 1;
                continue;
            };
            // A click that was repaired must not raise the threshold for the next one.
            let skip = (burst.last as isize - start as isize).div_euclid(width as isize) + 3;
            let next = index + skip.max(1) as usize;
            let end = next.min(peaks.len());
            peaks[index..end].fill(level);
            found.push(burst);
            index = next;
        }
        found
    }
}

/// Goes on from the clean side of a gap, with Burg's predictor of the eighth order.
fn predict(context: &[f64], count: usize) -> Vec<f64> {
    let (mut forward, mut backward) = (context.to_vec(), context.to_vec());
    let mut coefficients = [0.0; 9];
    coefficients[0] = 1.0;
    for order in 1..9 {
        let (left, right) = (&forward[order..], &backward[order - 1..context.len() - 1]);
        let energy = dot(left, left) + dot(right, right);
        if energy < 1e-14 {
            break;
        }
        let reflection = -2.0 * dot(left, right) / (energy * 1.000001);
        for i in (order..context.len()).rev() {
            let (a, b) = (forward[i], backward[i - 1]);
            forward[i] = a + reflection * b;
            backward[i] = b + reflection * a;
        }
        let old = coefficients;
        for i in 1..=order {
            coefficients[i] = old[i] + reflection * old[order - i];
        }
    }
    let limit = context.iter().fold(0.0_f64, |most, sample| most.max(sample.abs()));
    let mut history = context[context.len() - 8..].to_vec();
    for _ in 0..count {
        let newest = history.iter().rev().zip(&coefficients[1..]);
        history.push(-newest.map(|(sample, tap)| sample * tap).sum::<f64>());
    }
    history[8..].iter().map(|sample| sample.clamp(-limit, limit)).collect()
}

fn kernel(width: usize, rate: f64) -> Vec<f64> {
    let radius = 2 * width as isize;
    let cutoff = (3000.0 / rate).min(0.4);
    let tap = |i: isize| {
        let t = std::f64::consts::PI * i as f64;
        let window = 0.5 + 0.5 * (t / radius as f64).cos();
        window
            * if i == 0 {
                2.0 * cutoff
            } else {
                (2.0 * cutoff * t).sin() / t
            }
    };
    let taps: Vec<f64> = (-radius..=radius).map(tap).collect();
    let total: f64 = taps.iter().sum();
    taps.into_iter().map(|tap| tap / total).collect()
}

/// The samples of a click with ``width`` of a fade on both sides, and how much of the repair each gets.
fn fade(burst: &Burst, width: usize) -> impl Iterator<Item = (usize, f64)> {
    let (from, to) = (burst.first - width, burst.last + width);
    (from..=to).map(move |i| (i, width.min(i - from).min(to - i) as f64 / width as f64))
}

fn repair(samples: &mut [f64], burst: &Burst, width: usize, kernel: &[f64]) {
    let Burst { first, last, peak } = *burst;
    let count = last - first + 1;
    let before = &samples[first - 12 * width..first];
    let after = &samples[last + 1..last + 1 + 12 * width];
    if count > width && before.iter().chain(after).any(|sample| sample.abs() > 0.06 * peak) {
        // Under a longer click there is speech: it stays, through a filter that shifts nothing.
        let radius = kernel.len() / 2;
        let repaired: Vec<f64> = fade(burst, width)
            .map(|(i, mix)| samples[i] + mix * (dot(kernel, &samples[i - radius..=i + radius]) - samples[i]))
            .collect();
        samples[first - width..=last + width].copy_from_slice(&repaired);
        return;
    }
    let left = predict(before, count);
    let right = predict(&after.iter().rev().copied().collect::<Vec<_>>(), count);
    for i in 0..count {
        let t = (i + 1) as f64 / (count + 1) as f64;
        let fade = t * t * (3.0 - 2.0 * t);
        samples[first + i] = left[i] * (1.0 - fade) + right[count - 1 - i] * fade;
    }
}

/// A pulse of the voice, which stays: the cycle beside it has the same shape.
fn repeats_with_pitch(samples: &[f64], burst: &Burst, rate: f64) -> bool {
    let width = burst.last - burst.first + 1;
    if (width as f64) < rate / 1000.0 {
        return false;
    }
    let radius = rate as usize / 50;
    let start = burst.first.saturating_sub(radius);
    let part = &samples[start..samples.len().min(burst.last + radius + 1)];
    let slope: Vec<f64> = part
        .windows(3)
        .map(|near| (near[2] - near[1]) - (near[1] - near[0]))
        .collect();
    let offset = burst.first - start;
    let pulse = &slope[offset..offset + width - 2];
    let own = dot(pulse, pulse);
    // By both energies: a quiet vowel under a loud click is not the click only because it repeats itself.
    slope.windows(pulse.len()).enumerate().any(|(at, other)| {
        at.abs_diff(offset) as f64 >= rate / 300.0 && 2.0 * dot(other, pulse) > 0.85 * (dot(other, other) + own)
    })
}

fn filter_impulses(source: &[f64], other: &[f64], rate: f64, settings: &Declick) -> Vec<f64> {
    let bins = Bins {
        width: rate as usize / 4000,
        stride: ((rate / 44100.0 + 0.5) as usize).max(1),
        limit: settings.max_click_ms * rate / 1000.0,
    };
    let pad = (BEFORE + 1) * bins.width;
    let mut samples = vec![0.0; source.len() + 2 * pad];
    samples[pad..pad + source.len()].copy_from_slice(source);
    let mut bursts = bins.detect(&samples, settings.sensitivity / 100.0);
    bursts.retain(|burst| !repeats_with_pitch(&samples, burst, rate));
    if bursts.is_empty() {
        return source.to_vec();
    }
    let sensitivity = 0.5 + 0.5 * settings.sensitivity / 100.0;
    let wet = match settings.algorithm {
        Algorithm::Speech => {
            let kernel = kernel(bins.width, rate);
            for burst in &bursts {
                repair(&mut samples, burst, bins.width, &kernel);
            }
            return samples[pad..pad + source.len()].to_vec();
        }
        Algorithm::Decrackle => filters::decrackle(source, other, rate, sensitivity),
        Algorithm::Declicker => filters::declicker(source, rate, sensitivity),
    };
    // The two general filters change only the clicks that were found, and 1 ms of a fade around them.
    let mut guard = vec![0.0_f64; samples.len()];
    for (i, gain) in bursts.iter().flat_map(|burst| fade(burst, 4 * bins.width)) {
        guard[i] = guard[i].max(gain);
    }
    let mixed = source.iter().zip(&wet).zip(&guard[pad..]);
    mixed.map(|((dry, wet), gain)| dry + gain * (wet - dry)).collect()
}

/// The channels without their clicks; None once ``stop`` says so. One or two channels of the same length, at 8 to
/// 192 kHz.
pub fn declick(channels: &[Vec<f64>], rate: u32, settings: &Declick, stop: Stop) -> Option<Vec<Vec<f64>>> {
    assert!((8000..=192_000).contains(&rate) && (1..=2).contains(&channels.len()));
    if settings.strength == 0.0 {
        return Some(channels.to_vec());
    }
    let rate = f64::from(rate);
    let channel = |(source, other): (&Vec<f64>, &Vec<f64>)| {
        if stop() {
            return None;
        }
        let filtered = filter_impulses(source, other, rate, settings);
        let wet = spectral::suppress_resonances(source, filtered, rate, settings, stop)?;
        let mix = settings.strength / 100.0;
        Some(
            source
                .iter()
                .zip(wet)
                .map(|(dry, wet)| if mix == 1.0 { wet } else { dry + mix * (wet - dry) })
                .collect(),
        )
    };
    channels.iter().zip(channels.iter().rev()).map(channel).collect()
}
