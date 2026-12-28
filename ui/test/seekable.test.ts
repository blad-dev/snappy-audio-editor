import { afterEach, describe, expect, it, vi } from "vitest";

import { copyOf, header, samples, seekableCopy, vorbisSeconds } from "../src/editor/seekable";

const made: Blob[] = [];
const freed: string[] = [];
const urls = { createObjectURL: (blob: Blob) => `blob:${made.push(blob)}`, revokeObjectURL: (url: string) => void freed.push(url) };

afterEach(() => {
  made.length = 0;
  freed.length = 0;
  vi.unstubAllGlobals();
});

/** jsdom's blobs can't be read as bytes directly. */
function bytes(blob: Blob): Promise<DataView> {
  return new Promise((resolve) => {
    const reader = new FileReader();
    reader.onload = () => resolve(new DataView(reader.result as ArrayBuffer));
    reader.readAsArrayBuffer(blob);
  });
}

async function pcm(blob: Blob, from = 0): Promise<number[]> {
  const view = await bytes(blob);
  return Array.from({ length: (view.byteLength - from) / 2 }, (_, index) => view.getInt16(from + index * 2, true));
}

/** An Ogg Vorbis file's bytes that ``vorbisSeconds`` reads: the first page with the format, and the last with its end. */
function vorbis({ rate = 44100, granule = 44100n, serial = 7, last = 7 } = {}): DataView {
  const view = new DataView(new ArrayBuffer(200));
  view.setUint32(0, 0x4f676753);
  view.setUint32(14, serial);
  view.setUint32(28, 0x01766f72);
  view.setUint32(40, rate, true);
  view.setUint32(120, 0x4f676753);
  view.setBigInt64(126, granule, true);
  view.setUint32(134, last);
  return view;
}

/** An Ogg Vorbis file with pages of sound: of each its end and its packets, L for a long block (2048), s for a short (256). */
function pages(...sound: Array<[end: number, packets: string]>): DataView {
  const bytes: number[] = [];
  const page = (granule: number, packets: number[][]) => {
    const head = new DataView(new ArrayBuffer(27));
    head.setUint32(0, 0x4f676753);
    head.setBigInt64(6, BigInt(granule), true);
    head.setUint32(14, 7);
    head.setUint8(26, packets.length);
    bytes.push(...new Uint8Array(head.buffer), ...packets.map((packet) => packet.length), ...packets.flat());
  };
  const format = new DataView(new ArrayBuffer(30));
  format.setUint32(0, 0x01766f72);
  format.setUint32(12, 48000, true);
  format.setUint8(28, 0xb8);
  page(0, [[...new Uint8Array(format.buffer)]]);
  page(0, [[3, 1], [5, 1]]);
  for (const [end, packets] of sound) page(end, [...packets].map((kind) => [kind === "L" ? 2 : 0, 9]));
  return new DataView(Uint8Array.from(bytes).buffer);
}

describe("the WAV copy a part of a clip plays from (SPEC C59)", () => {
  it("has a 16-bit PCM header", () => {
    const view = new DataView(header(12, 2, 48000));
    const text = (at: number) => String.fromCharCode(...Array.from({ length: 4 }, (_, index) => view.getUint8(at + index)));
    expect([text(0), text(8), text(12), text(36)]).toEqual(["RIFF", "WAVE", "fmt ", "data"]);
    expect([view.byteLength, view.getUint32(4, true), view.getUint32(16, true)]).toEqual([44, 48, 16]);
    expect([view.getUint16(20, true), view.getUint16(22, true), view.getUint32(24, true)]).toEqual([1, 2, 48000]);
    expect([view.getUint32(28, true), view.getUint16(32, true), view.getUint16(34, true)]).toEqual([192000, 4, 16]);
    expect(view.getUint32(40, true)).toBe(12);
  });

  it("interleaves the channels, and holds loud samples to the range", async () => {
    const blob = await samples([Float32Array.of(0, 1, -2), Float32Array.of(0.5, -0.5, 0)], 3);
    expect(await pcm(blob)).toEqual([0, 16384, 32767, -16383, -32767, 0]);
    expect((await samples([], 3)).size).toBe(0);
  });

  it("holds every sample of a clip made in several goes, and only as many as asked", async () => {
    const frames = (1 << 18) + 5;
    const channel = Float32Array.from({ length: frames }, (_, index) => (index % 100) / 100);
    const values = await pcm(await samples([channel], frames - 1));
    expect(values).toHaveLength(frames - 1);
    expect(values.every((value, index) => value === Math.round(channel[index] * 32767))).toBe(true);
  });

  it("ends at the sample where the part ends, and is made anew only for another end", async () => {
    vi.stubGlobal("URL", urls);
    const sound = copyOf(await samples([Float32Array.from({ length: 480 }, (_, index) => index / 1000)], 480), 1, 48000);
    expect(sound.upTo(3)).toBe("blob:1");
    expect(sound.upTo(3)).toBe("blob:1");
    expect(sound.endMs).toBe(3);
    const part = await pcm(made[0], 44);
    expect(part).toHaveLength(144);
    expect(part[143]).toBe(Math.round(0.143 * 32767));
    expect((await bytes(made[0])).getUint32(40, true)).toBe(288);
    expect(sound.upTo(Infinity)).toBe("blob:2");
    expect(freed).toEqual(["blob:1"]);
    expect(made[1].size).toBe(44 + 960);
    sound.free();
    sound.free();
    expect(freed).toEqual(["blob:1", "blob:2"]);
    expect(sound.upTo(Infinity)).toBe("blob:3");
  });
});

describe("a Vorbis clip's own length", () => {
  it("is what its last page says", () => {
    expect(vorbisSeconds(vorbis({ granule: 22050n }))).toBe(0.5);
  });

  it("knows the start of a Vorbis clip that does not start at 0, as FFmpeg writes them", () => {
    const samples = (view: DataView) => Math.round(vorbisSeconds(view) * 48000);
    // s to s: 128 samples, s to L: 576, L to L: 1024; the first packet only starts the decoder.
    expect(samples(pages([139 + 576, "sL"], [139 + 576 + 2048, "LL"]))).toBe(576 + 2048);
    expect(samples(pages([576, "sL"], [576 + 2048, "LL"]))).toBe(576 + 2048);
    expect(samples(pages([128 + 576, "ssL"], [128 + 576 + 1000, "L"]))).toBe(128 + 576 + 1000);
    expect(samples(pages([500, "sL"]))).toBe(500); // one page only: what is missing was taken off its end
    expect(samples(pages([100, "sL"], [1000, "L"]))).toBe(1476); // trimmed without encoding it anew: from 476 before 0
    expect(samples(pages([9000, "sL"], [9500, "L"]))).toBe(9500); // no start that can be
  });

  it("is unknown for another format, for several streams and for a broken file", () => {
    expect(vorbisSeconds(new DataView(new ArrayBuffer(8)))).toBeNaN();
    expect(vorbisSeconds(new DataView(new ArrayBuffer(200)))).toBeNaN();
    expect(vorbisSeconds(vorbis({ last: 8 }))).toBeNaN();
    const opus = vorbis();
    opus.setUint32(28, 0x4f707573);
    expect(vorbisSeconds(opus)).toBeNaN();
    const cut = vorbis();
    cut.setUint32(120, 0);
    expect(vorbisSeconds(cut)).toBeNaN();
  });
});

describe("making the copy", () => {
  function page(response: Partial<Response>, length = 2): ReturnType<typeof vi.fn> {
    const fetched = vi.fn(async () => ({ ok: true, arrayBuffer: async () => new ArrayBuffer(8), ...response }));
    vi.stubGlobal("fetch", fetched);
    vi.stubGlobal(
      "OfflineAudioContext",
      class {
        async decodeAudioData() {
          const channels = [new Float32Array(length), new Float32Array(length)];
          return { numberOfChannels: 2, sampleRate: 44100, length, getChannelData: (index: number) => channels[index] };
        }
      },
    );
    vi.stubGlobal("URL", urls);
    return fetched;
  }

  it("holds every channel of the decoded clip", async () => {
    const fetched = page({});
    const sound = (await seekableCopy("a.mp3"))!;
    expect(fetched).toHaveBeenCalledWith("a.mp3");
    expect(made).toEqual([]); // a file only once it is known where it ends
    expect(sound.upTo(Infinity)).toBe("blob:1");
    expect(made[0].type).toBe("audio/wav");
    expect(made[0].size).toBe(44 + 2 * 2 * 2);
  });

  it("leaves out what the page adds to a Vorbis clip's end, and nothing when the lengths don't fit at all", async () => {
    const frames = async (granule: bigint) => {
      page({ arrayBuffer: async () => vorbis({ granule }).buffer as ArrayBuffer }, 44100);
      (await seekableCopy("a.ogg"))!.upTo(Infinity);
      return (made[made.length - 1].size - 44) / 4;
    };
    expect(await frames(43500n)).toBe(43500);
    expect(await frames(44100n)).toBe(44100);
    expect(await frames(50000n)).toBe(44100);
    expect(await frames(20000n)).toBe(44100);
  });

  it("is none for a file that can't be read or decoded", async () => {
    page({ ok: false });
    expect(await seekableCopy("gone.ogg")).toBeNull();
    page({ arrayBuffer: () => Promise.reject(new Error("broken")) });
    expect(await seekableCopy("broken.ogg")).toBeNull();
  });

  it("isn't tried in a page that can't decode", async () => {
    const fetched = page({});
    vi.stubGlobal("OfflineAudioContext", undefined);
    expect(await seekableCopy("a.ogg")).toBeNull();
    expect(fetched).not.toHaveBeenCalled();
  });
});
