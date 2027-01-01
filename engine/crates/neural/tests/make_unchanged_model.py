"""Writes goldens/unchanged.onnx: in the place of Dialogue's model (81 MB), one that gives back what it gets. With it the
tests go the whole way, from the download to the card, on every computer. ONNX is protobuf; this needs nothing else."""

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
NODE = put(1, "spec") + put(2, "speech") + put(4, "Transpose") + put(5, PERM)
GRAPH = (
    put(1, NODE)
    + put(2, "unchanged")
    + put(11, tensor("spec", 1, "frames", 1025, 2))
    + put(12, tensor("speech", 1, 1025, "frames", 2))
)
MODEL = put(1, 8) + put(2, "snappy!") + put(7, GRAPH) + put(8, put(1, "") + put(2, 17))

if __name__ == "__main__":
    (Path(__file__).parent / "goldens" / "unchanged.onnx").write_bytes(MODEL)
