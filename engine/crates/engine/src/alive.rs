//! A sign of life while jobs run (SPEC C68). The add-on replaces an engine that owes a reply and is silent for 30 s, so
//! one at work says every few seconds that it is alive. It does so only when it has worked: a job that waits for ever,
//! for a file or a lock, uses no processor time, and is to be found out.

use std::time::Duration;

const EVERY: Duration = Duration::from_secs(5);
/// Less than this in all that time is no work.
const WORK: Duration = Duration::from_millis(5);

/// Starts the thread that says it. It sleeps until ``unpark`` as long as ``running`` says that there are no jobs.
pub fn watch(running: impl Fn() -> bool + Send + 'static) -> std::thread::Thread {
    // Only the tests set it.
    let every = std::env::var("SNAPPY_ALIVE_MS").ok().and_then(|text| text.parse().ok());
    let every = every.map_or(EVERY, Duration::from_millis);
    let watch = move || loop {
        while !running() {
            std::thread::park();
        }
        let before = processor_time();
        std::thread::sleep(every);
        if running() && processor_time().saturating_sub(before) >= WORK {
            crate::emit(&serde_json::json!({ "event": "alive" }));
        }
    };
    let thread = std::thread::Builder::new()
        .name("alive".into())
        .spawn(watch)
        .expect("a thread");
    thread.thread().clone()
}

/// What all threads of this process have used.
#[cfg(unix)]
fn processor_time() -> Duration {
    let mut time = libc::timespec { tv_sec: 0, tv_nsec: 0 };
    // SAFETY: the pointer is to a local value of the right type.
    unsafe { libc::clock_gettime(libc::CLOCK_PROCESS_CPUTIME_ID, &mut time) };
    Duration::new(time.tv_sec as u64, time.tv_nsec as u32)
}

#[cfg(windows)]
fn processor_time() -> Duration {
    use std::ffi::c_void;

    #[link(name = "kernel32")]
    unsafe extern "system" {
        fn GetCurrentProcess() -> *mut c_void;
        // Each a FILETIME: two halves of 32 bits, in units of 100 ns.
        fn GetProcessTimes(
            process: *mut c_void,
            created: *mut [u32; 2],
            exited: *mut [u32; 2],
            kernel: *mut [u32; 2],
            user: *mut [u32; 2],
        ) -> i32;
    }
    let [mut created, mut exited, mut kernel, mut user] = [[0_u32; 2]; 4];
    // SAFETY: the pointers are to local values as large as a FILETIME.
    unsafe { GetProcessTimes(GetCurrentProcess(), &mut created, &mut exited, &mut kernel, &mut user) };
    let units = |[low, high]: [u32; 2]| (u64::from(high) << 32) | u64::from(low);
    Duration::from_nanos((units(kernel) + units(user)) * 100)
}
