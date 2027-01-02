//! serde types for `contracts/engine.schema.json` (protocol 1).
//!
//! The schema is the source of truth; `tests/schema.rs` checks every type against it.

use serde::{Deserialize, Serialize};
use serde_json::Value;

mod contracts;
pub use contracts::*;

pub const PROTOCOL: u32 = 1;

/// A line from Python: a request or a control message.
#[derive(Debug, Clone, PartialEq, Deserialize, Serialize)]
#[serde(untagged)]
pub enum Incoming {
    Request(Request),
    Control(Control),
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Deserialize, Serialize)]
#[serde(rename_all = "lowercase")]
pub enum Lane {
    Interactive,
    Background,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Deserialize, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum Method {
    Probe,
    Render,
    Analyze,
    Svg,
    Export,
    Transcribe,
    SpokenLanguage,
    Readings,
    Warm,
    Stats,
    Health,
}

#[derive(Debug, Clone, PartialEq, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct Request {
    pub id: u64,
    pub method: Method,
    pub params: Value,
    pub lane: Lane,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub key: Option<String>,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Deserialize, Serialize)]
#[serde(rename_all = "lowercase")]
pub enum ControlKind {
    Cancel,
    Release,
    Shutdown,
    Workers,
}

#[derive(Debug, Clone, PartialEq, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct Control {
    pub control: ControlKind,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub id: Option<u64>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub count: Option<usize>,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct ReadyEvent {
    pub event: &'static str,
    pub protocol: u32,
    pub engine: String,
    pub capabilities: Vec<String>,
}

impl ReadyEvent {
    pub fn new(engine: &str, capabilities: &[&str]) -> Self {
        Self {
            event: "ready",
            protocol: PROTOCOL,
            engine: engine.to_owned(),
            capabilities: capabilities.iter().map(|c| (*c).to_owned()).collect(),
        }
    }
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct OkResponse {
    pub id: u64,
    pub ok: Value,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum ErrorCode {
    #[serde(rename = "AQE-AUDIO-001")]
    AudioProcessingFailed,
    #[serde(rename = "AQE-MEDIA-001")]
    MediaMissing,
    #[serde(rename = "AQE-GRAPH-001")]
    GraphAnalysisFailed,
    #[serde(rename = "AQE-ENGINE-CANCELLED")]
    Cancelled,
    #[serde(rename = "AQE-ENGINE-PROTOCOL")]
    Protocol,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct EngineError {
    pub code: ErrorCode,
    pub message: String,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub detail: Option<Value>,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct ErrorResponse {
    pub id: u64,
    pub error: EngineError,
}

#[derive(Debug, Clone, PartialEq, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct ProbeParams {
    pub path: String,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct ProbeResult {
    pub duration_ms: u64,
    pub codec: Option<String>,
    pub sample_rate: Option<u32>,
    pub channels: Option<u32>,
    pub bit_rate: Option<u64>,
    pub bits_per_raw_sample: Option<u32>,
    pub sample_fmt: Option<String>,
}

#[derive(Debug, Clone, PartialEq, Deserialize, Serialize)]
#[serde(tag = "op", rename_all = "snake_case", deny_unknown_fields)]
pub enum Step {
    Speed {
        speed: f64,
    },
    Volume {
        db: f64,
    },
    /// Compress Audio (F-OPS-18): alone in its render.
    Compress {
        mode: SizeReductionMode,
        bitrate_kbps: u32,
        sample_rate_hz: u32,
        channels: u32,
    },
    /// Delete Region, or with `keep` Delete the rest (F-OPS-21): alone in its render.
    Region {
        start_ms: u64,
        end_ms: u64,
        keep: bool,
    },
    /// Denoise (F-OPS-12..14): alone in its render.
    Denoise {
        algorithm: DenoiseAlgorithm,
        post_filter: bool,
        /// Dialogue's model, which is not in the engine.
        #[serde(default, skip_serializing_if = "Option::is_none")]
        model_file: Option<String>,
        limit_db: f64,
        /// Dialogue's sound is wanted although much of the voice is lost (SPEC C79).
        #[serde(default, skip_serializing_if = "std::ops::Not::not")]
        anyway: bool,
        /// The voice is as loud as in the source (SPEC C82).
        #[serde(default, skip_serializing_if = "std::ops::Not::not")]
        keep_loudness: bool,
    },
    /// Shorten Pauses (F-OPS-10): alone in its render, or with the field's volume and speed after it.
    ShortenPauses(PausesStep),
    /// Pitch Hum (F-OPS-19, F-OPS-20): alone in its render.
    PitchHum {
        mode: PitchHumMode,
        settings: GraphSettings,
    },
    /// Mouth De-click (SPEC C69): alone in its render; ``always``: also a clip without clicks.
    Declick {
        algorithm: DeclickAlgorithm,
        sensitivity: f64,
        strength: f64,
        max_click_ms: f64,
        #[serde(default)]
        always: bool,
    },
    /// De-reverb (SPEC C81): alone in its render.
    Dereverb {
        method: DereverbMethod,
        /// The voice is as loud as in the source (SPEC C83).
        #[serde(default, skip_serializing_if = "std::ops::Not::not")]
        keep_loudness: bool,
    },
    /// Same Loudness (SPEC C17): alone in its render; ``always``: also a clip that has it already.
    Loudness {
        #[serde(default)]
        always: bool,
    },
}

/// What takes the echo out; `Both`: WPE first, which needs the echo as the room made it.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Deserialize, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum DereverbMethod {
    Wpe,
    DeepFilter,
    Both,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Deserialize, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum DeclickAlgorithm {
    Speech,
    Decrackle,
    Declicker,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Deserialize, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum PitchHumMode {
    Direct,
    PitchTier,
}

#[derive(Debug, Clone, PartialEq, Deserialize, Serialize)]
pub struct PausesStep {
    pub detector: PauseDetector,
    pub aggressiveness: PauseAggressiveness,
    pub threshold: f64,
    pub min_silence_seconds: f64,
    pub min_speech_seconds: f64,
    pub preprocess_denoise: bool,
    pub limit_db: f64,
    pub artifacts: PauseArtifacts,
}

#[derive(Debug, Clone, PartialEq, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct PauseArtifacts {
    pub dir: String,
    pub created_at: String,
    pub config: serde_json::Map<String, serde_json::Value>,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Deserialize, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum PauseDetector {
    Silencedetect,
    SileroVad,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Deserialize, Serialize)]
#[serde(rename_all = "lowercase")]
pub enum PauseAggressiveness {
    Gentle,
    Normal,
    Aggressive,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Deserialize, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum DenoiseAlgorithm {
    Standard,
    Rnnoise,
    Dpdfnet,
    VoiceOnly,
    Dialogue,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Deserialize, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum NeuralModel {
    Standard,
    Rnnoise,
    Dpdfnet,
    VoiceOnly,
    Dialogue,
    SileroVad,
    Tinyasr,
    Parakeet,
    Cohere,
}

#[derive(Debug, Clone, PartialEq, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct WarmParams {
    pub model: NeuralModel,
    pub post_filter: bool,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub model_file: Option<String>,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Deserialize, Serialize)]
#[serde(rename_all = "lowercase")]
pub enum SizeReductionMode {
    Gentle,
    Normal,
    Aggressive,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Deserialize, Serialize)]
#[serde(rename_all = "lowercase")]
pub enum OutputFormat {
    Source,
    Mp3,
    M4a,
    Wav,
    Flac,
}

#[derive(Debug, Clone, PartialEq, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct RenderParams {
    pub source: String,
    pub output_dir: String,
    pub output_stem: String,
    pub steps: Vec<Step>,
    pub format: OutputFormat,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct RenderResult {
    pub output: String,
    pub duration_ms: u64,
    pub format: String,
    pub ffmpeg_equivalent: Vec<String>,
    pub louder_db: Option<f64>,
    pub compute_ms: f64,
    pub model_ms: Option<f64>,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Deserialize, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum GraphVoiceRange {
    Auto,
    Bass,
    Low,
    General,
    High,
    Child,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Deserialize, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum GraphRecordingCondition {
    Auto,
    VeryNoisy,
    Noisy,
    Normal,
    Clean,
    Studio,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Deserialize, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum GraphSmoothness {
    Raw,
    Balanced,
    Smooth,
    VerySmooth,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Deserialize, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum GraphVoiceLock {
    Loose,
    Balanced,
    Stable,
}

/// What the graph analysis depends on (F-GRA-11); the engine checks the dropout range.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct GraphSettings {
    pub voice_range: GraphVoiceRange,
    pub recording_condition: GraphRecordingCondition,
    pub smoothness: GraphSmoothness,
    pub voice_lock: GraphVoiceLock,
    pub connect_short_dropouts_ms: u32,
}

#[derive(Debug, Clone, PartialEq, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct AnalyzeParams {
    pub path: String,
    pub settings: GraphSettings,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Deserialize, Serialize)]
#[serde(rename_all = "lowercase")]
pub enum AnalysisDecoder {
    Praat,
    Ffmpeg,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct AnalyzeResult {
    pub duration_ms: u64,
    pub pitch_min_hz: Option<f64>,
    pub pitch_max_hz: Option<f64>,
    pub times_ms: Vec<i64>,
    pub pitch_hz: Vec<Option<f64>>,
    pub intensity: Vec<f64>,
    pub decoder: AnalysisDecoder,
    pub cached: bool,
    pub compute_ms: f64,
}

#[derive(Debug, Clone, PartialEq, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct SvgParams {
    pub path: String,
    pub settings: GraphSettings,
    pub output_dir: String,
    pub output_stem: String,
}

/// What is said in a clip, or in a part of it.
#[derive(Debug, Clone, PartialEq, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct TranscribeParams {
    pub path: String,
    pub model: SpeechModel,
    /// TinyASR's file; of the others, the folder with their files.
    pub model_file: String,
    pub language: String,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub start_ms: Option<u64>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub end_ms: Option<u64>,
    /// With it, a large model works on the graphics card, if that can.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub card: Option<CardFiles>,
}

/// What a large model needs for the graphics card: onnxruntime's WebGPU plugin, and its own encoder in half floats.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct CardFiles {
    pub library: String,
    pub encoder: String,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Deserialize, Serialize)]
#[serde(rename_all = "lowercase")]
pub enum SpeechModel {
    Tinyasr,
    Parakeet,
    Cohere,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct TranscribeResult {
    pub words: Vec<SpokenWord>,
    /// Why the processor did it although the graphics card was wanted.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub card_failed: Option<String>,
}

/// Which of `among` is spoken in a clip.
#[derive(Debug, Clone, PartialEq, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct SpokenLanguageParams {
    pub path: String,
    pub model_file: String,
    pub among: Vec<String>,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct SpokenLanguageResult {
    /// None: nobody speaks.
    pub language: Option<String>,
    pub sure: f64,
}

/// How the kanji of a Japanese text are read.
#[derive(Debug, Clone, PartialEq, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct ReadingsParams {
    pub text: String,
    /// IPADIC in vibrato's form, packed with Zstandard.
    pub dictionary: String,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct ReadingsResult {
    /// Put together, they are the text.
    pub parts: Vec<ReadPart>,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct ReadPart {
    pub text: String,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub reading: Option<String>,
}

/// Its times count from the beginning of the clip, also for a part of it.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct SpokenWord {
    pub text: String,
    pub start_ms: u64,
    pub end_ms: u64,
    /// No space belongs before it.
    #[serde(default, skip_serializing_if = "std::ops::Not::not")]
    pub joined: bool,
}

/// One step of an audio export (F-EXP), written to `output`.
#[derive(Debug, Clone, PartialEq, Deserialize, Serialize)]
#[serde(tag = "make", rename_all = "snake_case", deny_unknown_fields)]
pub enum ExportParams {
    Entry {
        source: String,
        output: String,
    },
    Clip {
        source: String,
        output: String,
        normalize: bool,
    },
    Join {
        clips: Vec<String>,
        output: String,
        silence_seconds: f64,
    },
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct SvgResult {
    pub output: String,
    pub compute_ms: f64,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct StatsResult {
    pub rss_bytes: u64,
    pub jobs_running: u64,
    pub models: Vec<NeuralModel>,
}

#[derive(Debug, Clone, PartialEq, Deserialize, Serialize)]
pub struct HealthResult {
    pub checks: Vec<HealthCheck>,
}

/// One part of the engine; `error` says why it does not work.
#[derive(Debug, Clone, PartialEq, Deserialize, Serialize)]
pub struct HealthCheck {
    pub name: String,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub error: Option<String>,
}

/// Parses one protocol line from Python.
pub fn parse_incoming(line: &str) -> Result<Incoming, String> {
    serde_json::from_str(line).map_err(|e| e.to_string())
}
