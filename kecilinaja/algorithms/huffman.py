"""Implementasi algoritma Huffman Coding dari nol."""

import heapq
import struct
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple


@dataclass
class _Node:
    """Simpul pohon Huffman."""

    freq: int
    symbol: Optional[int] = None
    left: Optional["_Node"] = None
    right: Optional["_Node"] = None


def _build_tree(freq_table: List[Tuple[int, int]]) -> _Node:
    """Bangun pohon Huffman secara deterministik dari daftar (simbol, frekuensi)."""
    heap: List[Tuple[int, int, _Node]] = []
    tie_id = 0

    for symbol, freq in freq_table:
        node = _Node(freq=freq, symbol=symbol)
        heapq.heappush(heap, (freq, tie_id, node))
        tie_id += 1

    while len(heap) > 1:
        freq1, _, left = heapq.heappop(heap)
        freq2, _, right = heapq.heappop(heap)
        merged = _Node(freq=freq1 + freq2, left=left, right=right)
        heapq.heappush(heap, (merged.freq, tie_id, merged))
        tie_id += 1

    return heap[0][2]


def _build_codes(
    node: _Node,
    prefix_code: int = 0,
    bit_length: int = 0,
    codes: Optional[Dict[int, Tuple[int, int]]] = None,
) -> Dict[int, Tuple[int, int]]:
    """Bangun tabel kode (nilai_bit, panjang_bit) untuk tiap simbol daun."""
    if codes is None:
        codes = {}

    if node.symbol is not None:
        # Kasus khusus: hanya ada 1 simbol unik -> beri kode 1 bit (0)
        if bit_length == 0:
            codes[node.symbol] = (0, 1)
        else:
            codes[node.symbol] = (prefix_code, bit_length)
        return codes

    if node.left is not None:
        _build_codes(node.left, prefix_code << 1, bit_length + 1, codes)
    if node.right is not None:
        _build_codes(node.right, (prefix_code << 1) | 1, bit_length + 1, codes)

    return codes


def compress(data: bytes) -> bytes:
    """Kompres data biner menggunakan Huffman Coding.

    Format output:
    - 4 byte (uint32 BE): panjang data asli
    - 1 byte            : (jumlah simbol unik - 1)
    - N * 5 byte        : tiap simbol (1 byte simbol + 4 byte frekuensi uint32 BE)
    - Sisa bytes        : deretan bit terkompresi (MSB-first)
    """
    if not data:
        return b""

    # Hitung frekuensi byte 0..255 (memakai bytes.count agar cepat di Python)
    freq_table: List[Tuple[int, int]] = []
    for sym in range(256):
        count = data.count(sym)
        if count > 0:
            freq_table.append((sym, count))

    root = _build_tree(freq_table)
    codes = _build_codes(root)

    # Susun header tabel frekuensi
    out = bytearray()
    out.extend(struct.pack(">IB", len(data), len(freq_table) - 1))
    for sym, freq in freq_table:
        out.extend(struct.pack(">BI", sym, freq))

    # Tulis bit hasil encoding ke buffer byte
    bit_buf = 0
    bit_count = 0

    for byte_val in data:
        code, blen = codes[byte_val]
        bit_buf = (bit_buf << blen) | code
        bit_count += blen
        while bit_count >= 8:
            bit_count -= 8
            out.append((bit_buf >> bit_count) & 0xFF)
            bit_buf &= (1 << bit_count) - 1

    if bit_count > 0:
        out.append((bit_buf << (8 - bit_count)) & 0xFF)

    return bytes(out)


def decompress(data: bytes) -> bytes:
    """Dekompresi data hasil fungsi compress() Huffman menjadi bytes asli."""
    if not data:
        return b""

    if len(data) < 5:
        raise ValueError("Data Huffman rusak: header terlalu pendek.")

    orig_len, unique_minus_one = struct.unpack(">IB", data[:5])
    unique_count = unique_minus_one + 1
    header_end = 5 + unique_count * 5

    if len(data) < header_end:
        raise ValueError("Data Huffman rusak: tabel frekuensi tidak lengkap.")

    freq_table: List[Tuple[int, int]] = []
    pos = 5
    total_freq = 0
    for _ in range(unique_count):
        sym, freq = struct.unpack(">BI", data[pos : pos + 5])
        if freq == 0:
            raise ValueError("Data Huffman rusak: frekuensi bernilai nol.")
        freq_table.append((sym, freq))
        total_freq += freq
        pos += 5

    if total_freq != orig_len:
        raise ValueError("Data Huffman rusak: jumlah frekuensi tidak cocok dengan ukuran asli.")

    root = _build_tree(freq_table)

    payload = data[header_end:]

    # Kasus khusus 1 simbol unik
    if root.symbol is not None:
        expected_bytes = (orig_len + 7) // 8
        if len(payload) < expected_bytes:
            raise ValueError("Data Huffman rusak: bitstream simbol tunggal terpotong.")
        return bytes([root.symbol]) * orig_len

    out = bytearray()
    node = root

    for byte_val in payload:
        for shift in range(7, -1, -1):
            bit = (byte_val >> shift) & 1
            node = node.right if bit else node.left  # type: ignore[assignment]
            if node is None:
                raise ValueError("Data Huffman rusak: jalur pohon tidak valid.")
            if node.symbol is not None:
                out.append(node.symbol)
                if len(out) == orig_len:
                    return bytes(out)
                node = root

    if len(out) != orig_len:
        raise ValueError("Data Huffman rusak: bitstream terpotong sebelum selesai.")

    return bytes(out)
