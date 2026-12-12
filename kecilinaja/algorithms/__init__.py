"""Registry algoritma kompresi yang tersedia di KecilinAja."""

from dataclasses import dataclass
from typing import Callable, Dict, List

from . import huffman, lz77, rle


@dataclass(frozen=True)
class AlgorithmSpec:
    """Metadata dan fungsi kompresi/dekompresi untuk satu algoritma."""

    id: str
    name: str
    extension: str
    description: str
    compress: Callable[[bytes], bytes]
    decompress: Callable[[bytes], bytes]


ALGORITHMS: Dict[str, AlgorithmSpec] = {
    "RLE": AlgorithmSpec(
        id="RLE",
        name="RLE",
        extension=".rle",
        description="Meringkas byte identik yang berulang secara berurutan; cocok untuk data sederhana atau gambar bitmap polos.",
        compress=rle.compress,
        decompress=rle.decompress,
    ),
    "HUFFMAN": AlgorithmSpec(
        id="HUFFMAN",
        name="Huffman",
        extension=".huff",
        description="Memberi kode bit lebih pendek pada byte yang sering muncul; efektif untuk teks dan data berpola frekuensi.",
        compress=huffman.compress,
        decompress=huffman.decompress,
    ),
    "LZ77": AlgorithmSpec(
        id="LZ77",
        name="LZ77",
        extension=".kres",
        description="Mengganti pola kata atau byte yang berulang dengan referensi ke kemunculan sebelumnya; serbaguna untuk berbagai jenis file.",
        compress=lz77.compress,
        decompress=lz77.decompress,
    ),
}

ALGORITHM_ORDER: List[str] = ["RLE", "HUFFMAN", "LZ77"]


def get_algorithm(algo_id: str) -> AlgorithmSpec:
    """Ambil spesifikasi algoritma berdasarkan ID (case-insensitive)."""
    key = algo_id.strip().upper()
    if key not in ALGORITHMS:
        raise ValueError(f"Algoritma tidak dikenal: {algo_id}")
    return ALGORITHMS[key]
