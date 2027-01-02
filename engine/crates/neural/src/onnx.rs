//! onnxruntime 1.24.4, the one inside sherpa-onnx, without sherpa-onnx's code around it: a run can be stopped.

use std::ffi::{c_char, c_void, CStr};
use std::marker::PhantomData;
use std::path::Path;
use std::ptr::{null_mut, NonNull};
use std::sync::atomic::{AtomicBool, AtomicI32, Ordering};
use std::sync::Mutex;
use std::time::Duration;

use crate::NeuralError;

/// How long a stop may go unnoticed.
pub(crate) const CANCEL_POLL: Duration = Duration::from_millis(5);

extern "C" {
    fn snappy_onnx_load(
        model: *const c_void,
        size: usize,
        threads: i32,
        env: *mut *mut c_void,
        session: *mut *mut c_void,
    ) -> i32;
    fn snappy_onnx_free(env: *mut c_void, session: *mut c_void);
    fn snappy_onnx_new_run() -> *mut c_void;
    fn snappy_onnx_stop(run: *mut c_void);
    fn snappy_onnx_free_run(run: *mut c_void);
    fn snappy_onnx_run(
        session: *mut c_void,
        run: *mut c_void,
        input_name: *const c_char,
        output_name: *const c_char,
        input: *mut f32,
        input_shape: *const i64,
        output: *mut f32,
        output_shape: *const i64,
        count: usize,
        dimensions: usize,
    ) -> i32;
    fn snappy_onnx_open(path: *const PathChar, threads: i32, env: *mut *mut c_void, session: *mut *mut c_void) -> i32;
    fn snappy_onnx_open_on_card(
        path: *const PathChar,
        library: *const PathChar,
        env: *mut *mut c_void,
        session: *mut *mut c_void,
    ) -> i32;
    fn snappy_onnx_as_floats(halves: *mut c_void) -> *mut c_void;
    fn snappy_onnx_tensor(
        data: *mut c_void,
        bytes: usize,
        kind: i32,
        shape: *const i64,
        dimensions: usize,
    ) -> *mut c_void;
    fn snappy_onnx_free_tensor(value: *mut c_void);
    fn snappy_onnx_run_all(
        session: *mut c_void,
        run: *mut c_void,
        input_names: *const *const c_char,
        inputs: *const *const c_void,
        input_count: usize,
        output_names: *const *const c_char,
        output_count: usize,
        outputs: *mut *mut c_void,
    ) -> i32;
    fn snappy_onnx_look(
        value: *mut c_void,
        kind: *mut i32,
        shape: *mut i64,
        most: usize,
        data: *mut *mut c_void,
    ) -> i32;
    fn snappy_onnx_input_type(session: *mut c_void, place: usize) -> i32;
}

#[cfg(windows)]
type PathChar = u16;
#[cfg(not(windows))]
type PathChar = c_char;

#[cfg(windows)]
fn path_chars(path: &Path) -> Vec<PathChar> {
    use std::os::windows::ffi::OsStrExt;
    path.as_os_str().encode_wide().chain([0]).collect()
}
#[cfg(not(windows))]
fn path_chars(path: &Path) -> Vec<PathChar> {
    use std::os::unix::ffi::OsStrExt;
    path.as_os_str()
        .as_bytes()
        .iter()
        .chain(&[0])
        .map(|b| *b as PathChar)
        .collect()
}

/// A model with one input and one output of the same size.
pub(crate) struct Session {
    env: *mut c_void,
    session: *mut c_void,
    names: [&'static CStr; 2],
}

// SAFETY: onnxruntime's sessions may be used from any thread, also from several at once.
unsafe impl Send for Session {}
unsafe impl Sync for Session {}

impl Drop for Session {
    fn drop(&mut self) {
        // SAFETY: made by snappy_onnx_load (null if it failed, which is allowed) and not used again.
        unsafe { snappy_onnx_free(self.env, self.session) }
    }
}

impl Session {
    pub(crate) fn load(model: &[u8], names: [&'static CStr; 2], threads: i32) -> Result<Self, NeuralError> {
        let mut made = Self {
            env: null_mut(),
            session: null_mut(),
            names,
        };
        // SAFETY: the bytes live until the call returns; the runtime copies what it keeps.
        let loaded = unsafe {
            snappy_onnx_load(
                model.as_ptr().cast(),
                model.len(),
                threads,
                &mut made.env,
                &mut made.session,
            )
        };
        if loaded == 0 {
            return Err(NeuralError::Failed("The model could not be loaded.".to_owned()));
        }
        Ok(made)
    }

    /// Whether it ran to the end. `shapes`: the input's and the output's.
    pub(crate) fn run<const N: usize>(
        &self,
        run: &Run,
        input: &[f32],
        output: &mut [f32],
        shapes: [&[i64; N]; 2],
    ) -> bool {
        assert_eq!(input.len(), output.len());
        assert!(shapes
            .iter()
            .all(|shape| shape.iter().product::<i64>() == input.len() as i64));
        // SAFETY: both buffers have their shape's size and live until the call returns, and the runtime only reads the
        // input.
        unsafe {
            snappy_onnx_run(
                self.session,
                run.0.as_ptr(),
                self.names[0].as_ptr(),
                self.names[1].as_ptr(),
                input.as_ptr().cast_mut(),
                shapes[0].as_ptr(),
                output.as_mut_ptr(),
                shapes[1].as_ptr(),
                input.len(),
                N,
            ) != 0
        }
    }
}

/// Stops the runs it was given to.
pub(crate) struct Run(NonNull<c_void>);

// SAFETY: the runtime made the options' stop flag for another thread than the run's.
unsafe impl Sync for Run {}

impl Run {
    pub(crate) fn new() -> Result<Self, NeuralError> {
        // SAFETY: no conditions.
        NonNull::new(unsafe { snappy_onnx_new_run() })
            .map(Self)
            .ok_or_else(|| NeuralError::Failed("The model could not be started.".to_owned()))
    }

    pub(crate) fn stop(&self) {
        // SAFETY: the options are alive.
        unsafe { snappy_onnx_stop(self.0.as_ptr()) }
    }
}

impl Drop for Run {
    fn drop(&mut self) {
        // SAFETY: no run uses it any more: they borrow it.
        unsafe { snappy_onnx_free_run(self.0.as_ptr()) }
    }
}

/// Does `work` with a run that ends soon after `cancel` is set.
pub(crate) fn watched<T>(
    cancel: &AtomicI32,
    work: impl FnOnce(&Run) -> Result<T, NeuralError>,
) -> Result<T, NeuralError> {
    /// Also when `work` panics: the scope waits for the watcher.
    struct Done<'a>(&'a AtomicBool, std::thread::Thread);
    impl Drop for Done<'_> {
        fn drop(&mut self) {
            self.0.store(true, Ordering::SeqCst);
            self.1.unpark();
        }
    }
    let (run, done) = (Run::new()?, AtomicBool::new(false));
    let made = std::thread::scope(|scope| {
        let watcher = scope.spawn(|| {
            while !done.load(Ordering::SeqCst) {
                if cancel.load(Ordering::SeqCst) != 0 {
                    run.stop();
                    break;
                }
                std::thread::park_timeout(CANCEL_POLL);
            }
        });
        let _done = Done(&done, watcher.thread().clone());
        work(&run)
    });
    match cancel.load(Ordering::SeqCst) {
        0 => made,
        _ => Err(NeuralError::Cancelled),
    }
}

/// What a tensor can be made of.
pub(crate) trait Element: Copy {
    const KIND: i32;
}
// As ONNXTensorElementDataType counts them.
impl Element for f32 {
    const KIND: i32 = 1;
}
impl Element for i32 {
    const KIND: i32 = 6;
}
impl Element for i64 {
    const KIND: i32 = 7;
}

const MOST_DIMENSIONS: usize = 8;

/// Numbers for a model, borrowed, or a model's own output.
pub(crate) struct Tensor<'a> {
    value: NonNull<c_void>,
    memory: PhantomData<&'a [u8]>,
}

// SAFETY: the runtime only reads a value that it is given, from any thread, and nobody else changes it.
unsafe impl Send for Tensor<'_> {}

impl Drop for Tensor<'_> {
    fn drop(&mut self) {
        // SAFETY: made by the runtime and not used again.
        unsafe { snappy_onnx_free_tensor(self.value.as_ptr()) }
    }
}

impl<'a> Tensor<'a> {
    pub(crate) fn of<T: Element>(data: &'a [T], shape: &[i64]) -> Result<Self, NeuralError> {
        assert_eq!(shape.iter().product::<i64>(), data.len() as i64);
        // SAFETY: the data outlive the tensor by 'a, and the runtime only reads a model's inputs.
        unsafe { Self::new(data.as_ptr().cast_mut().cast(), size_of_val(data), T::KIND, shape) }
    }

    /// Without any number in it, as a cache is at its beginning; `kind` is `Graph::input_kind`'s.
    pub(crate) fn empty(kind: i32, shape: &[i64]) -> Result<Tensor<'static>, NeuralError> {
        static NOTHING: u64 = 0;
        assert_eq!(shape.iter().product::<i64>(), 0);
        // SAFETY: nothing is read from it.
        unsafe { Tensor::new((&raw const NOTHING).cast_mut().cast(), 0, kind, shape) }
    }

    /// SAFETY: `data` has `bytes` bytes as long as the tensor lives.
    unsafe fn new(data: *mut c_void, bytes: usize, kind: i32, shape: &[i64]) -> Result<Self, NeuralError> {
        let value = snappy_onnx_tensor(data, bytes, kind, shape.as_ptr(), shape.len());
        NonNull::new(value)
            .map(|value| Self {
                value,
                memory: PhantomData,
            })
            .ok_or_else(|| NeuralError::Failed("The model could not be started.".to_owned()))
    }

    /// With whole floats, if it has half ones.
    pub(crate) fn whole(self) -> Self {
        // SAFETY: the value is alive; what comes back is a value of its own, or null.
        match NonNull::new(unsafe { snappy_onnx_as_floats(self.value.as_ptr()) }) {
            Some(value) => Self {
                value,
                memory: PhantomData,
            },
            None => self,
        }
    }

    /// Its shape and its numbers; None if it holds another type.
    pub(crate) fn look<T: Element>(&self) -> Option<(Vec<i64>, &[T])> {
        let (mut kind, mut shape, mut data) = (0, [0; MOST_DIMENSIONS], null_mut());
        // SAFETY: the value is alive, and there is room for so many dimensions.
        let dimensions = unsafe {
            snappy_onnx_look(
                self.value.as_ptr(),
                &mut kind,
                shape.as_mut_ptr(),
                MOST_DIMENSIONS,
                &mut data,
            )
        };
        let shape = shape[..usize::try_from(dimensions).ok()?].to_vec();
        let count = usize::try_from(shape.iter().product::<i64>()).ok()?;
        if kind != T::KIND {
            return None;
        }
        if count == 0 {
            return Some((shape, &[]));
        }
        // SAFETY: the runtime has told its type and size, and the memory lives as long as the value.
        Some((shape, unsafe { std::slice::from_raw_parts(data.cast(), count) }))
    }
}

/// A model with any inputs and outputs, read from its file: some have gigabytes, and a second file beside it.
pub(crate) struct Graph(Session);

impl Graph {
    pub(crate) fn open(path: &Path, threads: usize) -> Result<Self, NeuralError> {
        let mut made = Session {
            env: null_mut(),
            session: null_mut(),
            names: [c"", c""],
        };
        let path = path_chars(path);
        // SAFETY: the path ends with a 0 and lives until the call returns.
        let loaded = unsafe { snappy_onnx_open(path.as_ptr(), threads as i32, &mut made.env, &mut made.session) };
        match loaded {
            0 => Err(NeuralError::Failed("The model could not be loaded.".to_owned())),
            _ => Ok(Self(made)),
        }
    }

    /// On the graphics card. `library`: onnxruntime's WebGPU plugin.
    pub(crate) fn open_on_card(path: &Path, library: &Path) -> Result<Self, NeuralError> {
        static ONE_AT_A_TIME: Mutex<()> = Mutex::new(());
        let _registering = ONE_AT_A_TIME.lock().unwrap();
        let mut made = Session {
            env: null_mut(),
            session: null_mut(),
            names: [c"", c""],
        };
        let (path, library) = (path_chars(path), path_chars(library));
        // SAFETY: the paths end with a 0 and live until the call returns, and nobody else registers the plugin meanwhile.
        let loaded = unsafe {
            snappy_onnx_open_on_card(path.as_ptr(), library.as_ptr(), &mut made.env, &mut made.session)
        };
        match loaded {
            0 => Err(NeuralError::Failed(
                "The model could not be loaded onto the graphics card.".to_owned(),
            )),
            _ => Ok(Self(made)),
        }
    }

    /// From a small model that is part of the engine.
    pub(crate) fn built_in(model: &[u8]) -> Result<Self, NeuralError> {
        Session::load(model, [c"", c""], 1).map(Self)
    }

    /// The type of the input at `place`, for `Tensor::empty`.
    pub(crate) fn input_kind(&self, place: usize) -> i32 {
        // SAFETY: the session is alive.
        unsafe { snappy_onnx_input_type(self.0.session, place) }
    }

    /// The outputs with these names, in their order.
    pub(crate) fn run<const N: usize>(
        &self,
        run: &Run,
        inputs: &[(&CStr, &Tensor)],
        outputs: [&CStr; N],
    ) -> Result<[Tensor<'static>; N], NeuralError> {
        let input_names: Vec<_> = inputs.iter().map(|(name, _)| name.as_ptr()).collect();
        let values: Vec<_> = inputs
            .iter()
            .map(|(_, tensor)| tensor.value.as_ptr().cast_const())
            .collect();
        let output_names = outputs.map(CStr::as_ptr);
        let mut made = [null_mut(); N];
        // SAFETY: names and values are alive until the call returns, and as many as told.
        let ran = unsafe {
            snappy_onnx_run_all(
                self.0.session,
                run.0.as_ptr(),
                input_names.as_ptr(),
                values.as_ptr(),
                inputs.len(),
                output_names.as_ptr(),
                N,
                made.as_mut_ptr(),
            )
        };
        let tensors = made.map(|value| {
            NonNull::new(value).map(|value| Tensor {
                value,
                memory: PhantomData,
            })
        });
        let failed = || NeuralError::Failed("Recognition failed.".to_owned());
        if ran == 0 || tensors.iter().any(Option::is_none) {
            return Err(failed());
        }
        Ok(tensors.map(|tensor| tensor.expect("looked at just now")))
    }
}
