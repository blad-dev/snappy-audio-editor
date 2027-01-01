//! to_chars.cpp: nine functions of C++ that macOS has only since 13.3, for onnxruntime on an older one.

#[cfg(target_os = "macos")]
mod taken {
    unsafe extern "C" {
        static snappy_own_to_chars: std::ffi::c_int;
    }
    struct Address(#[allow(dead_code)] *const std::ffi::c_int);
    // SAFETY: nobody reads through it.
    unsafe impl Sync for Address {}
    /// Makes the linker take our functions before it asks the system's library for them.
    #[used]
    // SAFETY: only the address of a constant that to_chars.cpp defines.
    static OURS: Address = Address(unsafe { &raw const snappy_own_to_chars });
}

#[cfg(test)]
mod tests {
    use std::ffi::{c_char, c_int};

    /// As C++ gives `std::to_chars_result` back.
    #[repr(C)]
    struct Written {
        end: *mut c_char,
        error: c_int,
    }

    unsafe extern "C" {
        #[cfg_attr(target_os = "macos", link_name = "\u{1}__ZNSt3__18to_charsEPcS0_d")]
        fn snappy_to_chars_d(first: *mut c_char, last: *mut c_char, value: f64) -> Written;
        #[cfg_attr(target_os = "macos", link_name = "\u{1}__ZNSt3__18to_charsEPcS0_fNS_12chars_formatE")]
        fn snappy_to_chars_f_format(first: *mut c_char, last: *mut c_char, value: f32, format: c_int) -> Written;
        #[cfg_attr(
            target_os = "macos",
            link_name = "\u{1}__ZNSt3__18to_charsEPcS0_dNS_12chars_formatEi"
        )]
        fn snappy_to_chars_d_exact(
            first: *mut c_char,
            last: *mut c_char,
            value: f64,
            format: c_int,
            precision: c_int,
        ) -> Written;
    }

    fn text(write: impl FnOnce(*mut c_char, *mut c_char) -> Written) -> String {
        let mut room = [0u8; 512];
        let all = room.as_mut_ptr_range();
        let written = write(all.start.cast(), all.end.cast());
        assert_eq!(written.error, 0);
        let length = written.end as usize - all.start as usize;
        String::from_utf8(room[..length].to_vec()).unwrap()
    }

    #[test]
    fn numbers_become_the_text_that_cpp_promises() {
        // SAFETY: each writes only between its two pointers.
        let plain = |value| text(|a, b| unsafe { snappy_to_chars_d(a, b, value) });
        for (value, expected) in [
            (0.0, "0"),
            (-0.97, "-0.97"),
            (48_000.0, "48000"),
            (100_000.0, "1e+05"),
            (1e-5, "1e-05"),
            (f64::MAX, "1.7976931348623157e+308"),
            (f64::NEG_INFINITY, "-inf"),
        ] {
            assert_eq!(plain(value), expected);
        }
        let fixed = |value| text(|a, b| unsafe { snappy_to_chars_f_format(a, b, value, 2) });
        assert_eq!((fixed(0.1), fixed(1e10)), ("0.1".to_owned(), "10000000000".to_owned()));
        let exact = |value, format| text(|a, b| unsafe { snappy_to_chars_d_exact(a, b, value, format, 3) });
        let all = [1, 2, 3, 4].map(|format| exact(1234.5678, format));
        assert_eq!(all, ["1.235e+03", "1234.568", "1.23e+03", "1.34ap+10"]);
    }

    #[test]
    fn too_little_room_is_said_and_nothing_is_written() {
        let mut room = [7u8; 3];
        let all = room.as_mut_ptr_range();
        // SAFETY: as above.
        let written = unsafe { snappy_to_chars_d(all.start.cast(), all.end.cast(), 1.25) };
        assert!(written.error != 0 && written.end.cast() == all.end);
        assert_eq!(room, [7; 3]);
    }
}
