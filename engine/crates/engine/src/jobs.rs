//! Lanes, cancellation and the methods.

use std::collections::{HashMap, VecDeque};
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicI32, AtomicU64, Ordering};
use std::sync::{Arc, Condvar, Mutex, OnceLock};
use std::time::{Instant, SystemTime};

use serde_json::{json, Value};
use snappy_media::{MediaError, Reader, RenderSpec};
use snappy_ops::{
    duration_ms_from_us, edit_filter_chain, region_filter_graph, resolve_output_policy, size_reduction_policy,
    visible_extension, Edit, OutputPolicy, SourceMeta,
};
use snappy_protocol::{
    AnalyzeParams, Control, ControlKind, ErrorCode, Lane, Method, ProbeParams, ProbeResult, ReadingsParams,
    RenderParams, RenderResult, Request, SpokenLanguageParams, StatsResult, Step, SvgParams, TranscribeParams,
    WarmParams,
};

use crate::analysis::{analyze, svg, Analyses};
use crate::declick::{settings, without_clicks};
use crate::denoise::{denoise, Models, Tool};
use crate::dereverb::without_echo;
use crate::export::export;
use crate::health::health;
use crate::hum::pitch_hum;
use crate::levels::{too_loud, wanted_db, LOUD_DB};
use crate::loudness::level;
use crate::pauses::shorten_pauses;
use crate::transcribe::{readings, spoken_language, transcribe};
use crate::{emit_error, emit_ok, emit_progress};

type Cancel = Arc<AtomicI32>;

pub(crate) struct Failure {
    pub(crate) code: ErrorCode,
    pub(crate) message: String,
    /// Not an error: the job would not have improved the file. Batch counts it as skipped.
    pub(crate) unchanged: bool,
    /// Dialogue lost much of the voice; the user may want its sound all the same (SPEC C79).
    pub(crate) voice_lost: bool,
}

impl Failure {
    pub(crate) fn new(code: ErrorCode, message: impl Into<String>) -> Self {
        Self {
            code,
            message: message.into(),
            unchanged: false,
            voice_lost: false,
        }
    }

    pub(crate) fn unchanged(message: impl Into<String>) -> Self {
        Self {
            unchanged: true,
            ..Self::audio(message)
        }
    }

    pub(crate) fn audio(message: impl Into<String>) -> Self {
        Self::new(ErrorCode::AudioProcessingFailed, message)
    }
}

impl From<MediaError> for Failure {
    fn from(error: MediaError) -> Self {
        match error {
            MediaError::Cancelled => Failure::new(ErrorCode::Cancelled, "cancelled"),
            MediaError::Failed(message) => Failure::new(ErrorCode::AudioProcessingFailed, message),
        }
    }
}

#[derive(Default)]
struct State {
    cancels: HashMap<u64, Cancel>,
    latest_for_key: HashMap<String, u64>,
}

/// What every job shares: the running count and the caches.
#[derive(Default)]
pub(crate) struct Shared {
    running: AtomicU64,
    alive: OnceLock<std::thread::Thread>, // says that the engine is, while jobs run
    pub(crate) probes: ProbeCache,
    pub(crate) analyses: Analyses,
    models: Models,
}

pub struct Scheduler {
    state: Arc<Mutex<State>>,
    background: Arc<Queue<(Request, Cancel)>>,
    shared: Arc<Shared>,
}

/// The most background jobs at once, whatever the add-on asks for.
const MOST_WORKERS: usize = 16;

/// What waits for the background lane, of which at most ``wanted`` run at once. That can change at any time.
struct Queue<T> {
    lane: Mutex<BackgroundLane<T>>,
    changed: Condvar,
}

struct BackgroundLane<T> {
    waiting: VecDeque<T>,
    running: usize,
    wanted: usize,
    threads: usize,
}

impl<T: Send + 'static> Queue<T> {
    fn new() -> Self {
        Self {
            lane: Mutex::new(BackgroundLane {
                waiting: VecDeque::new(),
                running: 0,
                wanted: 0,
                threads: 0,
            }),
            changed: Condvar::new(),
        }
    }

    fn push(&self, job: T) {
        self.lane.lock().unwrap().waiting.push_back(job);
        self.changed.notify_one();
    }

    /// From now on at most ``wanted`` jobs start side by side. A thread that is too many only waits.
    fn work(self: &Arc<Self>, wanted: usize, job: impl Fn(T) + Clone + Send + 'static) {
        let mut lane = self.lane.lock().unwrap();
        lane.wanted = wanted.clamp(1, MOST_WORKERS);
        while lane.threads < lane.wanted {
            lane.threads += 1;
            let (queue, job) = (self.clone(), job.clone());
            std::thread::Builder::new()
                .name("background".into())
                .spawn(move || {
                    yield_to_others();
                    loop {
                        job(queue.next());
                        queue.lane.lock().unwrap().running -= 1;
                        queue.changed.notify_one();
                    }
                })
                .expect("background thread");
        }
        drop(lane);
        self.changed.notify_all();
    }

    fn next(&self) -> T {
        let lane = self.lane.lock().unwrap();
        let blocked = |lane: &mut BackgroundLane<T>| lane.waiting.is_empty() || lane.running >= lane.wanted;
        let mut lane = self.changed.wait_while(lane, blocked).unwrap();
        lane.running += 1;
        lane.waiting.pop_front().expect("one waits")
    }
}

impl Scheduler {
    pub fn new() -> Self {
        let scheduler = Self {
            state: Arc::new(Mutex::new(State::default())),
            background: Arc::new(Queue::new()),
            shared: Arc::new(Shared::default()),
        };
        let shared = Arc::clone(&scheduler.shared);
        let alive = crate::alive::watch(move || shared.running.load(Ordering::SeqCst) > 0);
        let _ = scheduler.shared.alive.set(alive);
        scheduler.set_workers(background_workers(std::env::var("SNAPPY_BACKGROUND_WORKERS").ok()));
        scheduler
    }

    fn set_workers(&self, wanted: usize) {
        let (state, shared) = (self.state.clone(), self.shared.clone());
        let job = move |(request, cancel)| run(&state, &shared, request, cancel);
        self.background.work(wanted, job);
    }

    pub fn submit(&self, request: Request) {
        let cancel: Cancel = Arc::new(AtomicI32::new(0));
        {
            let mut state = self.state.lock().unwrap();
            state.cancels.insert(request.id, cancel.clone());
            if request.lane == Lane::Interactive {
                if let Some(key) = &request.key {
                    if let Some(older) = state.latest_for_key.insert(key.clone(), request.id) {
                        if let Some(flag) = state.cancels.get(&older) {
                            flag.store(1, Ordering::SeqCst);
                        }
                    }
                }
            }
        }
        match request.lane {
            Lane::Background => {
                self.background.push((request, cancel));
            }
            Lane::Interactive => {
                let (state, shared) = (self.state.clone(), self.shared.clone());
                std::thread::Builder::new()
                    .name(format!("job-{}", request.id))
                    .spawn(move || run(&state, &shared, request, cancel))
                    .expect("job thread");
            }
        }
    }

    /// Returns false when the engine should exit.
    pub fn control(&self, control: &Control) -> bool {
        match control.control {
            ControlKind::Shutdown => false,
            ControlKind::Release => {
                self.shared.models.release();
                give_back_memory();
                true
            }
            ControlKind::Workers => {
                if let Some(count) = control.count {
                    self.set_workers(count);
                }
                true
            }
            ControlKind::Cancel => {
                if let Some(id) = control.id {
                    if let Some(flag) = self.state.lock().unwrap().cancels.get(&id) {
                        flag.store(1, Ordering::SeqCst);
                    }
                }
                true
            }
        }
    }
}

/// Gives this thread, and on Linux those it starts, a lower priority.
fn yield_to_others() {
    #[cfg(target_os = "linux")]
    // SAFETY: no conditions; 0 is the calling thread.
    unsafe {
        libc::setpriority(libc::PRIO_PROCESS, 0, 10);
    }
    #[cfg(target_os = "macos")]
    // SAFETY: no conditions; it is about the calling thread.
    unsafe {
        libc::pthread_set_qos_class_self_np(libc::qos_class_t::QOS_CLASS_UTILITY, 0);
    }
    #[cfg(windows)]
    // SAFETY: no conditions; the pseudo handle is the calling thread.
    unsafe {
        windows::SetThreadPriority(windows::GetCurrentThread(), windows::THREAD_PRIORITY_BELOW_NORMAL);
    }
}

/// How many background jobs run at once (SPEC §5.1): the add-on says it.
fn background_workers(asked: Option<String>) -> usize {
    asked.and_then(|n| n.parse().ok()).unwrap_or(1).max(1)
}

fn run(state: &Mutex<State>, shared: &Shared, request: Request, cancel: Cancel) {
    shared.running.fetch_add(1, Ordering::SeqCst);
    if let Some(alive) = shared.alive.get() {
        alive.unpark();
    }
    let id = request.id;
    let result = if cancel.load(Ordering::SeqCst) != 0 {
        Err(Failure::new(ErrorCode::Cancelled, "cancelled"))
    } else {
        dispatch(&request, &cancel, shared)
    };
    {
        let mut state = state.lock().unwrap();
        state.cancels.remove(&id);
        if let Some(key) = &request.key {
            if state.latest_for_key.get(key) == Some(&id) {
                state.latest_for_key.remove(key);
            }
        }
    }
    shared.running.fetch_sub(1, Ordering::SeqCst);
    match result {
        Ok(ok) => emit_ok(id, ok),
        Err(failure) => {
            let detail = if failure.voice_lost {
                Some(json!({"voice_lost": true}))
            } else {
                failure.unchanged.then(|| json!({"unchanged": true}))
            };
            emit_error(id, failure.code, failure.message, detail)
        }
    }
}

fn params<T: serde::de::DeserializeOwned>(value: &Value) -> Result<T, Failure> {
    serde_json::from_value(value.clone()).map_err(|e| Failure::new(ErrorCode::Protocol, format!("invalid params: {e}")))
}

fn dispatch(request: &Request, cancel: &AtomicI32, shared: &Shared) -> Result<Value, Failure> {
    match request.method {
        Method::Probe => {
            let p: ProbeParams = params(&request.params)?;
            Ok(json!(shared.probes.get(Path::new(&p.path))?.result))
        }
        Method::Render => {
            let p: RenderParams = params(&request.params)?;
            Ok(json!(render(request.id, request.lane, &p, cancel, shared)?))
        }
        Method::Analyze => {
            let p: AnalyzeParams = params(&request.params)?;
            Ok(json!(analyze(&p, cancel, &shared.probes, &shared.analyses)?))
        }
        Method::Svg => {
            let p: SvgParams = params(&request.params)?;
            Ok(json!(svg(&p, cancel, &shared.probes, &shared.analyses)?))
        }
        Method::Export => {
            export(&params(&request.params)?, cancel)?;
            Ok(json!({}))
        }
        Method::Transcribe => {
            let p: TranscribeParams = params(&request.params)?;
            let tell = |fraction: f64| emit_progress(request.id, json!({ "fraction": fraction }));
            Ok(json!(transcribe(&p, request.id, &shared.models, cancel, &tell)?))
        }
        Method::SpokenLanguage => {
            let p: SpokenLanguageParams = params(&request.params)?;
            Ok(json!(spoken_language(&p, request.id, &shared.models, cancel)?))
        }
        Method::Readings => {
            let p: ReadingsParams = params(&request.params)?;
            Ok(json!(readings(&p, &shared.models)?))
        }
        Method::Warm => {
            let p: WarmParams = params(&request.params)?;
            shared.models.warm(&p)?;
            Ok(json!({}))
        }
        Method::Stats => Ok(json!(StatsResult {
            rss_bytes: rss_bytes(),
            jobs_running: shared.running.load(Ordering::SeqCst) - 1,
            models: shared.models.loaded(),
        })),
        Method::Health => Ok(json!(health(request.id, cancel)?)),
    }
}

#[derive(Clone)]
pub(crate) struct Probed {
    pub(crate) result: ProbeResult,
    pub(crate) meta: SourceMeta,
}

pub(crate) fn probe(path: &Path) -> Result<Probed, Failure> {
    if !path.is_file() {
        return Err(Failure::new(
            ErrorCode::MediaMissing,
            format!("Audio file not found: {}", path.display()),
        ));
    }
    let probe = snappy_media::probe(path)?;
    let Some(duration_us) = probe.duration_us else {
        return Err(Failure::new(
            ErrorCode::AudioProcessingFailed,
            "Could not parse audio duration.",
        ));
    };
    if !probe.has_audio {
        return Err(Failure::new(
            ErrorCode::AudioProcessingFailed,
            "Could not inspect audio stream metadata.",
        ));
    }
    let positive_u32 = |v: i32| u32::try_from(v).ok().filter(|v| *v > 0);
    let text = |v: &str| (!v.is_empty()).then(|| v.to_owned());
    let result = ProbeResult {
        duration_ms: duration_ms_from_us(duration_us),
        codec: text(&probe.codec),
        sample_rate: positive_u32(probe.sample_rate),
        channels: positive_u32(probe.channels),
        bit_rate: u64::try_from(probe.bit_rate).ok().filter(|v| *v > 0),
        bits_per_raw_sample: positive_u32(probe.bits_per_raw_sample),
        sample_fmt: text(&probe.sample_fmt),
    };
    let meta = SourceMeta {
        visible_format: visible_extension(&path.to_string_lossy()),
        codec: result.codec.clone(),
        sample_rate: result.sample_rate,
        channels: result.channels,
        bit_rate: result.bit_rate,
        bits_per_raw_sample: result.bits_per_raw_sample,
        sample_fmt: result.sample_fmt.clone(),
    };
    Ok(Probed { result, meta })
}

/// How long a file just written is. One that cannot be read again is deleted: its caller never hears of it.
pub(crate) fn finished_ms(output: &Path) -> Result<u64, Failure> {
    match probe(output) {
        Ok(probed) => Ok(probed.result.duration_ms),
        Err(failure) => {
            let _ = std::fs::remove_file(output);
            Err(failure)
        }
    }
}

type ProbeKey = (PathBuf, u64, Option<SystemTime>);

/// LRU of 32 probe results keyed by path, size and mtime (SPEC §5.1 caches).
#[derive(Default)]
pub(crate) struct ProbeCache {
    entries: Mutex<Vec<(ProbeKey, Probed)>>,
}

impl ProbeCache {
    const CAPACITY: usize = 32;

    pub(crate) fn get(&self, path: &Path) -> Result<Probed, Failure> {
        let key = std::fs::metadata(path)
            .ok()
            .map(|m| (path.to_path_buf(), m.len(), m.modified().ok()));
        if let Some(key) = &key {
            let mut entries = self.entries.lock().unwrap();
            if let Some(index) = entries.iter().position(|(k, _)| k == key) {
                let entry = entries.remove(index);
                let probed = entry.1.clone();
                entries.push(entry);
                return Ok(probed);
            }
        }
        let probed = probe(path)?;
        if let Some(key) = key {
            let mut entries = self.entries.lock().unwrap();
            entries.push((key, probed.clone()));
            if entries.len() > Self::CAPACITY {
                entries.remove(0);
            }
        }
        Ok(probed)
    }
}

/// Folds the steps into one edit; each kind may appear once (contracts: Step).
fn edit_of(steps: &[Step]) -> Result<Edit, Failure> {
    let mut edit = Edit::default();
    let (mut speed_seen, mut volume_seen) = (false, false);
    for step in steps {
        let seen =
            match step {
                Step::Speed { speed } => {
                    if !(speed.is_finite() && *speed > 0.0) {
                        return Err(Failure::new(ErrorCode::Protocol, "invalid speed"));
                    }
                    edit.speed = *speed;
                    std::mem::replace(&mut speed_seen, true)
                }
                Step::Volume { db } => {
                    edit.volume_db = *db;
                    std::mem::replace(&mut volume_seen, true)
                }
                Step::Compress { .. }
                | Step::Region { .. }
                | Step::Denoise { .. }
                | Step::ShortenPauses(_)
                | Step::PitchHum { .. }
                | Step::Declick { .. }
                | Step::Dereverb { .. }
                | Step::Loudness { .. } => return Err(Failure::new(
                    ErrorCode::Protocol,
                    "compress, region, denoise, pitch_hum, declick, dereverb and loudness stand alone, and pauses are cut once",
                )),
            };
        if seen {
            return Err(Failure::new(ErrorCode::Protocol, "a step kind appears twice"));
        }
    }
    Ok(edit)
}

/// Writes `input` through `filters` as `policy` says; from `reader`, if given, `input` being its name then. A failed or
/// cancelled job leaves no file.
pub(crate) fn encode(
    input: &Path,
    reader: Option<&mut Reader<'_>>,
    output: &Path,
    filters: &str,
    policy: &OutputPolicy,
    cancel: &AtomicI32,
) -> Result<(), Failure> {
    encode_as(input, reader, output, filters, (policy, false), cancel)
}

/// With the policy goes whether it is a cut, for which every sample counts (`RenderSpec::exact`).
fn encode_as(
    input: &Path,
    reader: Option<&mut Reader<'_>>,
    output: &Path,
    filters: &str,
    (policy, exact): (&OutputPolicy, bool),
    cancel: &AtomicI32,
) -> Result<(), Failure> {
    let spec = RenderSpec {
        input,
        output,
        filters,
        encoder: &policy.encoder,
        muxer: policy.muxer.as_deref(),
        bit_rate: policy.bit_rate,
        q: policy.q,
        sample_rate: policy.sample_rate,
        channels: policy.channels,
        compression_level: policy.compression_level,
        exact,
    };
    let result = match reader {
        Some(reader) => snappy_media::render_from(&spec, reader, cancel),
        None => snappy_media::render(&spec, cancel),
    };
    let result = match result {
        Ok(_) if cancel.load(Ordering::SeqCst) != 0 => Err(Failure::new(ErrorCode::Cancelled, "cancelled")),
        other => other.map(drop).map_err(Failure::from),
    };
    if result.is_err() {
        let _ = std::fs::remove_file(output);
    }
    result
}

/// Convert and Compress take the whole clip as it is (F-OPS-17, F-OPS-18); an ffmpeg without `-filter:a` does this.
const UNFILTERED: &str = "anull";

/// Makes the edit, and tells of one that the user hears at once how much louder it came out, if that is a fault.
pub(crate) fn render(
    id: u64,
    lane: Lane,
    p: &RenderParams,
    cancel: &AtomicI32,
    shared: &Shared,
) -> Result<RenderResult, Failure> {
    let make = || make(id, lane, p, cancel, shared);
    match lane {
        Lane::Interactive => measured(p, cancel, make),
        _ => make(),
    }
}

fn measured(
    p: &RenderParams,
    cancel: &AtomicI32,
    make: impl FnOnce() -> Result<RenderResult, Failure>,
) -> Result<RenderResult, Failure> {
    let Some(wanted_db) = wanted_db(&p.steps) else {
        return make();
    };
    let source = Path::new(&p.source);
    let enough = AtomicI32::new(0);
    std::thread::scope(|scope| {
        let before = scope.spawn(|| snappy_media::loudest_db(source, &enough));
        let made = make().map(|mut result| {
            // A file that cannot be measured is no reason to throw the edit away.
            result.louder_db = match snappy_media::loudest_db(Path::new(&result.output), cancel) {
                Ok(after) if after > LOUD_DB => before
                    .join()
                    .ok()
                    .and_then(Result::ok)
                    .and_then(|before| too_loud(before + wanted_db, after)),
                _ => None,
            };
            result
        });
        enough.store(1, Ordering::SeqCst); // what still measures the source is asked no more
        made
    })
}

fn make(id: u64, lane: Lane, p: &RenderParams, cancel: &AtomicI32, shared: &Shared) -> Result<RenderResult, Failure> {
    let source = Path::new(&p.source);
    let probed = shared.probes.get(source)?;
    if let [Step::Denoise {
        algorithm,
        post_filter,
        limit_db,
        model_file,
        anyway,
        keep_loudness,
    }] = p.steps.as_slice()
    {
        let tool = Tool {
            algorithm: *algorithm,
            post_filter: *post_filter,
            limit_db: *limit_db,
            model_file: model_file.as_deref(),
            anyway: *anyway,
            keep_loudness: *keep_loudness,
            on_part: &|part| emit_progress(id, json!({ "fraction": part })),
        };
        let started = Instant::now();
        let announce = |argv: &[String]| emit_progress(id, json!({ "ffmpeg_equivalent": argv }));
        let denoised = denoise(p, &probed.meta, tool, lane, &shared.models, cancel, &announce)?;
        let compute_ms = started.elapsed().as_secs_f64() * 1000.0;
        return Ok(RenderResult {
            output: denoised.output.to_string_lossy().into_owned(),
            duration_ms: finished_ms(&denoised.output)?,
            format: denoised.format,
            ffmpeg_equivalent: denoised.command,
            louder_db: None,
            compute_ms,
            model_ms: Some(denoised.model_ms),
        });
    }
    let (pauses, others): (Vec<Step>, Vec<Step>) = p
        .steps
        .iter()
        .cloned()
        .partition(|step| matches!(step, Step::ShortenPauses(_)));
    if let [Step::ShortenPauses(step)] = pauses.as_slice() {
        let edit = edit_of(&others)?;
        let started = Instant::now();
        let announce = |argv: &[String]| emit_progress(id, json!({ "ffmpeg_equivalent": argv }));
        let shortened = shorten_pauses(p, step, &edit, &probed, &shared.models, cancel, &announce)?;
        return Ok(RenderResult {
            output: shortened.output.to_string_lossy().into_owned(),
            duration_ms: shortened.duration_ms,
            format: shortened.format,
            ffmpeg_equivalent: shortened.command,
            louder_db: None,
            compute_ms: started.elapsed().as_secs_f64() * 1000.0,
            model_ms: shortened.model_ms,
        });
    }
    if let [Step::PitchHum { mode, settings }] = p.steps.as_slice() {
        let started = Instant::now();
        let announce = |argv: &[String]| emit_progress(id, json!({ "ffmpeg_equivalent": argv }));
        let hummed = pitch_hum(p, *mode, settings, &probed, &shared.analyses, cancel, &announce)?;
        let compute_ms = started.elapsed().as_secs_f64() * 1000.0;
        return Ok(RenderResult {
            output: hummed.output.to_string_lossy().into_owned(),
            duration_ms: finished_ms(&hummed.output)?,
            format: hummed.format,
            ffmpeg_equivalent: hummed.command,
            louder_db: None,
            compute_ms,
            model_ms: None,
        });
    }
    if let [Step::Declick {
        algorithm,
        sensitivity,
        strength,
        max_click_ms,
        always,
    }] = p.steps.as_slice()
    {
        let started = Instant::now();
        let announce = |argv: &[String]| emit_progress(id, json!({ "ffmpeg_equivalent": argv }));
        let settings = settings(*algorithm, *sensitivity, *strength, *max_click_ms)?;
        let repaired = without_clicks(p, &settings, *always, &probed.meta, cancel, &announce)?;
        let compute_ms = started.elapsed().as_secs_f64() * 1000.0;
        return Ok(RenderResult {
            output: repaired.output.to_string_lossy().into_owned(),
            duration_ms: finished_ms(&repaired.output)?,
            format: repaired.format,
            ffmpeg_equivalent: repaired.command,
            louder_db: None,
            compute_ms,
            model_ms: None,
        });
    }
    if let [Step::Dereverb { method, keep_loudness }] = p.steps.as_slice() {
        let started = Instant::now();
        let announce = |argv: &[String]| emit_progress(id, json!({ "ffmpeg_equivalent": argv }));
        let clean = without_echo(
            p,
            (*method, *keep_loudness),
            &probed.meta,
            lane,
            &shared.models,
            cancel,
            &announce,
        )?;
        let compute_ms = started.elapsed().as_secs_f64() * 1000.0;
        return Ok(RenderResult {
            output: clean.output.to_string_lossy().into_owned(),
            duration_ms: finished_ms(&clean.output)?,
            format: clean.format,
            ffmpeg_equivalent: clean.command,
            louder_db: None,
            compute_ms,
            model_ms: None,
        });
    }
    if let [Step::Loudness { always }] = p.steps.as_slice() {
        let started = Instant::now();
        let announce = |argv: &[String]| emit_progress(id, json!({ "ffmpeg_equivalent": argv }));
        let levelled = level(p, *always, &probed.meta, cancel, &announce)?;
        let compute_ms = started.elapsed().as_secs_f64() * 1000.0;
        return Ok(RenderResult {
            output: levelled.output.to_string_lossy().into_owned(),
            duration_ms: finished_ms(&levelled.output)?,
            format: levelled.format,
            ffmpeg_equivalent: levelled.command,
            louder_db: None,
            compute_ms,
            model_ms: None,
        });
    }
    let compress = match p.steps.as_slice() {
        [Step::Compress {
            mode,
            bitrate_kbps,
            sample_rate_hz,
            channels,
        }] => Some(
            size_reduction_policy(&probed.meta, *mode, *bitrate_kbps, *sample_rate_hz, *channels)
                .map_err(Failure::unchanged)?,
        ),
        _ => None,
    };
    let compressing = compress.is_some();
    let duration_ms = probed.result.duration_ms;
    let padded = probed.meta.codec.as_deref() == Some("aac");
    let (policy, filters) = match (compress, p.steps.as_slice()) {
        (Some(policy), _) => (policy, UNFILTERED.to_owned()),
        (None, []) => (resolve_output_policy(p.format, &probed.meta), UNFILTERED.to_owned()),
        (None, [Step::Region { start_ms, end_ms, keep }]) => (
            resolve_output_policy(p.format, &probed.meta),
            region_filter_graph(duration_ms, padded, *start_ms, *end_ms, *keep)
                .map_err(|message| Failure::new(ErrorCode::AudioProcessingFailed, message))?,
        ),
        (None, steps) => (
            resolve_output_policy(p.format, &probed.meta),
            edit_filter_chain(duration_ms, &edit_of(steps)?),
        ),
    };
    let output = Path::new(&p.output_dir).join(format!("{}{}", p.output_stem, policy.extension));
    let mut argv = ["ffmpeg", "-y", "-i", &p.source, "-vn"].map(String::from).to_vec();
    if filters != UNFILTERED {
        argv.extend(["-filter:a".to_owned(), filters.clone()]);
    }
    argv.extend(policy.codec_args.iter().cloned());
    argv.push(output.to_string_lossy().into_owned());
    emit_progress(id, json!({ "ffmpeg_equivalent": argv }));
    let started = Instant::now();
    let cuts = matches!(p.steps.as_slice(), [Step::Region { .. }]);
    encode_as(source, None, &output, &filters, (&policy, cuts), cancel)?;
    let compute_ms = started.elapsed().as_secs_f64() * 1000.0;
    // The original kept the note unchanged when compressing did not save space (F-OPS-18).
    if compressing && file_len(&output) >= file_len(source) {
        let _ = std::fs::remove_file(&output);
        return Err(Failure::unchanged(
            "Size reduction did not make a smaller file; note was left unchanged.",
        ));
    }
    let duration_ms = finished_ms(&output)?;

    Ok(RenderResult {
        output: output.to_string_lossy().into_owned(),
        duration_ms,
        format: policy.format,
        ffmpeg_equivalent: argv,
        louder_db: None,
        compute_ms,
        model_ms: None,
    })
}

/// What was freed goes back to the system.
pub(crate) fn give_back_memory() {
    #[cfg(all(target_os = "linux", target_env = "gnu"))]
    // SAFETY: no conditions.
    unsafe {
        libc::malloc_trim(0);
    }
    give_back_own_file();
}

/// The engine's file holds the models, and what was read of it counts as the engine's memory until something else needs
/// the room. What is needed again comes from the system's cache of the file. Windows and macOS do not count it.
pub(crate) fn give_back_own_file() {
    #[cfg(target_os = "linux")]
    // SAFETY: the function reads only what it is given, and the first object it is given is this program.
    unsafe {
        unsafe extern "C" fn program(info: *mut libc::dl_phdr_info, _: usize, _: *mut libc::c_void) -> libc::c_int {
            let info = &*info;
            let page = libc::sysconf(libc::_SC_PAGESIZE) as usize;
            for part in std::slice::from_raw_parts(info.dlpi_phdr, info.dlpi_phnum as usize) {
                // What can be written may differ from the file: it stays. So do the pages a part shares with the next.
                if part.p_type == libc::PT_LOAD && part.p_flags & libc::PF_W == 0 {
                    let start = (info.dlpi_addr as usize + part.p_vaddr as usize).next_multiple_of(page);
                    let end = (info.dlpi_addr as usize + part.p_vaddr as usize + part.p_filesz as usize) / page * page;
                    if start < end {
                        libc::madvise(start as *mut libc::c_void, end - start, libc::MADV_DONTNEED);
                    }
                }
            }
            1
        }
        libc::dl_iterate_phdr(Some(program), std::ptr::null_mut());
    }
}

fn file_len(path: &Path) -> u64 {
    std::fs::metadata(path).map_or(0, |meta| meta.len())
}

#[cfg(target_os = "linux")]
fn rss_bytes() -> u64 {
    let statm = std::fs::read_to_string("/proc/self/statm").unwrap_or_default();
    let pages: u64 = statm
        .split_whitespace()
        .nth(1)
        .and_then(|v| v.parse().ok())
        .unwrap_or(0);
    pages * unsafe { libc::sysconf(libc::_SC_PAGESIZE) } as u64
}

#[cfg(windows)]
fn rss_bytes() -> u64 {
    let mut found = windows::ProcessMemoryCounters::default();
    // SAFETY: `cb` is the size of what the pointer points to.
    unsafe { windows::K32GetProcessMemoryInfo(windows::GetCurrentProcess(), &mut found, found.cb) };
    found.working_set_size as u64
}

/// The few functions of kernel32 this needs.
#[cfg(windows)]
mod windows {
    use std::ffi::c_void;

    pub const THREAD_PRIORITY_BELOW_NORMAL: i32 = -1;

    /// PROCESS_MEMORY_COUNTERS
    #[repr(C)]
    pub struct ProcessMemoryCounters {
        pub cb: u32,
        page_fault_count: u32,
        peak_working_set_size: usize,
        pub working_set_size: usize,
        others: [usize; 6],
    }

    impl Default for ProcessMemoryCounters {
        fn default() -> Self {
            Self {
                cb: size_of::<Self>() as u32,
                page_fault_count: 0,
                peak_working_set_size: 0,
                working_set_size: 0,
                others: [0; 6],
            }
        }
    }

    #[link(name = "kernel32")]
    unsafe extern "system" {
        pub fn GetCurrentProcess() -> *mut c_void;
        pub fn GetCurrentThread() -> *mut c_void;
        pub fn SetThreadPriority(thread: *mut c_void, priority: i32) -> i32;
        pub fn K32GetProcessMemoryInfo(process: *mut c_void, counters: *mut ProcessMemoryCounters, size: u32) -> i32;
    }
}

#[cfg(target_os = "macos")]
fn rss_bytes() -> u64 {
    let mut usage: libc::rusage = unsafe { std::mem::zeroed() };
    unsafe { libc::getrusage(libc::RUSAGE_SELF, &mut usage) };
    // ru_maxrss is bytes on macOS (peak, the closest portable figure).
    usage.ru_maxrss as u64
}

#[cfg(test)]
mod tests {
    use std::sync::mpsc;
    use std::time::Duration;

    use super::*;

    #[test]
    fn as_many_background_workers_as_the_add_on_says_and_at_least_one() {
        for (asked, workers) in [(None, 1), (Some("4"), 4), (Some("0"), 1), (Some("many"), 1)] {
            assert_eq!(background_workers(asked.map(str::to_owned)), workers, "{asked:?}");
        }
    }

    #[test]
    fn as_many_jobs_run_at_once_as_are_wanted_now() {
        const SOON: Duration = Duration::from_secs(10);
        const QUIET: Duration = Duration::from_millis(100);
        let queue = Arc::new(Queue::new());
        let (started, starts) = mpsc::channel();
        let (finish, finished) = mpsc::channel::<()>();
        let finished = Arc::new(Mutex::new(finished));
        let job = move |n: u32| {
            started.send(n).unwrap();
            finished.lock().unwrap().recv().unwrap();
        };
        queue.work(1, job.clone());
        (1..=8).for_each(|n| queue.push(n));
        assert_eq!(starts.recv_timeout(SOON), Ok(1));
        assert!(starts.recv_timeout(QUIET).is_err(), "two at once");

        queue.work(3, job.clone()); // while one runs
        let mut two = [starts.recv_timeout(SOON).unwrap(), starts.recv_timeout(SOON).unwrap()];
        two.sort_unstable();
        assert_eq!(two, [2, 3]);
        assert!(starts.recv_timeout(QUIET).is_err(), "four at once");

        queue.work(1, job.clone()); // two of the three must end before the next one starts
        finish.send(()).unwrap();
        finish.send(()).unwrap();
        assert!(starts.recv_timeout(QUIET).is_err(), "two at once");
        finish.send(()).unwrap();
        assert_eq!(starts.recv_timeout(SOON), Ok(4));
        assert!(starts.recv_timeout(QUIET).is_err(), "two at once");

        queue.work(0, job.clone()); // never none
        finish.send(()).unwrap();
        assert_eq!(starts.recv_timeout(SOON), Ok(5));
        queue.work(1000, job);
        assert_eq!(queue.lane.lock().unwrap().threads, MOST_WORKERS);
        (0..4).for_each(|_| finish.send(()).unwrap());
    }

    /// A second of a square wave, 16-bit mono.
    fn wav(path: &Path, height: i16) {
        let data: Vec<u8> = (0..8000)
            .flat_map(|n| if n % 40 < 20 { height } else { -height }.to_le_bytes())
            .collect();
        let mut file = b"RIFF\0\0\0\0WAVEfmt \x10\0\0\0\x01\0\x01\0".to_vec();
        for number in [8000, 16000, 0x0010_0002] {
            file.extend(u32::to_le_bytes(number));
        }
        file.extend(b"data");
        file.extend((data.len() as u32).to_le_bytes());
        file.extend(data);
        std::fs::write(path, file).unwrap();
    }

    #[test]
    fn a_result_that_is_far_too_loud_by_fault_says_by_how_much() {
        let dir = std::env::temp_dir().join(format!("snappy-louder-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let (source, output) = (dir.join("source.wav"), dir.join("output.wav"));
        let told = |before: i16, after: i16, steps: Vec<Step>| {
            wav(&source, before);
            wav(&output, after);
            let text = |path: &Path| path.to_str().unwrap().to_owned();
            let p = RenderParams {
                format: snappy_protocol::OutputFormat::Wav,
                source: text(&source),
                output_dir: text(&dir),
                output_stem: "output".into(),
                steps,
            };
            let result = RenderResult {
                output: text(&output),
                duration_ms: 1000,
                format: "wav".into(),
                ffmpeg_equivalent: vec![],
                louder_db: None,
                compute_ms: 0.0,
                model_ms: None,
            };
            let made = measured(&p, &AtomicI32::new(0), || Ok(result)).ok().unwrap();
            made.louder_db.map(f64::round)
        };
        let speed = || vec![Step::Speed { speed: 1.5 }];
        assert_eq!(told(2000, 20000, speed()), Some(20.0));
        assert_eq!(told(0, 20000, speed()), Some(60.0)); // of a silent source
        assert_eq!(told(12000, 20000, speed()), None); // a little louder
        assert_eq!(told(20, 2000, speed()), None); // and still soft
        assert_eq!(told(4000, 20000, vec![Step::Volume { db: 15.0 }]), None); // as it was asked for
        assert_eq!(told(2000, 20000, vec![Step::Loudness { always: false }]), None);
        std::fs::remove_dir_all(dir).unwrap();
    }
}
