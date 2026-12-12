"""Implementasi algoritma LZ77 (sliding window) dari nol."""

import struct

WINDOW_SIZE = 4096  # Jendela pencarian mundur (12 bit: jarak 1..4096)
MIN_MATCH = 3       # Panjang kecocokan minimal agar lebih hemat dari token 2 byte
MAX_MATCH = 18      # Panjang kecocokan maksimal (MIN_MATCH + 15, muat di 4 bit)
HASH_SIZE = 65536   # Ukuran tabel hash 16-bit untuk pencarian cepat 3 byte


def compress(data: bytes) -> bytes:
    """Kompres data biner menggunakan LZ77 dengan format token 8-grup (mirip LZSS).

    Setiap grup berisi 1 byte penanda (flags) diikuti hingga 8 token:
    - Bit 0: 1 byte literal apa adanya.
    - Bit 1: 2 byte referensi (offset 12-bit, length 4-bit).
    """
    n = len(data)
    if n == 0:
        return b""

    head = [-1] * HASH_SIZE
    out = bytearray()
    pos = 0

    while pos < n:
        flag_pos = len(out)
        out.append(0)  # Placeholder untuk byte flags
        flags = 0

        for bit_idx in range(8):
            if pos >= n:
                break

            match_len = 0
            match_offset = 0

            if pos + MIN_MATCH <= n:
                b0 = data[pos]
                b1 = data[pos + 1]
                b2 = data[pos + 2]
                h = ((b0 << 8) ^ (b1 << 4) ^ b2) & 0xFFFF
                cand = head[h]
                head[h] = pos

                if cand != -1:
                    offset = pos - cand
                    if (
                        1 <= offset <= WINDOW_SIZE
                        and data[cand] == b0
                        and data[cand + 1] == b1
                        and data[cand + 2] == b2
                    ):
                        limit = min(MAX_MATCH, n - pos)
                        mlen = 3
                        while mlen < limit and data[cand + mlen] == data[pos + mlen]:
                            mlen += 1
                        match_len = mlen
                        match_offset = offset

            if match_len >= MIN_MATCH:
                flags |= 1 << bit_idx
                packed = ((match_offset - 1) << 4) | (match_len - MIN_MATCH)
                out.extend(struct.pack(">H", packed))
                pos += match_len
            else:
                out.append(data[pos])
                pos += 1

        out[flag_pos] = flags

    return bytes(out)


def decompress(data: bytes) -> bytes:
    """Dekompresi data hasil fungsi compress() LZ77 menjadi bytes asli."""
    n = len(data)
    if n == 0:
        return b""

    out = bytearray()
    pos = 0

    while pos < n:
        flags = data[pos]
        pos += 1

        if pos >= n:
            raise ValueError("Data LZ77 rusak: byte penanda tidak memiliki token.")

        for bit_idx in range(8):
            if pos >= n:
                if (flags >> bit_idx) != 0:
                    raise ValueError("Data LZ77 rusak: token akhir terpotong.")
                break

            if (flags >> bit_idx) & 1:
                if pos + 2 > n:
                    raise ValueError("Data LZ77 rusak: token referensi terpotong.")
                packed = (data[pos] << 8) | data[pos + 1]
                pos += 2

                offset = (packed >> 4) + 1
                length = (packed & 0x0F) + MIN_MATCH

                if offset > len(out):
                    raise ValueError("Data LZ77 rusak: offset melampaui data yang tersedia.")

                start = len(out) - offset
                for j in range(length):
                    out.append(out[start + j])
            else:
                out.append(data[pos])
                pos += 1

    return bytes(out)
