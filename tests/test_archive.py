"""Unit test untuk format arsip KecilinAja (.kres, .rle, .huff)."""

import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path

from kecilinaja.archive import (
    ALGO_TO_CODE,
    CHUNK_COMPRESSED,
    CHUNK_HEADER_STRUCT,
    CHUNK_RAW,
    DEFAULT_CHUNK_SIZE,
    FORMAT_VERSION,
    HEADER_STRUCT,
    MAGIC,
    SOURCE_FOLDER,
    ArchiveCancelledError,
    CorruptArchiveError,
    DestinationExistsError,
    UnsafePathError,
    compare_algorithms,
    compress_to_archive,
    decompress_from_archive,
    default_output_path,
    inspect_archive,
)


def _craft_custom_archive(
    archive_path: Path,
    root_name: str,
    entries: list,
    payload: bytes = b"",
    algo_id: str = "LZ77",
    source_type: int = SOURCE_FOLDER,
) -> None:
    """Helper untuk membuat file arsip uji (termasuk kasus path berbahaya)."""
    meta = {
        "root_name": root_name,
        "total_original_size": sum(e.get("size", 0) for e in entries if not e.get("is_dir")),
        "entries": entries,
    }
    meta_bytes = json.dumps(meta, separators=(",", ":")).encode("utf-8")
    meta_sha = hashlib.sha256(meta_bytes).digest()
    header = HEADER_STRUCT.pack(
        MAGIC,
        FORMAT_VERSION,
        ALGO_TO_CODE[algo_id],
        source_type,
        DEFAULT_CHUNK_SIZE,
        len(meta_bytes),
        meta_sha,
    )
    archive_path.write_bytes(header + meta_bytes + payload)


class TestArchiveFormat(unittest.TestCase):
    """Menguji seluruh perilaku arsip file & folder, keamanan, dan error handling."""

    def test_extensions_for_each_algorithm(self) -> None:
        sample = Path("contoh.txt")
        self.assertEqual(default_output_path(sample, "RLE").suffix, ".rle")
        self.assertEqual(default_output_path(sample, "HUFFMAN").suffix, ".huff")
        self.assertEqual(default_output_path(sample, "LZ77").suffix, ".kres")

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            src = tmp_dir / "uji.txt"
            src.write_bytes(b"Halo KecilinAja! " * 30)

            for algo_id, expected_ext in [("RLE", ".rle"), ("HUFFMAN", ".huff"), ("LZ77", ".kres")]:
                with self.subTest(algo=algo_id):
                    arc = default_output_path(src, algo_id)
                    self.assertEqual(arc.suffix, expected_ext)
                    res = compress_to_archive(src, arc, algo_id)
                    self.assertEqual(res.archive_size, arc.stat().st_size)
                    self.assertGreater(res.elapsed_seconds, 0.0)

                    out_dir = tmp_dir / f"out_{algo_id}"
                    dec = decompress_from_archive(arc, out_dir)
                    self.assertEqual(dec.output_path.read_bytes(), src.read_bytes())

    def test_nested_folder_and_empty_subfolder(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            src_folder = tmp_dir / "ProyekTI"
            (src_folder / "bab1").mkdir(parents=True)
            (src_folder / "bab2" / "lampiran").mkdir(parents=True)
            (src_folder / "folder_kosong").mkdir(parents=True)

            (src_folder / "readme.txt").write_text("Dokumentasi utama\n" * 20, encoding="utf-8")
            (src_folder / "bab1" / "kode.py").write_text("print('Halo')\n" * 40, encoding="utf-8")
            (src_folder / "bab2" / "lampiran" / "data.bin").write_bytes(bytes(range(256)) * 4)

            archive_path = tmp_dir / "ProyekTI.kres"
            comp_res = compress_to_archive(src_folder, archive_path, "LZ77")
            self.assertTrue(comp_res.is_folder)
            self.assertEqual(comp_res.file_count, 3)
            self.assertEqual(comp_res.dir_count, 4)

            extract_dir = tmp_dir / "extracted"
            dec_res = decompress_from_archive(archive_path, extract_dir)
            restored = dec_res.output_path

            self.assertTrue((restored / "folder_kosong").is_dir())
            self.assertEqual(
                (restored / "readme.txt").read_bytes(),
                (src_folder / "readme.txt").read_bytes(),
            )
            self.assertEqual(
                (restored / "bab1" / "kode.py").read_bytes(),
                (src_folder / "bab1" / "kode.py").read_bytes(),
            )
            self.assertEqual(
                (restored / "bab2" / "lampiran" / "data.bin").read_bytes(),
                (src_folder / "bab2" / "lampiran" / "data.bin").read_bytes(),
            )

    def test_empty_folder_only(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            empty_dir = tmp_dir / "FolderKosong"
            empty_dir.mkdir()

            arc = tmp_dir / "FolderKosong.huff"
            comp_res = compress_to_archive(empty_dir, arc, "HUFFMAN")
            self.assertTrue(comp_res.is_folder)
            self.assertEqual(comp_res.file_count, 0)
            self.assertEqual(comp_res.original_size, 0)
            self.assertFalse(comp_res.is_smaller)
            self.assertTrue(comp_res.notice)

            out_dir = tmp_dir / "out"
            dec_res = decompress_from_archive(arc, out_dir)
            self.assertTrue(dec_res.output_path.is_dir())
            self.assertEqual(list(dec_res.output_path.iterdir()), [])

    def test_empty_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            empty_file = tmp_dir / "kosong.txt"
            empty_file.write_bytes(b"")

            arc = tmp_dir / "kosong.txt.rle"
            comp_res = compress_to_archive(empty_file, arc, "RLE")
            self.assertEqual(comp_res.original_size, 0)
            self.assertFalse(comp_res.is_smaller)
            self.assertIn("0 byte", comp_res.notice)

            out_dir = tmp_dir / "out"
            dec_res = decompress_from_archive(arc, out_dir)
            self.assertEqual(dec_res.output_path.read_bytes(), b"")
            self.assertEqual(dec_res.restored_size, 0)

    def test_multi_chunk_file_and_raw_chunk_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            # Lebih besar dari 1 chunk default (256 KB): ~640 KB
            # Chunk 1 & 2 sangat berulang, bagian akhir data acak tidak bisa dikecilkan
            repetitive = b"KECILINAJA_DATA_BERULANG_" * 15000  # ~375 KB (> 1 chunk)
            incompressible = os.urandom(300 * 1024)            # ~300 KB (> 1 chunk)
            full_data = repetitive + incompressible

            src = tmp_dir / "besar.bin"
            src.write_bytes(full_data)

            progress_calls = []
            arc = tmp_dir / "besar.bin.kres"
            res = compress_to_archive(
                src,
                arc,
                "LZ77",
                progress_callback=lambda done, total, msg: progress_calls.append((done, total)),
            )

            self.assertGreater(res.compressed_chunks, 0)
            self.assertGreater(res.raw_chunks, 0)
            self.assertGreater(len(progress_calls), 2)
            self.assertEqual(res.archive_size, arc.stat().st_size)

            out_dir = tmp_dir / "out"
            dec = decompress_from_archive(arc, out_dir)
            self.assertEqual(dec.output_path.read_bytes(), full_data)

    def test_completely_incompressible_file_stores_raw_and_informs_user(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            src = tmp_dir / "acak.bin"
            raw = os.urandom(40 * 1024)
            src.write_bytes(raw)

            arc = tmp_dir / "acak.bin.kres"
            res = compress_to_archive(src, arc, "LZ77")
            self.assertEqual(res.compressed_chunks, 0)
            self.assertGreater(res.raw_chunks, 0)
            self.assertFalse(res.is_smaller)
            self.assertIn("tidak dapat dikecilkan", res.notice.lower())

            out_dir = tmp_dir / "out"
            dec = decompress_from_archive(arc, out_dir)
            self.assertEqual(dec.output_path.read_bytes(), raw)

    def test_corrupted_archives_rejected_cleanly(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            src = tmp_dir / "asli.txt"
            src.write_bytes(b"Data penting untuk verifikasi SHA-256. " * 25)
            arc = tmp_dir / "asli.txt.huff"
            compress_to_archive(src, arc, "HUFFMAN")
            valid_bytes = bytearray(arc.read_bytes())

            # 1. Magic bytes salah
            bad_magic = tmp_dir / "bad_magic.huff"
            b1 = bytearray(valid_bytes)
            b1[:4] = b"NOPE"
            bad_magic.write_bytes(b1)
            with self.assertRaises(CorruptArchiveError):
                decompress_from_archive(bad_magic, tmp_dir / "out1")

            # 2. Header terlalu pendek
            too_short = tmp_dir / "short.huff"
            too_short.write_bytes(b"KRES\x01")
            with self.assertRaises(CorruptArchiveError):
                decompress_from_archive(too_short, tmp_dir / "out2")

            # 3. File terpotong di tengah payload
            truncated = tmp_dir / "truncated.huff"
            truncated.write_bytes(valid_bytes[:-5])
            out3 = tmp_dir / "out3"
            with self.assertRaises(CorruptArchiveError):
                decompress_from_archive(truncated, out3)
            # Pastikan tidak meninggalkan file hasil rusak di folder tujuan
            self.assertFalse((out3 / "asli.txt").exists())

            # 4. Satu bit di payload diubah (SHA-256 harus gagal)
            flipped = tmp_dir / "flipped.huff"
            b4 = bytearray(valid_bytes)
            b4[-2] ^= 0x01
            flipped.write_bytes(b4)
            with self.assertRaises(CorruptArchiveError):
                decompress_from_archive(flipped, tmp_dir / "out4")

    def test_path_traversal_blocked(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            out_dir = tmp_dir / "aman"
            out_dir.mkdir()
            empty_sha = hashlib.sha256(b"").hexdigest()

            malicious_cases = [
                ("Folder", [{"path": "../kabur.txt", "is_dir": False, "size": 0, "sha256": empty_sha, "chunk_count": 0}]),
                ("Folder", [{"path": "/etc/passwd", "is_dir": False, "size": 0, "sha256": empty_sha, "chunk_count": 0}]),
                ("Folder", [{"path": "C:\\evil.txt", "is_dir": False, "size": 0, "sha256": empty_sha, "chunk_count": 0}]),
                ("../keluar", [{"path": "ok.txt", "is_dir": False, "size": 0, "sha256": empty_sha, "chunk_count": 0}]),
            ]

            for idx, (root_name, entries) in enumerate(malicious_cases):
                arc = tmp_dir / f"jahat_{idx}.kres"
                _craft_custom_archive(arc, root_name, entries)
                with self.subTest(case=entries[0]["path"], root=root_name):
                    with self.assertRaises(UnsafePathError):
                        decompress_from_archive(arc, out_dir)
                    self.assertFalse((tmp_dir / "kabur.txt").exists())
                    self.assertFalse((tmp_dir / "keluar").exists())

    def test_destination_exists_requires_confirmation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            src = tmp_dir / "dokumen.txt"
            src.write_bytes(b"Versi terbaru dari arsip.")

            arc = tmp_dir / "dokumen.txt.kres"
            compress_to_archive(src, arc, "LZ77")

            out_dir = tmp_dir / "tujuan"
            out_dir.mkdir()
            existing = out_dir / "dokumen.txt"
            existing.write_bytes(b"Isi lama jangan ditimpa sembarangan!")

            # Tanpa konfirmasi (overwrite=False) harus ditolak dan isi lama utuh
            with self.assertRaises(DestinationExistsError):
                decompress_from_archive(arc, out_dir, overwrite=False)
            self.assertEqual(existing.read_bytes(), b"Isi lama jangan ditimpa sembarangan!")

            # Dengan konfirmasi (overwrite=True) boleh menimpa
            decompress_from_archive(arc, out_dir, overwrite=True)
            self.assertEqual(existing.read_bytes(), b"Versi terbaru dari arsip.")

    def test_inspect_and_compare_algorithms(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            src = tmp_dir / "catatan.txt"
            src.write_text("Algoritma kompresi data lossless di KecilinAja.\n" * 80, encoding="utf-8")

            arc = tmp_dir / "catatan.txt.huff"
            compress_to_archive(src, arc, "HUFFMAN")
            info = inspect_archive(arc)
            self.assertEqual(info["algorithm"], "HUFFMAN")
            self.assertEqual(info["root_name"], "catatan.txt")

            results = compare_algorithms(src)
            self.assertEqual([r.algorithm for r in results], ["RLE", "HUFFMAN", "LZ77"])
            for res in results:
                self.assertEqual(res.original_size, src.stat().st_size)
                self.assertGreater(res.archive_size, 0)
                self.assertGreater(res.elapsed_seconds, 0.0)

    def test_cancel_leaves_no_partial_file(self) -> None:
        import threading

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            src = tmp_dir / "gede.txt"
            src.write_bytes(b"Data panjang untuk uji batal.\n" * 25000)
            arc = tmp_dir / "gede.txt.kres"

            cancel = threading.Event()
            cancel.set()

            with self.assertRaises(ArchiveCancelledError):
                compress_to_archive(src, arc, "LZ77", cancel_event=cancel)

            self.assertFalse(arc.exists())
            leftover_tmp = [p for p in tmp_dir.iterdir() if p.name.startswith(".kres_tmp_")]
            self.assertEqual(leftover_tmp, [])


if __name__ == "__main__":
    unittest.main()
