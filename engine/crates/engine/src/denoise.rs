//! Denoise (F-OPS-12..15): the source as the model wants it, the model, then the output format's
//! encoder, in the stages the original ran as separate programs.

use std::cell::Cell;
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicBool, AtomicI32, Ordering};
use std::sync::mpsc::{self, Receiver};
use std::sync::{Arc, Mutex};
use std::thread::JoinHandle;
use std::time::{Duration, Instant};

use snappy_media::Reader;
use snappy_neural::{
    rnnoise, Card, Cohere, DeepFilter, Dialogue, DpdfNet, NeuralError, Parakeet, Silero, SileroSettings, Spleeter,
    TinyAsr, TinyLid, Word, RNNOISE_SAMPLE_RATE,
};
use snappy_ops::{resolve_output_policy, OutputPolicy, SourceMeta};
use snappy_protocol::{
    CardFiles, DenoiseAlgorithm, ErrorCode, Lane, NeuralModel, OutputFormat, PauseAggressiveness, RenderParams,
    SpeechModel, WarmParams,
};
use snappy_readings::Japanese;

use crate::jobs::{encode, give_back_memory, give_back_own_file, Failure};
use crate::levels::{Levels, PIECES_A_SECOND};
use crate::memory;

/// The loaded models (RNNoise has nothing to load). Each loads on first use, or ahead of it with `warm`, and stays
/// until `release`.
#[derive(Default)]
pub(crate) struct Models {
    deep_filter: Mutex<DeepFilters>,
    dpdfnet: Arc<Mutex<DpdfNets>>,
    silero: Arc<Mutex<Sileros>>,
    /// Any number of jobs use it at the same time.
    spleeter: Mutex<Option<Arc<Spleeter>>>,
    /// The same.
    dialogue: Mutex<Option<Arc<Dialogue>>>,
    /// The same. One at a time, with the file it came from: another language may need another.
    speech: Arc<Mutex<LoadedSpeech>>,
    tiny_lid: Mutex<Option<Arc<TinyLid>>>,
    /// 60 MB: given back like the models for speech. With the count of its uses.
    japanese: Arc<Mutex<(Option<Arc<Japanese>>, u64)>>,
}

/// More make Dialogue hardly faster: 2.3 s for a second of sound with one, 1.2 with four, 1.2 with eight.
const DIALOGUE_THREADS: usize = 4;
/// 30 s of speech: 1.4 s with one, 0.6 with four (TinyASR, 2027-01-02).
const SPEECH_THREADS: usize = 4;

/// A word alone is short, and a soft one is unsure: what is no speech by this is none.
const ANY_SPEECH: SileroSettings = SileroSettings {
    threshold: 0.25,
    min_silence_seconds: 0.1,
    min_speech_seconds: 0.05,
};
/// What a large model takes beyond its files: 1.7 GB for Parakeet's 0.66, 1.4 for the 0.49 of Cohere's nano, 3.1 for the
/// 2.2 of the other (30 s of speech, 2027-01-02).
const MEMORY_BESIDE_FILES: u64 = 1100 << 20;

/// A model that writes speech down and takes gigabytes is given back so long after its last use.
const KEEP_SPEECH: Duration = Duration::from_secs(120);

#[derive(Default)]
struct LoadedSpeech {
    /// With what it was asked for.
    model: Option<(SpeechModel, String, Option<CardFiles>, Speech)>,
    uses: u64,
}

/// A model that writes speech down.
#[derive(Clone)]
pub(crate) enum Speech {
    Tiny(Arc<TinyAsr>),
    Parakeet(Arc<Parakeet>),
    Cohere(Arc<Cohere>),
}

impl Speech {
    /// The words of `samples` (16 kHz, one channel); `tell` hears how much is done, from 0 to 1.
    pub(crate) fn transcribe(
        &self,
        samples: &[f32],
        language: &str,
        cancel: &AtomicI32,
        tell: &mut dyn FnMut(f64),
    ) -> Result<Vec<Word>, NeuralError> {
        match self {
            Self::Tiny(model) => model.transcribe(samples, language, cancel, tell),
            Self::Parakeet(model) => model.transcribe(samples, cancel, tell),
            Self::Cohere(model) => model.transcribe(samples, language, cancel, tell),
        }
    }
}

/// Without those of folders in it.
fn size_of_files(folder: &Path) -> std::io::Result<u64> {
    std::fs::read_dir(folder)?
        .map(|file| std::fs::metadata(file?.path()))
        .map(|of| of.map(|of| if of.is_file() { of.len() } else { 0 }))
        .sum()
}

/// Says so if the computer cannot spare what a model with files of this size takes.
fn enough_memory(files: u64) -> Result<(), Failure> {
    let needed = files + MEMORY_BESIDE_FILES;
    match memory::available() {
        Some(free) if free < needed => {
            let gb = |bytes: u64| bytes as f64 / 1e9;
            let (needed, free) = (gb(needed), gb(free));
            let text = format!("This model needs {needed:.1} GB of free memory, and {free:.1} GB are free.");
            Err(Failure::audio(text))
        }
        _ => Ok(()),
    }
}

/// A job takes a model out while it runs, so jobs at the same time have one each: a click never waits for a long
/// background job. One of each kind stays.
#[derive(Default)]
struct DeepFilters {
    idle: Vec<(bool, DeepFilter)>, // with or without the post-filter
    releases: u32,
}

/// A DPDFNet serves one clip only, so the next one loads when a clip is done.
#[derive(Default)]
struct DpdfNets {
    fresh: Option<DpdfNet>,
    releases: u32,
}

/// One with the settings of the last job.
#[derive(Default)]
struct Sileros {
    idle: Option<Silero>,
    releases: u32,
}

/// A model just loaded: it has its own copy of what it read from the engine's file.
fn unpacked<T>(model: T) -> T {
    give_back_own_file();
    model
}

impl Models {
    /// Loading holds the pool: a job that needs the model being warmed waits for it.
    pub(crate) fn take_deep_filter(&self, post_filter: bool) -> Result<(DeepFilter, u32), Failure> {
        let mut pool = self.deep_filter.lock().unwrap();
        let model = match pool.idle.iter().position(|(kind, _)| *kind == post_filter) {
            Some(index) => pool.idle.swap_remove(index).1,
            None => unpacked(DeepFilter::load(post_filter)?),
        };
        Ok((model, pool.releases))
    }

    pub(crate) fn put_back_deep_filter(&self, post_filter: bool, model: DeepFilter, releases: u32) {
        let mut pool = self.deep_filter.lock().unwrap();
        if pool.releases == releases && pool.idle.iter().all(|(kind, _)| *kind != post_filter) {
            pool.idle.push((post_filter, model));
        }
    }

    fn take_dpdfnet(&self) -> Result<(DpdfNet, u32), Failure> {
        let mut pool = self.dpdfnet.lock().unwrap();
        let model = match pool.fresh.take() {
            Some(model) => model,
            None => unpacked(DpdfNet::load()?),
        };
        Ok((model, pool.releases))
    }

    /// Loads the next one without making the finished job wait.
    fn renew_dpdfnet(&self, releases: u32) {
        let pool = self.dpdfnet.clone();
        std::thread::spawn(move || {
            let mut pool = pool.lock().unwrap();
            if pool.releases == releases && pool.fresh.is_none() {
                pool.fresh = DpdfNet::load().ok().map(unpacked); // a failure shows when the next job loads it
            }
        });
    }

    /// Silero with these settings, to be used and put back. It loads in the background, if at all.
    pub(crate) fn take_silero(&self, settings: SileroSettings) -> JoinHandle<Result<(Silero, u32), Failure>> {
        let pool = self.silero.clone();
        std::thread::spawn(move || {
            let mut pool = pool.lock().unwrap();
            let model = match pool.idle.take().filter(|model| model.settings() == settings) {
                Some(model) => model,
                None => unpacked(Silero::load(settings)?),
            };
            Ok((model, pool.releases))
        })
    }

    pub(crate) fn put_back_silero(&self, model: Silero, releases: u32) {
        let mut pool = self.silero.lock().unwrap();
        if pool.releases == releases {
            pool.idle = Some(model);
        }
    }

    fn spleeter(&self) -> Result<Arc<Spleeter>, Failure> {
        let mut loaded = self.spleeter.lock().unwrap();
        let model = match loaded.take() {
            Some(model) => model,
            None => Arc::new(unpacked(Spleeter::load()?)),
        };
        Ok(loaded.insert(model).clone())
    }

    fn dialogue(&self, file: Option<&str>) -> Result<Arc<Dialogue>, Failure> {
        let mut loaded = self.dialogue.lock().unwrap();
        let model = match loaded.take() {
            Some(model) => model,
            None => {
                let unreadable =
                    || Failure::new(ErrorCode::AudioProcessingFailed, "Dialogue's model could not be read.");
                let bytes = std::fs::read(file.ok_or_else(unreadable)?).map_err(|_| unreadable())?;
                let threads = std::thread::available_parallelism().map_or(1, |n| n.get().min(DIALOGUE_THREADS));
                Arc::new(Dialogue::load(&bytes, threads as i32)?)
            }
        };
        Ok(loaded.insert(model).clone())
    }

    /// The model that writes speech down: `file` is TinyASR's file, or the folder with the files of a larger one.
    /// `card`: to work on the graphics card.
    pub(crate) fn speech(&self, kind: SpeechModel, file: &str, card: Option<&CardFiles>) -> Result<Speech, Failure> {
        let mut loaded = self.speech.lock().unwrap();
        if let Some((.., model)) = loaded
            .model
            .as_ref()
            .filter(|(is, from, on, _)| *is == kind && from == file && on.as_ref() == card)
        {
            return Ok(model.clone());
        }
        if loaded.model.take().is_some_and(|(is, ..)| is != SpeechModel::Tinyasr) {
            give_back_memory(); // before the next one comes
        }
        let unreadable = |_| Failure::audio("The model could not be read.");
        let path = Path::new(file);
        let wanted = card.cloned();
        // On the card the encoder's numbers are twice as large, and a card without memory of its own takes the computer's.
        let fits = || {
            let files = match card {
                Some(card) => size_of_files(Path::new(&card.encoder).parent().unwrap_or(path)),
                None => size_of_files(path),
            };
            enough_memory(files.map_err(unreadable)?)
        };
        let card = card.map(|card| Card {
            encoder: PathBuf::from(&card.encoder),
            library: PathBuf::from(&card.library),
        });
        let threads = std::thread::available_parallelism().map_or(1, |n| n.get().min(SPEECH_THREADS));
        let model = match kind {
            SpeechModel::Tinyasr => {
                let bytes = std::fs::read(path).map_err(unreadable)?;
                Speech::Tiny(Arc::new(TinyAsr::load(&bytes, threads)?))
            }
            SpeechModel::Parakeet => {
                fits()?;
                Speech::Parakeet(Arc::new(Parakeet::load(path, threads, card.as_ref())?))
            }
            SpeechModel::Cohere => {
                fits()?;
                Speech::Cohere(Arc::new(Cohere::load(path, threads, card.as_ref())?))
            }
        };
        loaded.model = Some((kind, file.to_owned(), wanted, model.clone()));
        Ok(model)
    }

    /// A job with that model has ended: unless another one begins soon, its memory goes.
    pub(crate) fn speech_used(&self) {
        let mut loaded = self.speech.lock().unwrap();
        loaded.uses += 1;
        let (uses, pool) = (loaded.uses, self.speech.clone());
        std::thread::spawn(move || {
            std::thread::sleep(KEEP_SPEECH);
            let mut loaded = pool.lock().unwrap();
            if loaded.uses == uses && loaded.model.take().is_some() {
                drop(loaded);
                give_back_memory();
            }
        });
    }

    /// Whether anybody speaks, for the models that find words in any noise.
    pub(crate) fn anybody_speaks(&self, samples: &[f32], cancel: &AtomicI32) -> Result<bool, Failure> {
        let loading = self.take_silero(ANY_SPEECH);
        let (mut silero, releases) = loading.join().expect("loading Silero")?;
        let samples: Vec<i16> = samples.iter().map(|s| (s * 32768.0) as i16).collect();
        let speech = silero.speech(&samples, cancel);
        self.put_back_silero(silero, releases);
        Ok(!speech?.is_empty())
    }

    /// For a Japanese text. It is loaded in 0.3 s and given back some time after its last use.
    pub(crate) fn japanese(&self, file: &str) -> Result<Arc<Japanese>, Failure> {
        let mut loaded = self.japanese.lock().unwrap();
        let reader = match &loaded.0 {
            Some(reader) => reader.clone(),
            None => {
                let new = Japanese::load(Path::new(file))
                    .map_err(|_| Failure::audio("The Japanese dictionary could not be read."))?;
                loaded.0.insert(Arc::new(new)).clone()
            }
        };
        loaded.1 += 1;
        let (uses, pool) = (loaded.1, self.japanese.clone());
        std::thread::spawn(move || {
            std::thread::sleep(KEEP_SPEECH);
            let mut loaded = pool.lock().unwrap();
            if loaded.1 == uses && loaded.0.take().is_some() {
                drop(loaded);
                give_back_memory();
            }
        });
        Ok(reader)
    }

    pub(crate) fn tiny_lid(&self, file: &str) -> Result<Arc<TinyLid>, Failure> {
        let mut loaded = self.tiny_lid.lock().unwrap();
        if let Some(model) = loaded.as_ref() {
            return Ok(model.clone());
        }
        let bytes = std::fs::read(file).map_err(|_| Failure::audio("The model could not be read."))?;
        Ok(loaded.insert(Arc::new(TinyLid::load(&bytes)?)).clone())
    }

    pub(crate) fn warm(&self, p: &WarmParams) -> Result<(), Failure> {
        match p.model {
            NeuralModel::Standard => {
                let mut pool = self.deep_filter.lock().unwrap();
                if pool.idle.iter().all(|(kind, _)| *kind != p.post_filter) {
                    pool.idle.push((p.post_filter, DeepFilter::load(p.post_filter)?));
                }
            }
            NeuralModel::Rnnoise => {}
            NeuralModel::Dpdfnet => {
                let mut pool = self.dpdfnet.lock().unwrap();
                if pool.fresh.is_none() {
                    pool.fresh = Some(DpdfNet::load()?);
                }
            }
            NeuralModel::VoiceOnly => {
                self.spleeter()?;
            }
            NeuralModel::Dialogue => {
                self.dialogue(p.model_file.as_deref())?;
            }
            NeuralModel::Tinyasr | NeuralModel::Parakeet | NeuralModel::Cohere => {
                let kind = match p.model {
                    NeuralModel::Parakeet => SpeechModel::Parakeet,
                    NeuralModel::Cohere => SpeechModel::Cohere,
                    _ => SpeechModel::Tinyasr,
                };
                let file = p.model_file.as_deref();
                self.speech(
                    kind,
                    file.ok_or_else(|| Failure::audio("The model could not be read."))?,
                    None,
                )?;
            }
            NeuralModel::SileroVad => {
                let mut pool = self.silero.lock().unwrap();
                if pool.idle.is_none() {
                    let normal = PauseAggressiveness::Normal.level();
                    pool.idle = Some(Silero::load(SileroSettings {
                        threshold: normal.silero_threshold,
                        min_silence_seconds: normal.silero_min_silence_seconds,
                        min_speech_seconds: normal.silero_min_speech_seconds,
                    })?);
                }
            }
        }
        Ok(())
    }

    /// A model in use goes when its job ends.
    pub(crate) fn release(&self) {
        let mut pool = self.deep_filter.lock().unwrap();
        pool.idle.clear();
        pool.releases += 1;
        let mut pool = self.dpdfnet.lock().unwrap();
        pool.fresh = None;
        pool.releases += 1;
        let mut pool = self.silero.lock().unwrap();
        pool.idle = None;
        pool.releases += 1;
        *self.spleeter.lock().unwrap() = None;
        *self.dialogue.lock().unwrap() = None;
        self.speech.lock().unwrap().model = None;
        *self.tiny_lid.lock().unwrap() = None;
    }

    pub(crate) fn loaded(&self) -> Vec<NeuralModel> {
        let standard = !self.deep_filter.lock().unwrap().idle.is_empty();
        let dpdfnet = self.dpdfnet.lock().unwrap().fresh.is_some();
        let silero = self.silero.lock().unwrap().idle.is_some();
        let spleeter = self.spleeter.lock().unwrap().is_some();
        let dialogue = self.dialogue.lock().unwrap().is_some();
        let speech = self.speech.lock().unwrap().model.as_ref().map(|(kind, ..)| *kind);
        let loaded = [
            (standard, NeuralModel::Standard),
            (dpdfnet, NeuralModel::Dpdfnet),
            (spleeter, NeuralModel::VoiceOnly),
            (dialogue, NeuralModel::Dialogue),
            (silero, NeuralModel::SileroVad),
            (speech == Some(SpeechModel::Tinyasr), NeuralModel::Tinyasr),
            (speech == Some(SpeechModel::Parakeet), NeuralModel::Parakeet),
            (speech == Some(SpeechModel::Cohere), NeuralModel::Cohere),
        ];
        loaded.iter().filter(|(is, _)| *is).map(|(_, model)| *model).collect()
    }
}

impl From<NeuralError> for Failure {
    fn from(error: NeuralError) -> Self {
        let code = match error {
            NeuralError::Cancelled => ErrorCode::Cancelled,
            NeuralError::TooShort | NeuralError::NoSpeech | NeuralError::VoiceLost | NeuralError::Failed(_) => {
                ErrorCode::AudioProcessingFailed
            }
        };
        Failure {
            voice_lost: error == NeuralError::VoiceLost,
            ..Failure::new(code, error.to_string())
        }
    }
}

/// The file between the first two stages, removed when the job ends in any way.
struct Prepared(PathBuf);

impl Drop for Prepared {
    fn drop(&mut self) {
        let _ = std::fs::remove_file(&self.0);
    }
}

pub(crate) struct Denoised {
    pub(crate) output: PathBuf,
    pub(crate) format: String,
    /// The original's noise removal command.
    pub(crate) command: Vec<String>,
    pub(crate) model_ms: f64,
}

/// The output format of DeepFilterNet's 16-bit mono result: the original probed that WAV, so it asked lossy encoders for
/// the WAV's own 768 kbit/s. MP3 and AAC take their highest rate then. Vorbis and Opus refuse it, so the original could
/// not denoise Ogg files; they get the codec the source has, at the 128 kbit/s the original used for an unknown rate.
fn deep_filter_policy(p: &RenderParams, source: &SourceMeta, sample_rate: u32) -> OutputPolicy {
    let result = SourceMeta {
        visible_format: source.visible_format.clone(),
        codec: source.codec.clone(),
        sample_rate: Some(sample_rate),
        channels: Some(1),
        bit_rate: Some(u64::from(sample_rate) * 16),
        bits_per_raw_sample: None,
        sample_fmt: Some("s16".to_owned()),
    };
    let policy = resolve_output_policy(p.format, &result);
    if matches!(policy.encoder.as_str(), "libvorbis" | "libopus") {
        let unknown_rate = SourceMeta {
            bit_rate: None,
            ..result
        };
        return resolve_output_policy(p.format, &unknown_rate);
    }
    policy
}

/// What removes the noise, with its settings.
#[derive(Clone, Copy)]
pub(crate) struct Tool<'a> {
    pub(crate) algorithm: DenoiseAlgorithm,
    /// DeepFilterNet's.
    pub(crate) post_filter: bool,
    /// DPDFNet's.
    pub(crate) limit_db: f64,
    /// Dialogue's.
    pub(crate) model_file: Option<&'a str>,
    /// Dialogue's: also a sound that much of the voice is missing from.
    pub(crate) anyway: bool,
    /// The voice is as loud as in the source, which most models make quieter.
    pub(crate) keep_loudness: bool,
    /// Hears how much of a long job is done: the add-on ends one that says nothing for 20 minutes.
    pub(crate) on_part: &'a dyn Fn(f64),
}

/// The original's command lines, the names of the files between them, and how the result is encoded.
struct Stages {
    rate: u32,
    channels: u16,
    /// Absent for DPDFNet, whose program read the source itself.
    prepare: Option<Vec<String>>,
    command: Vec<String>,
    clean: PathBuf,
    raw: bool, // `clean` is headerless samples
    policy: OutputPolicy,
}

pub(crate) fn argv(args: &[&str]) -> Vec<String> {
    args.iter().map(|&arg| arg.to_owned()).collect()
}

impl Stages {
    fn new(p: &RenderParams, source: &SourceMeta, tool: Tool<'_>) -> Self {
        let named = |name: &str| Path::new(&p.output_dir).join(format!("{}_{name}", p.output_stem));
        // The source's own rate, channels and bitrate.
        let kept = || resolve_output_policy(p.format, source);
        let from_source = ["ffmpeg", "-y", "-i", &p.source, "-vn"];
        match tool.algorithm {
            DenoiseAlgorithm::Standard => {
                let noisy = text(&named("input_48k_mono.wav"));
                let prepare = [
                    &from_source[..],
                    &["-codec:a", "pcm_s16le", "-ar", "48000", "-ac", "1", &noisy],
                ]
                .concat();
                let flags: &[&str] = if tool.post_filter { &["-D", "--pf"] } else { &["-D"] };
                Stages {
                    rate: DeepFilter::SAMPLE_RATE,
                    channels: 1,
                    prepare: Some(argv(&prepare)),
                    command: argv(&[&["deep-filter"], flags, &["-o", &p.output_dir, &noisy]].concat()),
                    clean: named("cleaned.wav"),
                    raw: false,
                    policy: deep_filter_policy(p, source, DeepFilter::SAMPLE_RATE),
                }
            }
            DenoiseAlgorithm::Rnnoise => {
                let (noisy, clean) = (text(&named("input_48k_mono.s16le")), named("denoised.s16le"));
                let raw = [
                    "-ac",
                    "1",
                    "-ar",
                    "48000",
                    "-f",
                    "s16le",
                    "-codec:a",
                    "pcm_s16le",
                    &noisy,
                ];
                let command = ["rnnoise-cli", "denoise", "--input", &noisy, "--output", &text(&clean)];
                Stages {
                    rate: RNNOISE_SAMPLE_RATE,
                    channels: 1,
                    prepare: Some(argv(&[&from_source[..], &raw].concat())),
                    command: argv(&command),
                    clean,
                    raw: true,
                    policy: kept(),
                }
            }
            DenoiseAlgorithm::Dpdfnet => {
                let (clean, limit) = (named("denoised.wav"), tool.limit_db.to_string());
                let command = [
                    "dpdfnet",
                    "enhance",
                    "--attn-limit-db",
                    &limit,
                    &p.source,
                    &text(&clean),
                ];
                Stages {
                    rate: DpdfNet::SAMPLE_RATE,
                    channels: 1,
                    prepare: None,
                    command: argv(&command),
                    clean,
                    raw: false,
                    policy: kept(),
                }
            }
            DenoiseAlgorithm::Dialogue => {
                let (mixed, clean) = (text(&named("input_48k_mono.wav")), named("speech.wav"));
                let mono = ["-ac", "1", "-ar", "48000", "-codec:a", "pcm_s16le", &mixed];
                Stages {
                    rate: Dialogue::SAMPLE_RATE,
                    channels: 1,
                    prepare: Some(argv(&[&from_source[..], &mono].concat())),
                    command: argv(&["bandit-v2", "speech", &mixed, &text(&clean)]),
                    clean,
                    raw: false,
                    policy: kept(),
                }
            }
            DenoiseAlgorithm::VoiceOnly => {
                let (mixed, clean) = (text(&named("input_44k_stereo.wav")), named("vocals.wav"));
                let stereo = ["-ac", "2", "-ar", "44100", "-codec:a", "pcm_s16le", &mixed];
                let command = [
                    "sherpa-spleeter",
                    "--spleeter-vocals=vocals.fp16.onnx",
                    "--spleeter-accompaniment=accompaniment.fp16.onnx",
                    &format!("--input-wav={mixed}"),
                    &format!("--output-vocals-wav={}", text(&clean)),
                    &format!("--output-accompaniment-wav={}", text(&named("accompaniment.wav"))),
                    "--num-threads=1",
                ];
                Stages {
                    rate: Spleeter::SAMPLE_RATE,
                    channels: 2,
                    prepare: Some(argv(&[&from_source[..], &stereo].concat())),
                    command: argv(&command),
                    clean,
                    raw: false,
                    policy: kept(),
                }
            }
        }
    }

    fn encode_command(&self, output: &Path, gain: f64) -> Vec<String> {
        let rate = self.rate.to_string();
        let raw = ["-f", "s16le", "-ar", &rate, "-ac", "1"];
        let mut command = argv(&["ffmpeg", "-y"]);
        command.extend(argv(if self.raw { &raw } else { &[] }));
        command.extend(argv(&["-i", &text(&self.clean), "-vn"]));
        if gain != 1.0 {
            command.extend(argv(&["-af", &format!("volume={:.1}dB", 20.0 * gain.log10())]));
        }
        command.extend(self.policy.codec_args.iter().cloned());
        command.push(text(output));
        command
    }
}

pub(crate) type Sink<'a> = &'a mut dyn FnMut(&[i16]);

pub(crate) fn denoise(
    p: &RenderParams,
    source: &SourceMeta,
    tool: Tool<'_>,
    lane: Lane,
    models: &Models,
    cancel: &AtomicI32,
    announce: &dyn Fn(&[String]),
) -> Result<Denoised, Failure> {
    let stages = Stages::new(p, source, tool);
    announce(stages.prepare.as_ref().unwrap_or(&stages.command));
    let prepared = Path::new(&p.output_dir).join(format!("{}_noisy.wav", p.output_stem));
    let form = (stages.rate, stages.channels);
    let source_channels = source.channels;
    let source = Path::new(&p.source);
    let samples = || {
        let samples = prepare(source, &prepared, form, cancel)?;
        announce(&stages.command);
        Ok::<_, Failure>(samples)
    };

    let policy = &stages.policy;
    let output = Path::new(&p.output_dir).join(format!("{}{}", p.output_stem, policy.extension));
    let gain = Cell::new(1.0);
    let encoding = || announce(&stages.encode_command(&output, gain.get()));
    // On its way to two channels FFmpeg takes 3 dB from a mono source, and does not give them back on the way out.
    let halved = stages.channels == 2 && source_channels == Some(1);
    let scale = if halved { std::f64::consts::SQRT_2 } else { 1.0 };
    let louder = |before: &[i16], clean: &mut [i16], late| {
        gain.set(as_loud(before, scale, clean, late, form.0 * u32::from(form.1)));
    };
    let encoder = |reader: &mut Reader<'_>| encode(&stages.clean, Some(reader), &output, "anull", policy, cancel);
    let model_ms = match tool.algorithm {
        DenoiseAlgorithm::Standard => {
            let noisy = samples()?;
            let (model, releases) = models.take_deep_filter(tool.post_filter)?;
            let clean = |sink: Sink<'_>| {
                let result = model.clean(&noisy, cancel, sink);
                models.put_back_deep_filter(tool.post_filter, model, releases);
                result
            };
            let level = |clean: &mut Vec<i16>| louder(&noisy, clean, 0);
            run(form, clean, tool.keep_loudness.then_some(&level), encoder, &encoding)?
        }
        DenoiseAlgorithm::Rnnoise => {
            let noisy = samples()?;
            let clean = |sink: Sink<'_>| rnnoise(&noisy, cancel, sink);
            let level = |clean: &mut Vec<i16>| louder(&noisy, clean, RNNOISE_LATE);
            run(form, clean, tool.keep_loudness.then_some(&level), encoder, &encoding)?
        }
        DenoiseAlgorithm::Dpdfnet => {
            let noisy = prepare_floats(source, &prepared, cancel)?;
            let (model, releases) = models.take_dpdfnet()?;
            let clean = |sink: Sink<'_>| model.clean(&noisy, tool.limit_db, cancel, sink);
            let before: Vec<i16> = noisy.iter().map(|s| (s * 32_768.0) as i16).collect();
            let level = |clean: &mut Vec<i16>| louder(&before, clean, 0);
            let result = run(form, clean, tool.keep_loudness.then_some(&level), encoder, &encoding);
            models.renew_dpdfnet(releases);
            result?
        }
        DenoiseAlgorithm::VoiceOnly => {
            let mixed = samples()?;
            let model = models.spleeter()?;
            let at_once = lane == Lane::Interactive; // several files at once are enough in the background
            let separate = |sink: Sink<'_>| model.separate(&mixed, at_once, cancel, sink);
            let level = |clean: &mut Vec<i16>| louder(&mixed, clean, 0);
            run(form, separate, tool.keep_loudness.then_some(&level), encoder, &encoding)?
        }
        DenoiseAlgorithm::Dialogue => {
            let mixed = samples()?;
            let model = models.dialogue(tool.model_file)?;
            let extract = |sink: Sink<'_>| {
                let mut done = 0;
                let result = model.extract(&mixed, cancel, &mut |piece| {
                    sink(piece);
                    done += piece.len();
                    (tool.on_part)(done as f64 / mixed.len() as f64);
                });
                match result {
                    Err(NeuralError::VoiceLost) if tool.anyway => Ok(()),
                    result => result,
                }
            };
            let level = |clean: &mut Vec<i16>| louder(&mixed, clean, 0);
            run(form, extract, tool.keep_loudness.then_some(&level), encoder, &encoding)?
        }
    };
    Ok(Denoised {
        output,
        format: stages.policy.format,
        command: stages.command,
        model_ms,
    })
}

/// Gives `sink` the sound a pause detector hears, cleaned with DPDFNet as its program did, at `DpdfNet::SAMPLE_RATE`;
/// returns the model's time. `scratch` is a file it may use.
pub(crate) fn clean_for_detection(
    source: &Path,
    scratch: &Path,
    limit_db: f64,
    models: &Models,
    cancel: &AtomicI32,
    sink: Sink<'_>,
) -> Result<f64, Failure> {
    let noisy = prepare_floats(source, scratch, cancel)?;
    let (model, releases) = models.take_dpdfnet()?;
    let started = Instant::now();
    let result = model.clean(&noisy, limit_db, cancel, sink);
    let model_ms = started.elapsed().as_secs_f64() * 1000.0;
    models.renew_dpdfnet(releases);
    result?;
    Ok(model_ms)
}

/// The source as the models want it, 16 bits and the channels in turn. It passes through a WAV at `file`, as in the
/// original.
pub(crate) fn prepare(
    source: &Path,
    file: &Path,
    (rate, channels): (u32, u16),
    cancel: &AtomicI32,
) -> Result<Vec<i16>, Failure> {
    let file = Prepared(file.to_owned());
    write_wav(source, &file.0, (rate, channels, None), "anull", cancel)?;
    let unreadable = || Failure::new(ErrorCode::AudioProcessingFailed, "Could not prepare the audio.");
    let bytes = std::fs::read(&file.0).map_err(|_| unreadable())?;
    let samples = wav_data(&bytes).ok_or_else(unreadable)?;
    Ok(samples
        .as_chunks::<2>()
        .0
        .iter()
        .map(|s| i16::from_le_bytes(*s))
        .collect())
}

/// The source as DPDFNet wants it: one channel of floats.
///
/// Its program asked ffmpeg for floats, and ffmpeg mixes channels down to floats without lowering their level: a stereo
/// clip with the same sound on both sides comes out 3 dB louder and may go over full scale (the encoder's way back to
/// stereo takes the 3 dB off again). So the mix happens in floats here too, and the 24-bit file has room for it.
fn prepare_floats(source: &Path, file: &Path, cancel: &AtomicI32) -> Result<Vec<f32>, Failure> {
    let rate = DpdfNet::SAMPLE_RATE;
    let mix = format!("aformat=sample_fmts=fltp:sample_rates={rate}:channel_layouts=mono,volume=0.125");
    let file = Prepared(file.to_owned());
    write_wav(source, &file.0, (rate, 1, Some(24)), &mix, cancel)?;
    let samples = snappy_media::decode(&file.0, cancel)?.channels.swap_remove(0);
    Ok(samples.iter().map(|s| (s * 8.0) as f32).collect())
}

fn write_wav(
    source: &Path,
    file: &Path,
    (rate, channels, bits): (u32, u16, Option<u32>),
    filters: &str,
    cancel: &AtomicI32,
) -> Result<(), Failure> {
    let wav = SourceMeta {
        sample_rate: Some(rate),
        channels: Some(channels.into()),
        bits_per_raw_sample: bits,
        ..SourceMeta::default()
    };
    let policy = resolve_output_policy(OutputFormat::Wav, &wav);
    encode(source, None, file, filters, &policy, cancel)
}

/// The samples in a WAV file: its chunk "data".
fn wav_data(bytes: &[u8]) -> Option<&[u8]> {
    let mut rest = bytes.get(12..)?;
    loop {
        let (name, size) = (rest.get(..4)?, rest.get(4..8)?);
        let size = u32::from_le_bytes(size.try_into().ok()?) as usize;
        let chunk = &rest[8..];
        if name == b"data" {
            return Some(&chunk[..size.min(chunk.len())]);
        }
        rest = chunk.get(size + size % 2..)?;
    }
}

/// RNNoise's sound comes this many samples after the source's.
const RNNOISE_LATE: usize = 960;
/// Makes the voice in `clean`, of `a_second` numbers a second, as loud as it is in the source, `before` times `scale`;
/// returns the gain (levels.rs).
fn as_loud(before: &[i16], scale: f64, clean: &mut [i16], late: usize, a_second: u32) -> f64 {
    let piece = (a_second / PIECES_A_SECOND) as usize;
    let mut levels = Levels::default();
    for (before, now) in before
        .chunks(piece)
        .zip(clean.get(late..).unwrap_or_default().chunks(piece))
    {
        let (mut source, mut power, mut shared, mut peak) = (0i64, 0i64, 0i64, 0i32);
        for (before, now) in before.iter().zip(now) {
            let (before, now) = (i32::from(*before), i32::from(*now));
            source += i64::from(before * before);
            power += i64::from(now * now);
            shared += i64::from(before * now);
            peak = peak.max(now.abs());
        }
        levels.add(
            source as f64 * scale * scale,
            power as f64,
            shared as f64 * scale,
            f64::from(peak) / 32_768.0,
        );
    }
    let gain = levels.gain();
    for sample in clean {
        *sample = (f64::from(*sample) * gain).round() as i16; // a number too large stays the largest
    }
    gain
}

/// Changes the whole sound before it is encoded.
type Level<'a> = &'a dyn Fn(&mut Vec<i16>);

/// Encodes the model's sound while the model makes it, so that the encoder's time is not added to the model's (P4).
/// With `level`, which needs the whole sound, the encoder comes after the model, on the thread that the model has kept
/// fast: on one that has slept until then it takes longer.
/// Calls `encoding` when only the encoder is left; returns the model's time.
fn run(
    (rate, channels): (u32, u16),
    model: impl FnOnce(Sink<'_>) -> Result<(), NeuralError>,
    level: Option<Level<'_>>,
    encoder: impl FnOnce(&mut Reader<'_>) -> Result<(), Failure> + Send,
    encoding: &dyn Fn(),
) -> Result<f64, Failure> {
    let (pieces, queue) = mpsc::channel::<Vec<u8>>();
    let _ = pieces.send(wav_header(rate, channels, None));
    let failed = AtomicBool::new(false);
    let mut read = pieces_reader(queue, &failed);
    if let Some(level) = level {
        let started = Instant::now();
        let mut whole = Vec::new();
        model(&mut |piece| whole.extend_from_slice(piece))?;
        let model_ms = started.elapsed().as_secs_f64() * 1000.0;
        level(&mut whole);
        let _ = pieces.send(whole.iter().flat_map(|s| s.to_le_bytes()).collect());
        drop(pieces);
        encoding();
        encoder(&mut read)?;
        return Ok(model_ms);
    }
    let (cleaned, model_ms, encoded) = std::thread::scope(|scope| {
        let encoder = scope.spawn(move || encoder(&mut read));
        let started = Instant::now();
        let result = model(&mut |piece| {
            let _ = pieces.send(piece.iter().flat_map(|s| s.to_le_bytes()).collect());
        });
        let model_ms = started.elapsed().as_secs_f64() * 1000.0;
        failed.store(result.is_err(), Ordering::SeqCst);
        drop(pieces);
        encoding();
        (result, model_ms, encoder.join().expect("encoder thread"))
    });
    cleaned?;
    encoded?;
    Ok(model_ms)
}

/// Reads the pieces one after the other, waiting for each; stops the encoder when the model `failed`.
pub(crate) fn pieces_reader(
    queue: Receiver<Vec<u8>>,
    failed: &AtomicBool,
) -> impl FnMut(&mut [u8]) -> Option<usize> + Send + '_ {
    let (mut piece, mut read) = (Vec::new(), 0);
    move |buf| {
        while read == piece.len() {
            match queue.recv() {
                Ok(next) => (piece, read) = (next, 0),
                Err(_) if failed.load(Ordering::SeqCst) => return None,
                Err(_) => return Some(0),
            }
        }
        let count = buf.len().min(piece.len() - read);
        buf[..count].copy_from_slice(&piece[read..read + count]);
        read += count;
        Some(count)
    }
}

pub(crate) fn text(path: &Path) -> String {
    path.to_string_lossy().into_owned()
}

/// A 16-bit mono WAV.
pub(crate) fn wav(sample_rate: u32, samples: &[i16]) -> Vec<u8> {
    let mut bytes = wav_header(sample_rate, 1, Some(samples.len() as u32 * 2));
    bytes.extend(samples.iter().flat_map(|s| s.to_le_bytes()));
    bytes
}

/// The header of a 16-bit WAV; without the length of its samples, as ffmpeg writes it to a pipe.
pub(crate) fn wav_header(sample_rate: u32, channels: u16, data_bytes: Option<u32>) -> Vec<u8> {
    let mut bytes = Vec::with_capacity(44);
    bytes.extend(b"RIFF");
    bytes.extend(data_bytes.map_or(u32::MAX, |data| 36 + data).to_le_bytes());
    bytes.extend(b"WAVEfmt ");
    bytes.extend(16u32.to_le_bytes());
    bytes.extend(1u16.to_le_bytes()); // PCM
    bytes.extend(channels.to_le_bytes());
    bytes.extend(sample_rate.to_le_bytes());
    bytes.extend((sample_rate * u32::from(channels) * 2).to_le_bytes());
    bytes.extend((channels * 2).to_le_bytes());
    bytes.extend(16u16.to_le_bytes());
    bytes.extend(b"data");
    bytes.extend(data_bytes.unwrap_or(u32::MAX).to_le_bytes());
    bytes
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_prepared_wav_has_the_bits_it_was_asked_for() {
        let source = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../../tests/e2e/fixtures/audio/forvo_Vertrag.ogg");
        for (bits, want) in [(None, 16), (Some(24), 24)] {
            let file = Prepared(std::env::temp_dir().join(format!("snappy-bits-{}-{want}.wav", std::process::id())));
            assert!(write_wav(&source, &file.0, (48_000, 1, bits), "anull", &AtomicI32::new(0)).is_ok());
            let wav = std::fs::read(&file.0).unwrap();
            assert_eq!((&wav[12..16], wav[34]), (&b"fmt "[..], want));
        }
    }
}
