"""Writes goldens/unchanged.onnx: in the place of Dialogue's model (81 MB), one that gives back what it gets. With it the
tests go the whole way, from the download to the card, on every computer. And goldens/rumble.onnx, which leaves only what
is below 190 Hz: loud enough, but no speech any more. ONNX is protobuf; this needs nothing else."""

import struct
from pathlib import Path


def number(value: int) -> bytes:
    out = b""
    while value > 127:
        out, value = out + bytes([value & 127 | 128]), value >> 7
    return out + bytes([value])


def put(field: int, value: int | str | bytes) -> bytes:
    if isinstance(value, int):
        return number(field << 3) + number(value)
    value = value.encode() if isinstance(value, str) else value
    return number(field << 3 | 2) + number(len(value)) + value


def tensor(name: str, *dims: int | str) -> bytes:
    shape = b"".join(put(1, put(1, dim) if isinstance(dim, int) else put(2, dim)) for dim in dims)
    return put(1, name) + put(2, put(1, put(1, 1) + put(2, shape)))


PERM = put(1, "perm") + b"".join(put(8, axis) for axis in (0, 2, 1, 3)) + put(20, 7)
IN_AND_OUT = put(11, tensor("spec", 1, "frames", 1025, 2)) + put(12, tensor("speech", 1, 1025, "frames", 2))
SHARES = struct.pack("<1025f", *(float(low < 8) for low in range(1025)))


def turned(output: str) -> bytes:
    return put(1, put(1, "spec") + put(2, output) + put(4, "Transpose") + put(5, PERM))


def model(name: str, graph: bytes) -> bytes:
    graph += put(2, name) + IN_AND_OUT
    return put(1, 8) + put(2, "snappy!") + put(7, graph) + put(8, put(1, "") + put(2, 17))


UNCHANGED = model("unchanged", turned("speech"))
KEPT = put(5, b"".join(put(1, size) for size in (1, 1025, 1, 1)) + put(2, 1) + put(8, "shares") + put(9, SHARES))
TIMES = put(1, put(1, "all") + put(1, "shares") + put(2, "speech") + put(4, "Mul"))
RUMBLE = model("rumble", turned("all") + TIMES + KEPT)

if __name__ == "__main__":
    for name, made in (("unchanged", UNCHANGED), ("rumble", RUMBLE)):
        (Path(__file__).parent / "goldens" / f"{name}.onnx").write_bytes(made)
