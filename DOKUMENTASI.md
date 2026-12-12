# Dokumentasi Project KecilinAja

Project: KecilinAja, Aplikasi Kompresi Berkas  
Nama: Muhammad Fakhriyansyah  
NIM: 251011402256  
Kelas: 03TPLP028  
Kampus: Universitas Pamulang  
Mata kuliah: Sistem Berkas  
Repository: https://github.com/azuka211404/KecilinAja

## 1. Nama Project

KecilinAja adalah aplikasi desktop untuk mengecilkan ukuran file dan folder. Nama ini dipilih supaya langsung menjelaskan fungsinya dengan bahasa sehari-hari.

## 2. Latar Belakang

### 2.1 Masalah yang Ingin Diselesaikan

File yang besar memakan ruang penyimpanan dan lama dikirim lewat internet. Aplikasi seperti WinRAR atau 7-Zip menyelesaikan masalah ini, tetapi cara kerjanya tertutup bagi pemakai. Mahasiswa sulit melihat bagaimana sebuah algoritma kompresi benar-benar mengubah data.

### 2.2 Solusi yang Ditawarkan

KecilinAja adalah versi mini dari aplikasi kompresi tersebut. Tiga algoritma (RLE, Huffman, dan LZ77) ditulis sendiri dari nol tanpa library kompresi seperti zlib atau zipfile. Pengguna bisa memilih algoritma, melihat perbandingan hasilnya, dan memastikan file kembali 100% utuh.

### 2.3 Target Pengguna

| Pengguna | Kebutuhan |
|---|---|
| Mahasiswa | Memahami cara kerja algoritma kompresi lewat contoh nyata |
| Pengguna umum | Mengecilkan file atau folder dengan tampilan yang sederhana |

## 3. Tujuan Project

1. Mengimplementasikan algoritma RLE, Huffman, dan LZ77 dari nol.
2. Membuat format arsip sendiri (`.rle`, `.huff`, `.kres`) yang bisa dikompres dan dikembalikan 100% utuh.
3. Menampilkan perbandingan ukuran asli, ukuran hasil, rasio penghematan, dan waktu kompresi.
4. Mendukung kompresi folder (banyak file sekaligus).
5. Menyediakan antarmuka grafis (GUI) yang mudah dipakai.

## 4. Ruang Lingkup

Tercakup: kompresi dan dekompresi file serta folder di Windows, pilihan tiga algoritma, perbandingan algoritma, verifikasi SHA-256, GUI, unit test.

Di luar cakupan: enkripsi atau password pada arsip, kompresi lossy (seperti JPG atau MP3), dan penggabungan beberapa arsip menjadi satu.

## 5. Fitur Aplikasi

| Fitur | Penjelasan |
|---|---|
| Kompres 1 file | Hasil disimpan di folder yang sama dengan ekstensi sesuai algoritma (`.rle`, `.huff`, `.kres`) |
| Kompres folder | Seluruh isi folder, termasuk subfolder dan folder kosong, dimasukkan ke satu arsip |
| Dekompres | Mengembalikan file atau folder persis seperti aslinya. Algoritma dibaca otomatis dari header arsip |
| Pilih algoritma | RLE, Huffman, atau LZ77 |
| Adu Algoritma | Menjalankan ketiga algoritma pada file yang sama lalu menampilkan tabel perbandingan |
| Statistik hasil | Ukuran asli, ukuran hasil, persentase penghematan, waktu kompresi, dan bar perbandingan |
| Verifikasi | SHA-256 tiap file dicek saat dekompresi |
| Konfirmasi timpa | Dialog muncul sebelum menimpa file yang sudah ada |
| Pesan jujur | Jika file tidak bisa dikecilkan, aplikasi memberi tahu |
| Progress bar | Kemajuan nyata per potongan data, tanpa membuat jendela macet |

## 6. Teknologi yang Digunakan

| Teknologi | Peran |
|---|---|
| Python | Bahasa pemrograman utama |
| CustomTkinter | Antarmuka grafis desktop |
| Modul bawaan Python (`heapq`, `struct`, `hashlib`, `threading`, `json`, `unittest`) | Pohon Huffman, format biner, SHA-256, proses latar belakang, metadata, pengujian |
| Plus Jakarta Sans | Font tampilan (lisensi SIL OFL) |
| Git dan GitHub | Version control dan distribusi |

## 7. Arsitektur dan Struktur Folder

Kode dibagi tiga lapisan supaya mudah dijelaskan: tampilan (`gui.py`), format arsip (`archive.py`), dan algoritma (`algorithms/`). Tampilan tidak melakukan kompresi sendiri, semua proses dipanggil dari `archive.py`.

```
KecilinAja/
  main.py                    titik masuk aplikasi
  requirements.txt           dependensi
  kecilinaja/
    algorithms/
      __init__.py            daftar algoritma dan ekstensinya
      rle.py                 Run-Length Encoding
      huffman.py             Huffman Coding
      lz77.py                LZ77 (sliding window)
    archive.py               format arsip, kompres, dekompres, perbandingan
    gui.py                   tampilan CustomTkinter
  tests/
    test_algorithms.py       uji tiap algoritma
    test_archive.py          uji format arsip
  assets/fonts/              font dan lisensi OFL
  screenshots/               tangkapan layar aplikasi
```

Setiap algoritma punya antarmuka yang sama: fungsi `compress(bytes)` dan `decompress(bytes)`, sehingga bisa diuji terpisah dari arsip dan tampilan.

## 8. Penjelasan Algoritma

### 8.1 RLE (Run-Length Encoding)

Cara kerja: byte yang sama berurutan diganti dengan satu byte nilai dan jumlah pengulangannya. Byte yang tidak berulang disalin apa adanya dalam satu blok.

Skema yang dipakai memakai byte kontrol. Nilai 0 sampai 127 berarti salin (kontrol + 1) byte literal berikutnya. Nilai 128 sampai 255 berarti ulangi satu byte berikutnya sebanyak (kontrol - 128 + 3) kali. Dengan skema ini, data acak hanya bertambah sekitar 1 byte tiap 128 byte, tidak membengkak dua kali lipat seperti RLE sederhana.

Contoh (hasil nyata dari kode): data `AAAAABCDE` (9 byte) menjadi 7 byte, yaitu `130, 65, 3, 66, 67, 68, 69`. Byte 130 berarti ulangi 'A' sebanyak 5 kali, byte 3 berarti 4 huruf literal `BCDE` mengikuti.

Cocok untuk: data dengan banyak byte kembar berurutan, misalnya gambar polos atau file yang isinya berulang. Kurang cocok untuk teks biasa.

### 8.2 Huffman Coding

Cara kerja: hitung seberapa sering tiap byte (0 sampai 255) muncul, bangun pohon biner dengan `heapq` dengan cara menggabungkan dua simbol paling jarang muncul secara berulang, lalu beri kode bit pendek untuk byte yang sering muncul dan kode bit panjang untuk byte yang jarang muncul. Di awal hasil disimpan panjang data asli dan tabel frekuensi agar pohon yang sama bisa dibangun ulang saat dekompresi.

Ilustrasi: pada `AAAABBC`, huruf A paling sering sehingga kodenya paling pendek (misalnya `0`), sedangkan B dan C mendapat kode lebih panjang (misalnya `10` dan `11`). Kode persisnya bisa berbeda, tetapi prinsipnya sama. Pada data sangat kecil, tabel frekuensi membuat hasil justru lebih besar (contoh 7 byte menjadi 22 byte), jadi Huffman baru terasa untungnya pada data yang lebih besar.

Kasus khusus yang ditangani: file kosong dan file yang hanya berisi satu jenis byte.

Cocok untuk: file teks dan dokumen.

### 8.3 LZ77 (Sliding Window)

Cara kerja: algoritma mencari apakah urutan minimal 3 byte pada posisi sekarang pernah muncul di 4.096 byte sebelumnya. Jika pernah, diganti dengan referensi 2 byte berisi jarak mundur (1 sampai 4096) dan panjang salinan (3 sampai 18). Jika belum, byte ditulis apa adanya. Setiap 8 token diawali satu byte penanda yang menunjukkan mana yang literal dan mana yang referensi. Pencarian dipercepat dengan tabel hash 3 byte supaya tidak memindai jendela satu per satu.

Contoh (hasil nyata dari kode): `abcabcabc` (9 byte) menjadi 6 byte. Tiga huruf pertama ditulis literal, lalu satu referensi berarti "mundur 3 langkah, salin 6 byte".

Cocok untuk: banyak jenis file yang memiliki pola berulang, seperti teks, log, dan kode program.

## 9. Format Arsip

Ketiga ekstensi (`.rle`, `.huff`, `.kres`) memakai format biner yang sama. Yang membedakan hanya algoritma yang tercatat di header.

| Bagian | Ukuran | Isi |
|---|---|---|
| Magic | 4 byte | Teks `KRES` untuk mengenali arsip KecilinAja |
| Versi | 1 byte | Versi format (1) |
| Kode algoritma | 1 byte | 1 = RLE, 2 = Huffman, 3 = LZ77 |
| Tipe sumber | 1 byte | 0 = satu file, 1 = satu folder |
| Ukuran chunk | 4 byte | Ukuran potongan data (bawaan 256 KB) |
| Panjang metadata | 4 byte | Panjang metadata JSON |
| SHA-256 metadata | 32 byte | Untuk mendeteksi metadata rusak |

Header tetap berukuran 47 byte, diikuti metadata JSON (UTF-8) lalu data tiap chunk.

Metadata berisi nama akar (`root_name`), total ukuran asli, dan daftar entri. Tiap file mencatat path relatif, ukuran, jumlah chunk, dan SHA-256. Folder kosong dicatat sebagai entri folder.

Tiap chunk diawali 5 byte: 1 byte penanda (1 = terkompresi, 0 = disimpan apa adanya) dan 4 byte panjang data. Jika hasil kompresi sebuah chunk tidak lebih kecil, chunk itu disimpan apa adanya supaya ukuran tidak membengkak.

Data diproses per chunk 256 KB sehingga file besar tidak memenuhi RAM dan progress bar bisa bergerak sesuai kemajuan nyata.

## 10. Alur Penggunaan dan Demo

1. Jalankan `python main.py`.
2. Klik Pilih File atau Pilih Folder, lalu pilih berkasnya.
3. Pilih algoritma (RLE, Huffman, atau LZ77).
4. Klik Kecilin Sekarang. Progress bar berjalan, lalu hasil tampil.
5. Untuk membandingkan, klik Adu Algoritma.
6. Untuk mengembalikan, pilih file `.rle`, `.huff`, atau `.kres`, lalu klik Balikin Lagi.

Urutan demo yang disarankan: file teks, file acak (untuk menunjukkan pesan jujur), folder bertingkat, Adu Algoritma, arsip rusak, lalu konfirmasi timpa file.

## 11. Cara Menjalankan

Kebutuhan: Windows dan Python 3.10 atau lebih baru.

```
git clone https://github.com/azuka211404/KecilinAja.git
cd KecilinAja
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

Font Plus Jakarta Sans dimuat dari `assets/fonts`. Jika gagal, aplikasi otomatis memakai Segoe UI.

## 12. Pengujian

Pengujian otomatis memakai `unittest`:

```
python -m unittest discover -s tests -v
```

Hasil terakhir: 22 test, semuanya lulus (`OK`).

| File test | Cakupan |
|---|---|
| `test_algorithms.py` | Kompres dan dekompres identik byte per byte, semua nilai byte, data kosong, satu byte, data acak, teks Indonesia, data rusak |
| `test_archive.py` | Ekstensi tiap algoritma, folder bertingkat dan folder kosong, file kosong, file lebih besar dari satu chunk, fallback chunk tanpa kompresi, arsip rusak, path berbahaya, konfirmasi timpa, pembatalan tanpa file setengah jadi |

## 13. Hasil Uji Kompresi

Uji dijalankan dengan fungsi arsip yang sama dengan aplikasi, lalu hasilnya didekompres dan dibandingkan isinya. Seluruh hasil kembali identik 100%. Waktu bergantung pada perangkat, jadi angka waktu di bawah hanya gambaran.

| File uji | Ukuran asli (B) | Algoritma | Ukuran hasil (B) | Hemat | Waktu (detik) |
|---|---:|---|---:|---:|---:|
| Teks Indonesia (teks_indonesia.txt) | 1.000.000 | RLE | 1.000.295 | 0,0% | 0,092 |
| | | Huffman | 494.868 | 50,5% | 0,180 |
| | | LZ77 | 250.252 | 75,0% | 0,121 |
| Log berulang (log_berulang.log) | 836.000 | RLE | 836.289 | 0,0% | 0,074 |
| | | Huffman | 467.384 | 44,1% | 0,155 |
| | | LZ77 | 135.512 | 83,8% | 0,084 |
| Data acak (data_acak.bin) | 1.000.000 | RLE | 1.000.285 | 0,0% | 0,091 |
| | | Huffman | 1.000.285 | 0,0% | 0,168 |
| | | LZ77 | 1.000.285 | 0,0% | 0,251 |
| Satu byte berulang (banyak_nol.bin) | 1.000.000 | RLE | 15.675 | 98,4% | 0,038 |
| | | Huffman | 125.327 | 87,5% | 0,133 |
| | | LZ77 | 118.352 | 88,2% | 0,081 |
| Folder bertingkat (3 berkas teks dan 1 folder kosong) | 350.000 | RLE | 350.468 | -0,1% | 0,033 |
| | | Huffman | 173.739 | 50,4% | 0,066 |
| | | LZ77 | 87.990 | 74,9% | 0,044 |

Catatan hasil:

1. LZ77 paling hemat pada teks, log, dan folder teks.
2. RLE hanya unggul pada data yang berisi byte kembar panjang. Pada teks biasa hasilnya hampir sama dengan aslinya.
3. Data acak tidak bisa dikecilkan oleh algoritma apa pun. Semua chunk disimpan apa adanya, sehingga ukuran bertambah sekitar 285 byte untuk header dan metadata. Aplikasi memberi tahu pengguna tentang hal ini.
4. File yang sudah terkompresi seperti JPG, MP4, dan ZIP berperilaku mirip data acak.

## 14. Tampilan Aplikasi

Seluruh tangkapan layar diambil dari aplikasi yang berjalan.

| Kondisi | Screenshot |
|---|---|
| Tampilan awal | ![Kondisi awal](screenshots/01_kondisi_awal.png) |
| File terpilih | ![File terpilih](screenshots/02_file_terpilih.png) |
| Sedang memproses | ![Sedang memproses](screenshots/03_sedang_memproses.png) |
| Berhasil, file teks | ![Berhasil file teks](screenshots/04_berhasil_file_teks.png) |
| Berhasil, file acak | ![Berhasil file acak](screenshots/05_berhasil_file_acak.png) |
| Tabel Adu Algoritma | ![Tabel adu algoritma](screenshots/06_tabel_adu_algoritma.png) |
| Berhasil, folder bertingkat | ![Folder bertingkat](screenshots/07_berhasil_folder_bertingkat.png) |
| Gagal, arsip rusak | ![Arsip rusak](screenshots/08_gagal_arsip_rusak.png) |
| Dialog konfirmasi timpa | ![Konfirmasi timpa](screenshots/09_dialog_konfirmasi_timpa.png) |
| Berhasil dekompresi | ![Dekompresi](screenshots/10_berhasil_dekompres.png) |

## 15. Keamanan dan Penanganan Error

1. Path berbahaya: saat dekompresi, path yang mengandung `..`, path absolut, drive Windows, backslash, atau karakter null ditolak sebelum menulis ke disk.
2. Verifikasi: metadata dan setiap file dicek dengan SHA-256. Jika tidak cocok, proses dibatalkan.
3. Penulisan aman: hasil ditulis ke lokasi sementara dulu. Jika gagal, file sementara dibuang sehingga tidak ada file rusak yang tertinggal.
4. Konfirmasi timpa: file tujuan yang sudah ada tidak akan ditimpa tanpa persetujuan pengguna.
5. Pembatalan: menutup jendela saat proses berjalan membatalkan proses dengan aman.
6. Pesan error ditampilkan dalam bahasa sehari-hari beserta saran perbaikan, tanpa traceback mentah.

## 16. Batasan dan Pengembangan Lanjutan

Batasan:

1. Algoritma ditulis dengan Python murni sehingga lebih lambat daripada aplikasi komersial berbasis C.
2. Jendela pencarian LZ77 hanya 4.096 byte, sehingga pola yang berjauhan tidak terdeteksi.
3. Arsip tidak dienkripsi dan tidak mendukung password.
4. Satu arsip hanya berisi satu file atau satu folder.
5. Font dimuat khusus untuk Windows.

Pengembangan lanjutan: jendela LZ77 yang lebih besar, kombinasi LZ77 dengan Huffman (seperti Deflate), enkripsi arsip, dan dukungan sistem operasi lain.

## 17. Glosarium

| Istilah | Arti |
|---|---|
| Kompresi | Mengecilkan ukuran data |
| Lossless | Data kembali 100% sama seperti aslinya |
| Rasio penghematan | Persentase ukuran yang berhasil dikurangi |
| Chunk | Potongan data berukuran tetap yang diproses satu per satu |
| Header | Bagian awal arsip berisi informasi tentang arsip |
| Metadata | Informasi tentang file, seperti nama, ukuran, dan SHA-256 |
| SHA-256 | Sidik jari data untuk memastikan isinya tidak berubah |
| Path traversal | Serangan memakai `..` untuk menulis ke luar folder tujuan |
| Thread | Jalur proses terpisah agar tampilan tidak macet |

## 18. Kesimpulan

KecilinAja berhasil mengimplementasikan tiga algoritma kompresi dari nol, format arsip sendiri dengan verifikasi SHA-256, kompresi folder, perbandingan algoritma, dan GUI yang sederhana. Hasil uji menunjukkan LZ77 paling hemat untuk teks dan log, Huffman cocok untuk teks, dan RLE unggul pada data dengan byte kembar panjang. Aplikasi juga jujur ketika sebuah file memang tidak bisa dikecilkan.

## Lisensi

Proyek tugas kuliah untuk pembelajaran. Font Plus Jakarta Sans memakai lisensi SIL Open Font License (`assets/fonts/OFL.txt`).
