//! The neural models, each with exactly the processing the original's tool had around it: see NOTES.md.

mod cohere;
mod deep_filter;
mod dialogue;
mod dpdfnet;
mod litert;
mod onnx;
mod parakeet;
mod rnnoise;
mod silero;
mod speech;
mod spleeter;
mod tiny_asr;
#[cfg(not(windows))]
mod to_chars;

pub use cohere::Cohere;
pub use deep_filter::DeepFilter;
pub use dialogue::Dialogue;
pub use dpdfnet::DpdfNet;
pub use parakeet::Parakeet;
pub use rnnoise::{rnnoise, RNNOISE_SAMPLE_RATE};
pub use silero::{Hearing, Silero, SileroSettings};
pub use spleeter::Spleeter;
pub use speech::Card;
pub use tiny_asr::{TinyAsr, TinyLid, Word};

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum NeuralError {
    Cancelled,
    /// The clip is shorter than the model's own delay, so nothing is left of it.
    TooShort,
    /// Dialogue has left next to nothing of the clip.
    NoSpeech,
    /// Dialogue has taken most of the speech out with the rest, as it does with a strong echo.
    VoiceLost,
    Failed(String),
}

impl std::fmt::Display for NeuralError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            NeuralError::Cancelled => f.write_str("cancelled"),
            NeuralError::TooShort => f.write_str("The audio is too short for noise removal."),
            NeuralError::NoSpeech => f.write_str("Dialogue found too little speech. The audio is unchanged."),
            NeuralError::VoiceLost => {
                f.write_str("Dialogue lost much of the voice, maybe because of an echo. The audio is unchanged.")
            }
            NeuralError::Failed(message) => f.write_str(message),
        }
    }
}

impl std::error::Error for NeuralError {}
