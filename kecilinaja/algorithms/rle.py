"""Implementasi algoritma Run-Length Encoding (RLE) dari nol."""

MIN_RUN = 3
MAX_RUN = 130  # 127 + MIN_RUN (disimpan di byte kontrol 128..255)
MAX_LITERAL = 128  # Disimpan di byte kontrol 0..127


def compress(data: bytes) -> bytes:
    """Kompres data biner menggunakan RLE dengan skema control-byte.

    Format tiap blok:
    - Byte kontrol 0..127   : salin (kontrol + 1) byte literal berikutnya.
    - Byte kontrol 128..255 : ulangi 1 byte berikutnya sebanyak (kontrol - 128 + 3) kali.
    """
    if not data:
        return b""

    n = len(data)
    out = bytearray()
    i = 0

    while i < n:
        # Hitung panjang run jika ada minimal MIN_RUN byte identik berturut-turut
        run_len = 1
        current = data[i]
        limit = min(n - i, MAX_RUN)
        while run_len < limit and data[i + run_len] == current:
            run_len += 1

        if run_len >= MIN_RUN:
            out.append(128 + (run_len - MIN_RUN))
            out.append(current)
            i += run_len
            continue

        # Kumpulkan blok literal sampai ketemu run baru atau mencapai MAX_LITERAL
        lit_start = i
        lit_len = 0
        while i < n and lit_len < MAX_LITERAL:
            # Berhenti sebelum memulai run panjang >= MIN_RUN agar bisa dikompresi sebagai run
            if (
                i + 2 < n
                and data[i] == data[i + 1] == data[i + 2]
            ):
                break
            i += 1
            lit_len += 1

        out.append(lit_len - 1)
        out.extend(data[lit_start : lit_start + lit_len])

    return bytes(out)


def decompress(data: bytes) -> bytes:
    """Dekompresi data hasil fungsi compress() RLE menjadi bytes asli."""
    if not data:
        return b""

    n = len(data)
    out = bytearray()
    i = 0

    while i < n:
        control = data[i]
        i += 1

        if control < 128:
            count = control + 1
            if i + count > n:
                raise ValueError("Data RLE rusak atau terpotong pada blok literal.")
            out.extend(data[i : i + count])
            i += count
        else:
            count = (control - 128) + MIN_RUN
            if i >= n:
                raise ValueError("Data RLE rusak atau terpotong pada blok perulangan.")
            out.extend(bytes([data[i]]) * count)
            i += 1

    return bytes(out)
