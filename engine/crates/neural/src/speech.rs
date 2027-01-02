//! What the large models for recognition share: the sound as they see it, and pieces they can take at once.

use std::ops::Range;
use std::path::{Path, PathBuf};

use crate::onnx::{Graph, Run, Tensor};
use crate::NeuralError;

pub(crate) const SAMPLE_RATE: usize = 16_000;
/// Cohere's models take 35 s at most; Parakeet takes more, and then needs gigabytes.
const MOST_SAMPLES: usize = 30 * SAMPLE_RATE;
/// Where a piece may end: in the quietest moment of its last part.
const END_WITHIN: usize = 12 * SAMPLE_RATE;
const MOMENT: usize = SAMPLE_RATE / 5;

/// onnx-asr's (engine/vendor/onnx-asr).
const MEL: &[u8] = include_bytes!("../../../vendor/onnx-asr/nemo128.onnx");

pub(crate) fn failed(what: &str) -> NeuralError {
    NeuralError::Failed(what.to_owned())
}

/// The sound as 128 bands of frequency, a hundred times a second.
pub(crate) struct Mel(Graph);

impl Mel {
    pub(crate) fn load() -> Result<Self, NeuralError> {
        Graph::built_in(MEL).map(Self)
    }

    /// The bands, and how many of the frames are sound.
    pub(crate) fn of(&self, run: &Run, samples: &[f32]) -> Result<[Tensor<'static>; 2], NeuralError> {
        let count = [samples.len() as i64];
        let inputs = [
            (c"waveforms", &Tensor::of(samples, &[1, count[0]])?),
            (c"waveforms_lens", &Tensor::of(&count, &[1])?),
        ];
        self.0.run(run, &inputs, [c"features", c"features_lens"])
    }
}

/// The file in `folder` whose name begins with `name`: its end tells how exact the numbers in it are.
pub(crate) fn part(folder: &Path, name: &str) -> Result<PathBuf, NeuralError> {
    let fits = |path: &PathBuf| {
        let file = path.file_name().and_then(|file| file.to_str()).unwrap_or_default();
        file.starts_with(name) && file.ends_with(".onnx")
    };
    let files = std::fs::read_dir(folder).map_err(|_| failed("The model could not be read."))?;
    let mut fitting: Vec<_> = files.flatten().map(|file| file.path()).filter(fits).collect();
    fitting.sort();
    fitting
        .into_iter()
        .next()
        .ok_or_else(|| failed("The model could not be read."))
}

/// The graphics card's part: a model's encoder in half floats (its own are for the processor), and onnxruntime's WebGPU
/// plugin, which works on it. The decoder stays with the processor: word by word, the way there and back costs more than
/// the work, and the plugin cannot run that of the large Cohere.
#[derive(Debug, Clone, PartialEq)]
pub struct Card {
    pub encoder: PathBuf,
    pub library: PathBuf,
}

pub(crate) fn encoder(folder: &Path, threads: usize, card: Option<&Card>) -> Result<Graph, NeuralError> {
    match card {
        Some(card) => Graph::open_on_card(&card.encoder, &card.library),
        None => Graph::open(&part(folder, "encoder-model")?, threads),
    }
}

/// `id` of each line "token id".
pub(crate) fn vocabulary(folder: &Path) -> Result<Vec<String>, NeuralError> {
    let text = std::fs::read_to_string(folder.join("vocab.txt")).map_err(|_| failed("The model could not be read."))?;
    let mut tokens = Vec::new();
    for line in text.lines() {
        let (token, id) = line
            .rsplit_once(' ')
            .ok_or_else(|| failed("The model could not be read."))?;
        if id.parse() != Ok(tokens.len()) {
            return Err(failed("The model could not be read."));
        }
        tokens.push(token.to_owned());
    }
    Ok(tokens)
}

/// The place of the largest number; the first of several.
pub(crate) fn largest(numbers: &[f32]) -> usize {
    let mut best = 0;
    for (at, number) in numbers.iter().enumerate() {
        if *number > numbers[best] {
            best = at;
        }
    }
    best
}

/// The parts of a clip that a model takes one after another.
pub(crate) fn pieces(samples: &[f32]) -> Vec<Range<usize>> {
    let mut pieces = Vec::new();
    let mut start = 0;
    while samples.len() - start > MOST_SAMPLES {
        let end = start + MOST_SAMPLES;
        let moments = (end - END_WITHIN..end - MOMENT).step_by(MOMENT / 4);
        let loud = |at: usize| {
            samples[at..at + MOMENT]
                .iter()
                .map(|s| f64::from(*s).powi(2))
                .sum::<f64>()
        };
        let quietest = moments.min_by(|a, b| loud(*a).total_cmp(&loud(*b))).unwrap_or(end);
        let cut = quietest + MOMENT / 2;
        pieces.push(start..cut);
        start = cut;
    }
    pieces.push(start..samples.len());
    pieces
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_long_clip_is_cut_where_it_is_quiet() {
        let mut samples = vec![0.5; 50 * SAMPLE_RATE];
        samples[25 * SAMPLE_RATE..25 * SAMPLE_RATE + MOMENT].fill(0.0);
        let pieces = pieces(&samples);
        assert_eq!(pieces.len(), 2);
        assert_eq!((pieces[0].start, pieces[1].end), (0, samples.len()));
        assert_eq!(pieces[0].end, pieces[1].start);
        assert!((25 * SAMPLE_RATE..25 * SAMPLE_RATE + MOMENT).contains(&pieces[0].end));
    }

    #[test]
    fn a_short_clip_is_one_piece() {
        assert_eq!(pieces(&[0.0; 100]), vec![0..100]);
        assert_eq!(pieces(&[]), vec![0..0]);
    }

    #[test]
    fn a_piece_ends_within_the_limit_also_without_a_pause() {
        let samples = vec![0.5; 100 * SAMPLE_RATE];
        assert!(pieces(&samples)
            .iter()
            .all(|piece| !piece.is_empty() && piece.len() <= MOST_SAMPLES));
    }
}
