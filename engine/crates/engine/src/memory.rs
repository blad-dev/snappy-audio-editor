//! How much memory the computer has to spare. A large model that does not fit would make the whole computer swap, or end
//! this process or another one.

/// Bytes that programs can take without pushing others out; None where the system does not say.
#[cfg(target_os = "linux")]
pub(crate) fn available() -> Option<u64> {
    let told = std::fs::read_to_string("/proc/meminfo").ok()?;
    let line = told.lines().find_map(|line| line.strip_prefix("MemAvailable:"))?;
    line.trim()
        .trim_end_matches("kB")
        .trim()
        .parse::<u64>()
        .ok()
        .map(|kib| kib * 1024)
}

#[cfg(windows)]
pub(crate) fn available() -> Option<u64> {
    #[repr(C)]
    struct MemoryStatus {
        length: u32,
        load: u32,
        /// Physical, free of it, page file, free of it, virtual, free of it, extended.
        sizes: [u64; 7],
    }
    #[link(name = "kernel32")]
    unsafe extern "system" {
        fn GlobalMemoryStatusEx(status: *mut MemoryStatus) -> i32;
    }
    let mut status = MemoryStatus {
        length: size_of::<MemoryStatus>() as u32,
        load: 0,
        sizes: [0; 7],
    };
    // SAFETY: the pointer is to a local value laid out as MEMORYSTATUSEX, which knows its own length.
    let told = unsafe { GlobalMemoryStatusEx(&mut status) };
    (told != 0).then_some(status.sizes[1])
}

/// macOS packs what was not used for a while and hands it out again, so that counts as free.
#[cfg(target_os = "macos")]
pub(crate) fn available() -> Option<u64> {
    let number = |name: &std::ffi::CStr| {
        let mut value = 0_u32;
        let mut size = size_of::<u32>();
        // SAFETY: the pointers are to local values, and `size` says how large the first one is.
        let told = unsafe {
            libc::sysctlbyname(
                name.as_ptr(),
                (&raw mut value).cast(),
                &mut size,
                std::ptr::null_mut(),
                0,
            )
        };
        (told == 0 && size == size_of::<u32>()).then_some(u64::from(value))
    };
    // In percent, what Activity Monitor's memory pressure is made from.
    let free = number(c"kern.memorystatus_level")?;
    let mut all = 0_u64;
    let mut size = size_of::<u64>();
    // SAFETY: as above.
    let told = unsafe {
        libc::sysctlbyname(
            c"hw.memsize".as_ptr(),
            (&raw mut all).cast(),
            &mut size,
            std::ptr::null_mut(),
            0,
        )
    };
    (told == 0).then_some(all / 100 * free)
}

#[cfg(test)]
mod tests {
    #[test]
    fn this_computer_says_how_much_memory_it_can_spare() {
        let available = super::available().expect("every system we build for says it");
        assert!((50 << 20..1 << 50).contains(&available), "{available} bytes");
    }
}
