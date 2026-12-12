"""Unit test untuk algoritma RLE, Huffman, dan LZ77."""

import os
import unittest

from kecilinaja.algorithms import ALGORITHM_ORDER, get_algorithm


class TestAlgorithms(unittest.TestCase):
    """Memastikan kompresi dan dekompresi identik byte per byte."""

    def _assert_roundtrip_all(self, sample: bytes, label: str) -> None:
        for algo_id in ALGORITHM_ORDER:
            spec = get_algorithm(algo_id)
            with self.subTest(algorithm=algo_id, case=label):
                compressed = spec.compress(sample)
                restored = spec.decompress(compressed)
                self.assertEqual(
                    restored,
                    sample,
                    f"{algo_id} gagal mengembalikan data identik untuk kasus: {label}",
                )

    def test_empty_data(self) -> None:
        self._assert_roundtrip_all(b"", "kosong 0 byte")

    def test_single_byte(self) -> None:
        self._assert_roundtrip_all(b"A", "1 byte")
        self._assert_roundtrip_all(b"\x00", "1 byte nol")

    def test_single_repeated_symbol(self) -> None:
        self._assert_roundtrip_all(b"K" * 5000, "1 simbol berulang 5000x")

    def test_text_indonesia(self) -> None:
        text = (
            "KecilinAja adalah aplikasi kompresi berkas untuk tugas Teknik Informatika. "
            "Algoritma RLE, Huffman, dan LZ77 diuji agar hasil dekompresi identik.\n"
        ) * 50
        self._assert_roundtrip_all(text.encode("utf-8"), "teks berulang")

    def test_all_byte_values(self) -> None:
        all_bytes = bytes(range(256)) * 10
        self._assert_roundtrip_all(all_bytes, "semua nilai byte 0x00..0xFF")

    def test_random_incompressible_data(self) -> None:
        rng_data = os.urandom(32 * 1024)
        self._assert_roundtrip_all(rng_data, "data acak 32 KB")

    def test_lz77_overlap_run(self) -> None:
        # Pola dengan offset kecil dan panjang match > offset
        pattern = b"ABABABABABABABAB" * 200 + b"ZZZZZZZZZZZZZZZZZZZZ"
        self._assert_roundtrip_all(pattern, "pola overlap LZ77")

    def test_rle_compression_effectiveness(self) -> None:
        rle = get_algorithm("RLE")
        data = b"A" * 1000 + b"B" * 1000
        compressed = rle.compress(data)
        self.assertLess(len(compressed), len(data) // 10)
        self.assertEqual(rle.decompress(compressed), data)

    def test_huffman_compression_effectiveness(self) -> None:
        huffman = get_algorithm("HUFFMAN")
        data = (b"A" * 70 + b"B" * 20 + b"C" * 10) * 100
        compressed = huffman.compress(data)
        self.assertLess(len(compressed), len(data))
        self.assertEqual(huffman.decompress(compressed), data)

    def test_lz77_compression_effectiveness(self) -> None:
        lz77 = get_algorithm("LZ77")
        data = b"Algoritma LZ77 mencari pola yang pernah muncul sebelumnya. " * 100
        compressed = lz77.compress(data)
        self.assertLess(len(compressed), len(data))
        self.assertEqual(lz77.decompress(compressed), data)

    def test_corrupted_inputs_raise_value_error(self) -> None:
        rle = get_algorithm("RLE")
        huffman = get_algorithm("HUFFMAN")
        lz77 = get_algorithm("LZ77")

        with self.assertRaises(ValueError):
            rle.decompress(b"\x05ABC")  # Klaim 6 byte literal, tersedia hanya 3

        with self.assertRaises(ValueError):
            rle.decompress(b"\x80")  # Klaim run tanpa byte isi

        with self.assertRaises(ValueError):
            huffman.decompress(b"\x00\x01")  # Header terlalu pendek

        valid_huff = huffman.compress(b"Contoh data Huffman yang valid" * 10)
        with self.assertRaises(ValueError):
            huffman.decompress(valid_huff[:-3])  # Bitstream terpotong

        with self.assertRaises(ValueError):
            lz77.decompress(b"\x01\x00\x00")  # Offset melebihi output kosong

        with self.assertRaises(ValueError):
            lz77.decompress(b"\x01")  # Byte flags tanpa token


if __name__ == "__main__":
    unittest.main()
