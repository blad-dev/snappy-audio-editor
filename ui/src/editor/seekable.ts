// The page can't be trusted to play just a part of a clip (SPEC C59). A seek in an MP3 lands up to 30 ms off; one in an
// Ogg clip fails at random on real recordings ("PTS is not defined"), and in Opus it can be 300 ms off. And nothing ends
// the sound at a border: a look at the clock once per frame lets some 10 ms more be heard. It decodes every clip from
// the start without trouble, though, and seeks in a WAV to the sample, and plays each file to its very end. So a part is
// played from a WAV copy kept in memory, which ends where the part does.
import type { Sound } from "./shared";

const RATE = 48000; // a border's whole ms is a whole number of samples
const HEADER = 44;
const AT_ONCE = 1 << 18; // samples made in one go: the page stays free in between (about 1 ms)

/** ``url``'s audio as 16-bit WAV in memory, or null when the page can't decode it. */
export async function seekableCopy(url: string): Promise<Sound | null> {
  if (typeof OfflineAudioContext === "undefined") return null;
  try {
    const response = await fetch(url);
    if (!response.ok) return null;
    const file = await response.arrayBuffer();
    const seconds = vorbisSeconds(new DataView(file)); // before decodeAudioData, which takes the bytes away
    // decodeAudioData runs off the main thread; the context itself renders nothing.
    const audio = await new OfflineAudioContext(1, 1, RATE).decodeAudioData(file);
    const channels = Array.from({ length: audio.numberOfChannels }, (_, index) => audio.getChannelData(index));
    const extra = audio.length - Math.round(seconds * audio.sampleRate);
    const frames = extra > 0 && extra < audio.sampleRate / 5 ? audio.length - extra : audio.length;
    return copyOf(await samples(channels, frames), channels.length, audio.sampleRate);
  } catch {
    return null;
  }
}

/** The copy of ``pcm``'s samples; ``upTo`` makes another file of it only when the end is another one. */
export function copyOf(pcm: Blob, channels: number, rate: number): Sound {
  const frame = channels * 2;
  const sound: Sound = {
    url: "",
    endMs: NaN,
    lengthMs: (pcm.size / frame / rate) * 1000,
    upTo(ms) {
      if (ms === sound.endMs) return sound.url;
      sound.free();
      const bytes = Math.min(pcm.size, Math.round((ms * rate) / 1000) * frame);
      sound.url = URL.createObjectURL(new Blob([header(bytes, channels, rate), pcm.slice(0, bytes)], { type: "audio/wav" }));
      sound.endMs = ms;
      return sound.url;
    },
    free() {
      if (sound.url) URL.revokeObjectURL(sound.url);
      sound.url = "";
      sound.endMs = NaN;
    },
  };
  return sound;
}

/** The first ``frames`` samples (-1..1, one array per channel) as 16-bit PCM, the channels interleaved. */
export async function samples(channels: readonly Float32Array[], frames: number): Promise<Blob> {
  const count = channels.length;
  const parts: BlobPart[] = [];
  const size = Math.max(1, Math.floor(AT_ONCE / count));
  for (let from = 0; from < frames; from += size) {
    if (from) await new Promise((resolve) => setTimeout(resolve));
    const length = Math.min(size, frames - from);
    const part = new Int16Array(length * count); // little-endian, as every platform Anki runs on
    channels.forEach((channel, offset) => {
      for (let frame = 0; frame < length; frame += 1) {
        const value = Math.max(-1, Math.min(1, channel[from + frame]));
        part[frame * count + offset] = Math.round(value * 32767);
      }
    });
    parts.push(part);
  }
  return new Blob(parts);
}

/** The header of a 16-bit PCM WAV file with ``bytes`` of samples. */
export function header(bytes: number, channels: number, rate: number): ArrayBuffer {
  const view = new DataView(new ArrayBuffer(HEADER));
  const text = (at: number, value: string) => {
    for (let index = 0; index < value.length; index += 1) view.setUint8(at + index, value.charCodeAt(index));
  };
  text(0, "RIFF");
  view.setUint32(4, HEADER - 8 + bytes, true);
  text(8, "WAVEfmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, channels, true);
  view.setUint32(24, rate, true);
  view.setUint32(28, rate * channels * 2, true);
  view.setUint16(32, channels * 2, true);
  view.setUint16(34, 16, true);
  text(36, "data");
  view.setUint32(40, bytes, true);
  return view.buffer as ArrayBuffer;
}

/** How long a Vorbis clip in Ogg says it is, from its start to its end: the page also plays the rest of its last block,
 * which is no sound of the clip. NaN for any other file, and one of several streams. */
export function vorbisSeconds(file: DataView): number {
  const word = (at: number) => (at + 4 <= file.byteLength ? file.getUint32(at) : 0);
  const PAGE = 0x4f676753; // "OggS"
  if (word(0) !== PAGE || word(28) !== 0x01766f72) return NaN; // "\x01vor"
  let last = file.byteLength - 27;
  while (last > 0 && word(last) !== PAGE) last -= 1;
  if (last <= 0 || word(last + 14) !== word(14)) return NaN; // the stream's number
  return (Number(file.getBigInt64(last + 6, true)) - vorbisStart(file, last)) / file.getUint32(40, true);
}

// The sample a Vorbis clip starts at: where its first page with sound ends, less the sound on it. That is 0, a little
// later as FFmpeg writes them, or before 0 in a clip trimmed without encoding it anew. If that page is the ``last``, less
// sound means that the end was cut off, not the start.
function vorbisStart(file: DataView, last: number): number {
  const byte = (at: number) => (at < file.byteLength ? file.getUint8(at) : 0);
  const sizes = byte(56); // of the two blocks: the short one's exponent, then the long one's
  let packets = 0; // the first three are headers
  let [sound, before, size] = [0, 0, 0];
  for (let page = 0; page < last; ) {
    const segments = byte(page + 26);
    let at = page + 27 + segments;
    for (let index = 0; index < segments; index += 1) {
      const length = byte(page + 27 + index);
      size ||= 1 << (byte(at) & 2 ? sizes >> 4 : sizes & 15);
      at += length;
      if (length === 255) continue; // the packet goes on
      if (packets > 3) sound += (before + size) / 4;
      [before, size] = [size, 0];
      packets += 1;
    }
    if (packets > 4) {
      const start = Number(file.getBigInt64(page + 6, true)) - sound;
      return start < 1 << (sizes >> 4) ? start : 0;
    }
    page = at;
  }
  return 0;
}
