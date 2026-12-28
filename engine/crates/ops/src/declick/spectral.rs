//! Finds brief resonances above voiced speech and takes away only the energy that is too much there.

use std::sync::Arc;

use realfft::num_complex::Complex;
use realfft::{ComplexToReal, RealFftPlanner, RealToComplex};

use super::{dot, round, Declick, Stop};

/// Analysis frames are about a third of a millisecond apart. 20 ms on either side: even a low voice has time to repeat a
/// normal pulse of the vocal cords.
const CONTEXT: usize = 60;
const BLOCK: usize = 3000;

type Row = Vec<f64>;

fn hanning(size: usize) -> Row {
    let turn = std::f64::consts::TAU / (size - 1) as f64;
    (0..size).map(|n| 0.5 - 0.5 * (turn * n as f64).cos()).collect()
}

fn largest(values: impl IntoIterator<Item = f64>) -> f64 {
    values.into_iter().fold(f64::NEG_INFINITY, f64::max)
}

/// The first of the largest.
fn position(values: &[f64]) -> usize {
    let mut best = 0;
    for (i, value) in values.iter().enumerate() {
        if *value > values[best] {
            best = i;
        }
    }
    best
}

struct Spectra {
    window: Row,
    fft: Arc<dyn RealToComplex<f64>>,
}

impl Spectra {
    fn new(size: usize) -> Self {
        Self {
            window: hanning(size),
            fft: RealFftPlanner::new().plan_fft_forward(size),
        }
    }

    fn of(&self, samples: &[f64]) -> Vec<Complex<f64>> {
        let mut windowed: Row = samples.iter().zip(&self.window).map(|(a, b)| a * b).collect();
        let mut spectrum = self.fft.make_output_vec();
        self.fft.process(&mut windowed, &mut spectrum).expect("the sizes fit");
        spectrum
    }

    /// Three neighbouring bins at a time, to follow a resonance that moves a little: about 3.4 to 10.5 kHz.
    fn bands(&self, samples: &[f64]) -> Row {
        let scale = 4.0 / self.window.len() as f64;
        let spectrum = self.of(samples);
        let bins = &spectrum[8..spectrum.len().min(30)];
        let power: Row = bins.iter().map(|bin| (bin.norm() * scale).powi(2)).collect();
        power.windows(3).map(|near| near[0] + near[1] + near[2]).collect()
    }
}

/// Sums of the rows before each row.
struct Totals(Vec<Row>);

impl Totals {
    fn new(power: &[Row]) -> Self {
        let mut totals = vec![vec![0.0; power[0].len()]];
        for row in power {
            let last = &totals[totals.len() - 1];
            totals.push(last.iter().zip(row).map(|(a, b)| a + b).collect());
        }
        Self(totals)
    }

    /// The louder side of a gap around row ``i``, so that the beginning and the end of a consonant are spared.
    fn flanks(&self, i: usize, inner: usize, outer: usize) -> impl Iterator<Item = f64> + '_ {
        let [a, b, c, d] = [i - inner, i - outer, i + outer + 1, i + inner + 1].map(|at| &self.0[at]);
        (0..a.len()).map(move |j| (a[j] - b[j]).max(c[j] - d[j]) / (outer - inner) as f64)
    }
}

/// Where a narrow peak meets a rise of the whole band within one step: the row, and the band.
fn peaks(power: &[Row], sensitivity: f64) -> Vec<(usize, usize)> {
    let totals = Totals::new(power);
    let floor = 0.002_f64.powi(2);
    let (mut contrast, mut rise) = (Vec::new(), vec![0.0]);
    for (i, row) in power.iter().enumerate().take(power.len() - CONTEXT).skip(CONTEXT) {
        // Against 3 to 10 ms on both sides, and with less weight up to 20 ms, for slower cycles: more would hide clicks
        // near each other.
        let background = totals.flanks(i, 9, 31).zip(totals.flanks(i, 9, CONTEXT));
        let background = background.map(|(near, far)| near.max(0.45 * far));
        contrast.push(
            row.iter()
                .zip(background)
                .map(|(a, b)| a / (b + floor))
                .collect::<Row>(),
        );
        rise.push(row.iter().sum::<f64>() / (totals.flanks(i, 8, 15).sum::<f64>() + floor));
    }
    rise.push(0.0);
    // A consonant nearby can come between the two peaks: the bonus is only for what the same frame shows.
    let score = contrast.iter().zip(rise.windows(3));
    let score = score.map(|(row, near)| largest(row.iter().copied()).min((1.55 * near[1]).max(near[0].max(near[2]))));
    let score: Row = score.collect();
    let threshold = 19.0 * 2.0_f64.powf((50.0 - sensitivity) / 50.0);
    let mut found = Vec::new();
    for i in (0..score.len()).filter(|&i| score[i] >= threshold) {
        // One centre for the whole repair, with its two fades.
        let left = i.saturating_sub(15);
        if left + position(&score[left..score.len().min(i + 16)]) == i {
            found.push((i + CONTEXT, position(&contrast[i])));
        }
    }
    found
}

/// How long the band stays within 9 dB of its peak.
fn is_short_burst(band: &[f64], i: usize, limit: f64) -> bool {
    let edge = band[i] / 8.0;
    let (mut first, mut last) = (i, i);
    while first > i - 16 && band[first - 1] >= edge {
        first -= 1;
    }
    while last < i + 16 && band[last + 1] >= edge {
        last += 1;
    }
    (last - first + 1) as f64 <= limit
}

fn centers(dry: &[f64], rate: f64, settings: &Declick, stop: Stop) -> Option<Vec<usize>> {
    let hop = round(rate / 3000.0);
    let mut found = Vec::new();
    if dry.len() < (2 * CONTEXT + 8) * hop {
        return Some(found);
    }
    let spectra = Spectra::new(hop * 8);
    let count = (dry.len() - hop * 8) / hop + 1;
    let limit = settings.max_click_ms * rate / (1000 * hop) as f64;
    // The blocks overlap, for the context and the choice of a peak, but each centre comes once.
    let margin = CONTEXT + 15;
    for start in (0..count).step_by(BLOCK) {
        if stop() {
            return None;
        }
        let offset = start.saturating_sub(margin);
        let end = count.min(start + BLOCK + margin);
        if end - offset <= 2 * CONTEXT {
            continue;
        }
        let power: Vec<Row> = (offset..end)
            .map(|at| spectra.bands(&dry[at * hop..(at + 8) * hop]))
            .collect();
        for (i, j) in peaks(&power, settings.sensitivity) {
            if !(start..start + BLOCK).contains(&(offset + i)) {
                continue;
            }
            let band: Row = power.iter().map(|row| row[j]).collect();
            // In the lowest bands peaks that come again are a voice.
            let again = largest(band[i - 48..i - 9].iter().chain(&band[i + 10..i + 49]).copied());
            if (j >= 3 || again <= 0.4 * band[i]) && is_short_burst(&band, i, limit) {
                found.push((offset + i + 4) * hop);
            }
        }
    }
    Some(found)
}

fn energy(bins: impl Iterator<Item = f64>) -> f64 {
    bins.map(|bin| bin * bin).sum()
}

/// A louder sound some milliseconds away must not hide a short click.
fn repair_ceiling(background: &[Row], close: &[Row], high: usize) -> Row {
    let over = |rows: &[Row]| -> Row {
        (0..rows[0].len())
            .map(|j| largest(rows.iter().map(|row| row[j])))
            .collect()
    };
    let mut ceiling: Row = over(background).into_iter().map(|value| 1.15 * value).collect();
    let local = over(close);
    // With 6 dB more of the high frequencies in the outer frames, only those are held to the louder side close by.
    if largest(background.iter().map(|row| energy(row[high..].iter().copied())))
        > 4.0 * energy(local[high..].iter().copied())
    {
        for (value, near) in ceiling[high..].iter_mut().zip(&local[high..]) {
            *value = value.min(2.0 * near);
        }
    }
    ceiling
}

/// Limits short clicks that ring, and leaves the speech under them.
pub fn suppress_resonances(
    dry: &[f64],
    mut wet: Vec<f64>,
    rate: f64,
    settings: &Declick,
    stop: Stop,
) -> Option<Vec<f64>> {
    let centers = centers(dry, rate, settings, stop)?;
    if centers.is_empty() {
        return Some(wet);
    }
    let radius = round(rate * 0.0025);
    let size = 2 * radius;
    let spectra = Spectra::new(size);
    let back: Arc<dyn ComplexToReal<f64>> = RealFftPlanner::new().plan_fft_inverse(size);
    let step = round(radius as f64 / 3.0) as isize;
    let shifts: Vec<isize> = (-3..4).map(|n| n * step).collect();
    let far = [4.5, 6.0, 7.5, 9.0].map(|ms| round(rate * ms / 1000.0) as isize);
    let near = round(rate * 0.003) as isize;
    let gain = step as f64 / dot(&spectra.window, &spectra.window);
    let weight = |shift: isize, n: usize| {
        let away = (shift + n as isize - radius as isize).unsigned_abs() as f64;
        let taper = ((settings.max_click_ms / 2.0 - away * 1000.0 / rate) / 0.8).clamp(0.0, 1.0);
        spectra.window[n] * taper * gain
    };
    let first_bin_from = |hz: f64| {
        (0..=radius)
            .find(|&bin| bin as f64 * rate / size as f64 >= hz)
            .unwrap_or(radius + 1)
    };
    let (high, voice, middle) = (first_bin_from(3000.0), first_bin_from(1650.0), first_bin_from(4000.0));
    let peak = |samples: &[f64]| largest(samples.iter().map(|sample| sample.abs()));
    for center in centers {
        if stop() {
            return None;
        }
        let range = |shift: isize| {
            let start = (center as isize + shift) as usize - radius;
            start..start + size
        };
        let around: Vec<isize> = far.iter().map(|at| -at).chain(far).collect();
        // Single high ticks are left to the filter for impulses.
        let loudest = largest(around.iter().map(|&at| peak(&dry[range(at)])));
        if peak(&dry[range(0)]) > 4.0 * loudest && dry[range(0)] != wet[range(0)] {
            continue;
        }
        let sizes = |at: &isize| -> Row { spectra.of(&dry[range(*at)]).iter().map(|bin| bin.norm()).collect() };
        let background: Vec<Row> = around.iter().map(sizes).collect();
        let close: Vec<Row> = [-near, near].iter().map(sizes).collect();
        let ceiling = repair_ceiling(&background, &close, high);
        let mut spectrum: Vec<_> = shifts.iter().map(|&at| spectra.of(&wet[range(at)])).collect();
        // Low frequencies that set in at the same time can be a consonant: the middle is spared too when the voice is
        // twice as strong as on both sides.
        let attack = energy(spectrum[shifts.len() / 2][..voice].iter().map(|bin| bin.norm()));
        let onset = attack > 2.0 * largest(background.iter().map(|row| energy(row[..voice].iter().copied())));
        let spared = if onset { middle } else { voice };
        for (&shift, bins) in shifts.iter().zip(&mut spectrum) {
            for (j, bin) in bins.iter_mut().enumerate() {
                let kept = (ceiling[j] / bin.norm().max(1e-10)).min(1.0);
                *bin *= if j < spared { 0.0 } else { 1.0 - kept * kept };
            }
            bins[0].im = 0.0;
            bins[radius].im = 0.0;
            let mut removed = back.make_output_vec();
            back.process(bins, &mut removed).expect("the sizes fit");
            for (n, sample) in wet[range(shift)].iter_mut().enumerate() {
                *sample -= 0.95 * weight(shift, n) * removed[n] / size as f64;
            }
        }
    }
    Some(wet)
}
