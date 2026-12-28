//! The two general click filters of Anti-Chavk Open: Paradigm E Declicker and Airwindows DeCrackle (MIT, see
//! THIRD_PARTY_NOTICES.md), as the original add-on has them.

use std::collections::VecDeque;

/// Limits the slope and the curvature of the high frequencies (Paradigm E Declicker).
pub fn declicker(source: &[f64], rate: f64, sensitivity: f64) -> Vec<f64> {
    let scale = 48000.0 / rate;
    let ratio = 1.0 - (sensitivity - 0.75).max(0.0);
    let delta = scale * (0.01 + 0.28 * (1.0 - sensitivity).powi(2));
    let curvature = scale * scale * (0.004 + 0.90 * (1.0 - sensitivity).powi(3));
    let radius = (rate / 12000.0 + 0.5) as usize;
    let mut padded = vec![0.0; 2 * radius];
    padded.extend_from_slice(source);
    padded.resize(padded.len() + radius, 0.0);
    let (mut smoothed, mut limited, mut output, mut previous) = (0.0, 0.0, 0.0, 0.0);
    let filtered = padded.windows(2 * radius + 1).map(|around| {
        let base = around.iter().sum::<f64>() / around.len() as f64;
        smoothed += ratio * (around[radius] - base - smoothed);
        limited += (smoothed - limited).clamp(-delta, delta);
        let slope: f64 = limited - output;
        let candidate = previous + (slope - previous).clamp(-curvature, curvature);
        previous = candidate.clamp(slope.min(0.0), slope.max(0.0));
        output += previous;
        output + base
    });
    filtered.skip(radius).collect()
}

/// DeCrackle's fixed window, scaled to the rate, and what makes up for the delay of its low-pass.
struct Window {
    span: usize,
    gap: usize,
    trigger: usize,
    low: f64,
    advance: usize,
    envelope: f64,
}

impl Window {
    fn for_rate(rate: f64) -> Self {
        let scale = rate / 44100.0;
        let span = (100.0 * scale) as usize - 2;
        let low = ((0.68_f64 * 0.618 + 0.1).powi(2) / scale).min(0.52);
        let a = (1.0 - low).powi(2);
        let lag = 6.0 * a / (1.0 - a * (1.0 + low));
        Self {
            span,
            gap: ((2.0 * scale + 0.5) as usize).max(1),
            trigger: (0.625 * span as f64) as usize - span / 2,
            low,
            advance: (span - span / 2).min((lag + 0.5) as usize),
            envelope: (0.29 / scale).min(0.8),
        }
    }
}

fn lowpass(mut sample: f64, angle: &mut [f64; 6], history: &mut [f64; 6], coefficient: f64) -> f64 {
    for (angle, history) in angle.iter_mut().zip(history) {
        *angle = *angle * (1.0 - coefficient) + (sample - *history) * coefficient;
        let base = (*history + *angle * coefficient) * (1.0 - coefficient);
        sample = base + sample * coefficient;
        *history = base + sample * coefficient;
    }
    sample
}

fn reference(mut value: f64, envelope: &mut [f64; 6], coefficient: f64) -> f64 {
    for stage in envelope {
        value = *stage * (1.0 - coefficient) + value * coefficient;
        *stage = *stage * (1.0 - coefficient) + value * coefficient;
    }
    value
}

/// Airwindows DeCrackle: its softer signal around a trigger that listens to both channels.
pub fn decrackle(source: &[f64], other: &[f64], rate: f64, sensitivity: f64) -> Vec<f64> {
    let window = Window::for_rate(rate);
    let delay = window.span - window.span / 2;
    let step = 1.05 / (1 + window.trigger) as f64;
    let threshold = ((0.512 + 0.225 * (1.0 - sensitivity).powi(2)) * 0.618).powi(2) - 0.1;
    let pad = |samples: &[f64]| {
        let mut padded = vec![0.0; samples.len() + 2 * window.span];
        padded[window.span..window.span + samples.len()].copy_from_slice(samples);
        padded
    };
    let (x, y) = (pad(source), pad(other));
    let change = |samples: &[f64], at: usize| (samples[at] - samples[at - window.gap]).abs();
    let mut references = VecDeque::from(vec![0.0; window.span]);
    let (mut angle, mut history, mut envelope) = ([0.0; 6], [0.0; 6], [0.0; 6]);
    let (mut target, mut mix) = (0.0_f64, 0.0_f64);
    let mut result = Vec::with_capacity(source.len() + delay);
    for i in window.span - delay..window.span + source.len() {
        // The change that comes in, against the reference at both ends of the window. The detector and the low-pass
        // both look ahead.
        let now = change(&x, i + delay).max(change(&y, i + delay));
        references.push_back(reference(2.5 * now, &mut envelope, window.envelope));
        if references.len() > window.span + 1 {
            references.pop_front();
        }
        let floor = threshold + references[0].max(references[references.len() - 1]);
        let over = |samples: &[f64]| (28.0 * (change(samples, i + window.trigger) - floor).max(0.0)).powi(3);
        target = (target - step).max(over(&x).max(0.618 * over(&y)).min(2.0));
        mix = (mix + step).min(target);
        let filtered = lowpass(x[i + window.advance], &mut angle, &mut history, window.low);
        result.push(x[i] + (filtered - x[i]) * mix.min(1.0));
    }
    result.split_off(delay)
}
