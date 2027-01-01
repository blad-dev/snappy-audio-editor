//! How loud a cleaned sound has to be, of Denoise and De-reverb (SPEC C82, C83, C84).

use snappy_ops::loudness::from_db;
use snappy_protocol::Step;

/// Where a model leaves next to nothing, that is not made loud. A strong echo takes up to 13 dB from a voice.
const MOST_GAIN_DB: f64 = 15.0;
const PEAK: f64 = 0.97;
/// So much louder than the source's loudest moment a cleaned one may be. A model rounds off the edges of a voice, so
/// that the same voice can come a little higher.
const LOUDER_DB: f64 = 1.0;
/// The ear judges a sudden sound over about 400 ms, which BS.1770 calls momentary loudness.
const PIECES: usize = 4;
pub(crate) const PIECES_A_SECOND: u32 = 10;

#[derive(Default)]
struct Loudest {
    last: [f64; PIECES],
    next: usize,
    most: f64,
}

impl Loudest {
    fn add(&mut self, power: f64) {
        self.last[self.next] = power;
        self.next = (self.next + 1) % PIECES;
        self.most = self.most.max(self.last.iter().sum());
    }
}

/// What the source and the cleaned sound have in common, heard in pieces of 100 ms.
#[derive(Default)]
pub(crate) struct Levels {
    shared: f64,
    power: f64,
    peak: f64,
    before: Loudest,
    after: Loudest,
}

impl Levels {
    /// The next 100 ms: the power of both sounds, what they share, and the cleaned one's peak (1 is full scale).
    pub(crate) fn add(&mut self, before: f64, after: f64, shared: f64, peak: f64) {
        self.shared += shared;
        self.power += after;
        self.peak = self.peak.max(peak);
        self.before.add(before);
        self.after.add(after);
    }

    /// The factor that makes the voice as loud as it was in the source.
    ///
    /// How loud the whole source is says nothing here: its noise is part of that. What counts is the sound that both
    /// share, which is the voice: the gain that brings the cleaned sound closest to the source. Measured with voices
    /// in known noise, it is right within half a dB when the noise is 10 dB softer, and 1 to 5 dB too much when it is
    /// as loud as the voice.
    ///
    /// It makes nothing quieter, but for one case: cleaning takes something away, so no moment may be louder than the
    /// source's loudest one. If a model ever makes up a loud sound, nobody is startled by it.
    pub(crate) fn gain(&self) -> f64 {
        if self.power == 0.0 {
            return 1.0;
        }
        let voice = (self.shared / self.power)
            .min(from_db(MOST_GAIN_DB))
            .min(PEAK / self.peak)
            .max(1.0);
        voice.min((self.before.most / self.after.most).sqrt() * from_db(LOUDER_DB))
    }
}

/// An edit that is not meant to make a clip louder, and yet does by more than this, is not played by itself (SPEC C85),
const LOUDER_BY_FAULT_DB: f64 = 6.0;
/// if it is loud in itself, too: about as a voice is in a usual recording.
pub(crate) const LOUD_DB: f64 = -20.0;
/// What is told of a source that was silent.
const MOST_TOLD_DB: f64 = 60.0;

/// By how much an edit is meant to be louder; `None` if it is not to be measured: Loudness finds its own level, and with
/// "Keep the voice as loud as before" nothing gets louder (above).
pub(crate) fn wanted_db(steps: &[Step]) -> Option<f64> {
    let mut wanted = 0.0;
    for step in steps {
        match step {
            Step::Loudness { .. } => return None,
            Step::Denoise { keep_loudness, .. } | Step::Dereverb { keep_loudness, .. } if *keep_loudness => {
                return None
            }
            Step::Volume { db } => wanted += db,
            _ => {}
        }
    }
    Some(wanted.max(0.0))
}

/// By how much the loudest moment of an edit is louder than it should be, if that is by far too much.
pub(crate) fn too_loud(wanted: f64, after: f64) -> Option<f64> {
    (after > LOUD_DB && after > wanted + LOUDER_BY_FAULT_DB).then(|| (after - wanted).min(MOST_TOLD_DB))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_what_is_far_too_loud_and_loud_in_itself_is_told() {
        assert_eq!(too_loud(-40.0, -10.0), Some(30.0));
        assert_eq!(too_loud(-40.0, -21.0), None); // much louder, but still soft
        assert_eq!(too_loud(-15.0, -10.0), None); // loud, but little louder
        assert_eq!(too_loud(f64::NEG_INFINITY, -3.0), Some(MOST_TOLD_DB));
    }

    #[test]
    fn who_wants_it_louder_is_not_warned() {
        assert_eq!(wanted_db(&[Step::Loudness { always: false }]), None);
        assert_eq!(wanted_db(&[Step::Volume { db: 15.0 }]), Some(15.0));
        assert_eq!(wanted_db(&[Step::Volume { db: -15.0 }]), Some(0.0));
        assert_eq!(wanted_db(&[]), Some(0.0)); // Convert
    }

    /// A second of a voice: `after` is `before` times each piece's factor.
    fn gain(factors: [f64; 10]) -> f64 {
        let mut levels = Levels::default();
        for factor in factors {
            levels.add(1.0, factor * factor, factor, 0.1 * factor);
        }
        levels.gain()
    }

    #[test]
    fn a_voice_that_became_quieter_gets_its_loudness_back() {
        assert!((gain([0.5; 10]) - 2.0).abs() < 1e-9);
        assert_eq!(gain([0.01; 10]), from_db(MOST_GAIN_DB));
    }

    #[test]
    fn a_voice_that_is_as_loud_stays_as_it_is() {
        assert_eq!(gain([1.0; 10]), 1.0);
        assert_eq!(gain([1.1; 10]), 1.0); // less than 1 dB
    }

    #[test]
    fn a_result_that_is_louder_than_the_source_is_made_quieter() {
        assert!((gain([10.0; 10]) * 10.0 - from_db(LOUDER_DB)).abs() < 1e-9);
    }

    #[test]
    fn no_sudden_noise_of_a_model_is_louder_than_the_source() {
        let mut levels = Levels::default();
        for piece in 0..100 {
            // For 100 ms the model makes up something 40 dB louder, which the source does not have.
            let wrong = piece == 50;
            levels.add(1.0, if wrong { 1e4 } else { 0.25 }, if wrong { 0.0 } else { 0.5 }, 0.5);
        }
        let most = (1e4f64 + 0.75).sqrt() * levels.gain();
        assert!((most / 2.0 - from_db(LOUDER_DB)).abs() < 1e-9); // four pieces of the source: 2
    }

    #[test]
    fn silence_stays_silent() {
        let mut levels = Levels::default();
        levels.add(0.0, 0.0, 0.0, 0.0);
        assert_eq!(levels.gain(), 1.0);
        levels.add(0.0, 1.0, 0.0, 0.5);
        assert_eq!(levels.gain(), 0.0);
    }
}
