// std::to_chars for float, double and long double, for macOS 12 to 13.2.
//
// The prebuilt onnxruntime is made for macOS 13.4 and takes these nine functions from the system's libc++, which has
// them only since 13.3. On an older macOS an engine for Apple silicon would not even start, and one for Intel would
// end at the first call. Anki runs from macOS 12 on. So the engine brings its own; only texts of messages need them.
//
// The C locale's printf gives the digits. Everywhere but on a Mac this file is only compiled for its tests.

#include <cerrno>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>

#ifdef __APPLE__
#include <xlocale.h>
#endif

// std::to_chars_result. Not in the nameless namespace: that would hide every function that returns it.
struct Result {
    char *end;
    int error;
};

namespace {

// std::chars_format.
enum Format : int { SCIENTIFIC = 1, FIXED = 2, HEX = 4, GENERAL = 3 };

std::string printed(const char *form, int precision, long double value) {
    char few[128];
    std::string text;
#ifdef __APPLE__
    const int size = snprintf_l(few, sizeof few, nullptr, form, precision, value);
#else
    const int size = std::snprintf(few, sizeof few, form, precision, value);
#endif
    if (size < static_cast<int>(sizeof few)) return few;
    text.resize(size + 1);
#ifdef __APPLE__
    snprintf_l(&text[0], text.size(), nullptr, form, precision, value);
#else
    std::snprintf(&text[0], text.size(), form, precision, value);
#endif
    text.resize(size);
    return text;
}

bool same(const std::string &text, float value) { return std::strtof(text.c_str(), nullptr) == value; }
bool same(const std::string &text, double value) { return std::strtod(text.c_str(), nullptr) == value; }
bool same(const std::string &text, long double value) { return std::strtold(text.c_str(), nullptr) == value; }

// The fewest digits that still give the same number when they are read.
template <typename Number> int fewest(Number value) {
    int precision = 0;
    while (precision < 40 && !same(printed("%.*Le", precision, value), value)) ++precision;
    return precision;
}

int exponent_of(const std::string &scientific) { return std::atoi(scientific.c_str() + scientific.find('e') + 1); }

// "0x" is not part of it. A double's first digit is 1, a long double's can be another; no precision (-1): all digits.
std::string hex(int precision, long double value) { return printed("%.*La", precision, value); }
std::string hex(int precision, double value) {
    char text[128];
    const int size = std::snprintf(text, sizeof text, "%.*a", precision < 100 ? precision : 100, value);
    return std::string(text, size);
}
template <typename Number> std::string bare_hex(int precision, Number value) {
    using Printed = decltype(value + 0.0); // a float as a double
    std::string text = hex(precision, static_cast<Printed>(value));
    return text.erase(text.find("0x"), 2);
}

template <typename Number> std::string shortest(Number value, int format) {
    if (!std::isfinite(value)) return printed("%.*Lg", 1, value);
    if (format == HEX) return bare_hex(-1, value);
    const int precision = fewest(value);
    const std::string scientific = printed("%.*Le", precision, value);
    if (format == SCIENTIFIC) return scientific;
    const int exponent = exponent_of(scientific);
    const std::string fixed = printed("%.*Lf", precision > exponent ? precision - exponent : 0, value);
    if (format == FIXED) return fixed;
    if (format == GENERAL) return exponent < -4 || exponent >= 6 ? scientific : fixed;
    return fixed.size() <= scientific.size() ? fixed : scientific;
}

template <typename Number> std::string exact(Number value, int format, int precision) {
    if (!std::isfinite(value)) return printed("%.*Lg", 1, value);
    if (format == HEX) return bare_hex(precision < 0 ? -1 : precision, value);
    if (precision < 0) precision = 6;
    switch (format) {
    case SCIENTIFIC: return printed("%.*Le", precision, value);
    case FIXED: return printed("%.*Lf", precision, value);
    default: return printed("%.*Lg", precision, value);
    }
}

Result put(const std::string &text, char *first, char *last) {
    if (last - first < static_cast<std::ptrdiff_t>(text.size())) return {last, EOVERFLOW};
    std::memcpy(first, text.data(), text.size());
    return {first + text.size(), 0};
}

} // namespace

// On a Mac under the names that libc++ has; elsewhere under names of their own.
#ifdef __APPLE__
#define NAMED(own, theirs) __asm__("__ZNSt3__18to_charsEPcS0_" theirs)
#else
#define NAMED(own, theirs) __asm__("snappy_to_chars_" own)
#endif

#define FOR_A(Number, letter)                                                                                          \
    Result plain_##letter(char *, char *, Number) NAMED(#letter, #letter);                                             \
    Result formed_##letter(char *, char *, Number, int) NAMED(#letter "_format", #letter "NS_12chars_formatE");        \
    Result exact_##letter(char *, char *, Number, int, int) NAMED(#letter "_exact", #letter "NS_12chars_formatEi");    \
    Result plain_##letter(char *first, char *last, Number value) { return put(shortest(value, 0), first, last); }      \
    Result formed_##letter(char *first, char *last, Number value, int format) {                                        \
        return put(shortest(value, format), first, last);                                                              \
    }                                                                                                                  \
    Result exact_##letter(char *first, char *last, Number value, int format, int precision) {                          \
        return put(exact(value, format, precision), first, last);                                                      \
    }

FOR_A(float, f)
FOR_A(double, d)
FOR_A(long double, e)

// The engine names this, so that the linker takes the functions above before it asks the system's library.
extern "C" const int snappy_own_to_chars = 9;
