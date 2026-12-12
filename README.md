# KecilinAja

Aplikasi desktop untuk mengecilkan ukuran file dan folder tanpa mengubah isinya. Tiga algoritma kompresi (RLE, Huffman, dan LZ77) ditulis dari nol di Python, tanpa library kompresi bawaan.

![Tampilan awal KecilinAja](screenshots/01_kondisi_awal.png)

## Fitur

- Kompres satu file atau satu folder (banyak file sekaligus) menjadi satu arsip.
- Pilih algoritma: RLE (`.rle`), Huffman (`.huff`), atau LZ77 (`.kres`).
- Dekompres arsip dan kembalikan file persis seperti aslinya, dicek dengan SHA-256.
- Tampilkan ukuran asli, ukuran hasil, persentase penghematan, dan waktu kompresi.
- Tombol Adu Algoritma untuk membandingkan ketiga algoritma pada file yang sama.
- Pesan jujur jika sebuah file memang tidak bisa dikecilkan (misalnya JPG, MP4, atau data acak).
- Proses berjalan di thread terpisah dengan progress bar, jadi jendela tidak macet.
- Perlindungan path berbahaya, konfirmasi sebelum menimpa file, dan penolakan arsip yang rusak.

## Cara Menjalankan

Kebutuhan: Windows, Python 3.10 atau lebih baru.

```
git clone https://github.com/azuka211404/KecilinAja.git
cd KecilinAja
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

## Menjalankan Pengujian

```
python -m unittest discover -s tests -v
```

## Struktur Folder

```
KecilinAja/
  main.py                    titik masuk aplikasi
  requirements.txt           dependensi (customtkinter)
  kecilinaja/
    algorithms/              rle.py, huffman.py, lz77.py
    archive.py               format arsip dan proses kompres/dekompres
    gui.py                   tampilan CustomTkinter
  tests/                     unit test algoritma dan arsip
  assets/fonts/              font Plus Jakarta Sans dan lisensi OFL
  screenshots/               tangkapan layar tiap kondisi aplikasi
  DOKUMENTASI.md             dokumentasi lengkap
```

## Dokumentasi Lengkap

Penjelasan tiap algoritma, format arsip, hasil uji, dan screenshot lengkap ada di [DOKUMENTASI.md](DOKUMENTASI.md).

## Pembuat

Muhammad Fakhriyansyah, NIM 251011402256, kelas 03TPLP028, Universitas Pamulang.

## Lisensi

Proyek tugas kuliah untuk pembelajaran. Font Plus Jakarta Sans memakai lisensi SIL Open Font License (lihat `assets/fonts/OFL.txt`).
