"""Antarmuka pengguna desktop KecilinAja berbasis CustomTkinter."""

from __future__ import annotations

import ctypes
import os
import queue
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
from pathlib import Path
from tkinter import filedialog
from typing import Dict, List, Optional, Tuple

import customtkinter as ctk

from .algorithms import ALGORITHM_ORDER, ALGORITHMS, get_algorithm
from .archive import (
    SUPPORTED_ARCHIVE_EXTENSIONS,
    ArchiveCancelledError,
    ArchiveCompressResult,
    ArchiveDecompressResult,
    ArchiveError,
    CorruptArchiveError,
    DestinationExistsError,
    UnsafePathError,
    compare_algorithms,
    compress_to_archive,
    default_output_path,
    decompress_from_archive,
    inspect_archive,
)

# Palet warna resmi KecilinAja
COLOR_BG = "#FFF8EE"
COLOR_CARD = "#FFFFFF"
COLOR_INK = "#1F1B2E"
COLOR_MUTED = "#4A4458"
COLOR_ACCENT = "#FFD23F"
COLOR_ACCENT_HOVER = "#F5C422"
COLOR_DANGER = "#D93A28"
COLOR_ERROR_BG = "#FFF0EE"
COLOR_DASH_BG = "#FFFDF9"
COLOR_BTN_HOVER = "#FFF3D6"
COLOR_TRACK = "#FFF3D6"
COLOR_SUCCESS_INK = "#146C43"
COLOR_DISABLED_INK = "#5C5470"

ALGO_PASTEL_COLORS: Dict[str, Tuple[str, str]] = {
    # (warna tidak aktif, warna aktif)
    "RLE": ("#FFF6D6", "#FFE169"),
    "HUFFMAN": ("#E4FAEE", "#A8ECCB"),
    "LZ77": ("#FFE5EC", "#FFB3C6"),
}

FONT_PRIMARY = "Plus Jakarta Sans"
FONT_FALLBACK = "Segoe UI"


def load_bundled_fonts() -> bool:
    """Muat font Plus Jakarta Sans dari assets/fonts di Windows via AddFontResourceExW."""
    if os.name != "nt":
        return False

    fonts_dir = Path(__file__).resolve().parent.parent / "assets" / "fonts"
    if not fonts_dir.is_dir():
        return False

    ttf_files = sorted(fonts_dir.glob("*.ttf"))
    if not ttf_files:
        return False

    loaded_any = False
    try:
        gdi32 = ctypes.windll.gdi32
        fr_private = 0x10
        for ttf in ttf_files:
            res = gdi32.AddFontResourceExW(str(ttf), fr_private, 0)
            if res > 0:
                loaded_any = True
    except Exception:
        return False

    return loaded_any


def format_size(num_bytes: int) -> str:
    """Ubah ukuran byte menjadi format ringkas yang mudah dibaca."""
    if num_bytes < 1024:
        return f"{num_bytes} B"
    value = float(num_bytes)
    for unit in ("KB", "MB", "GB"):
        value /= 1024.0
        if value < 1024.0 or unit == "GB":
            return f"{value:.2f} {unit}".replace(".", ",")
    return f"{num_bytes} B"


def _compute_path_stats(path: Path) -> Tuple[int, int]:
    """Hitung jumlah berkas dan total ukuran byte untuk file atau folder."""
    if path.is_file():
        return 1, path.stat().st_size

    file_count = 0
    total_size = 0
    for root, _dirs, files in os.walk(path, followlinks=False):
        root_path = Path(root)
        for name in files:
            fpath = root_path / name
            if not fpath.is_symlink():
                file_count += 1
                total_size += fpath.stat().st_size
    return file_count, total_size


def _friendly_error_message(exc: Exception) -> Tuple[str, str]:
    """Ubah error teknis menjadi pesan ramah dan langkah perbaikan."""
    if isinstance(exc, UnsafePathError):
        return (
            "Arsip ini mengandung jalur file yang berbahaya dan diblokir demi keamanan.",
            "Jangan ekstrak arsip yang berasal dari sumber tidak tepercaya.",
        )
    if isinstance(exc, CorruptArchiveError):
        return (
            str(exc),
            "Pastikan kamu memilih file .kres, .rle, atau .huff yang utuh dan belum rusak saat disalin.",
        )
    if isinstance(exc, FileNotFoundError):
        return (
            "File atau folder yang dipilih sudah tidak ditemukan di lokasinya.",
            "Klik tombol Ganti lalu pilih ulang file atau folder yang masih ada.",
        )
    if isinstance(exc, PermissionError):
        return (
            "Akses ditolak saat membaca atau menulis file di folder tersebut.",
            "Pastikan file tidak sedang dibuka aplikasi lain, atau coba simpan di folder Documents.",
        )
    if isinstance(exc, ArchiveError):
        return (
            str(exc),
            "Periksa kembali berkas yang dipilih lalu ulangi prosesnya.",
        )
    return (
        "Terjadi kendala tak terduga saat memproses berkas.",
        "Pastikan file masih tersedia dan ruang penyimpanan cukup, lalu coba lagi.",
    )


class OverwriteConfirmDialog(ctk.CTkToplevel):
    """Dialog konfirmasi modal saat file atau folder tujuan sudah ada."""

    def __init__(self, master: ctk.CTk, target_name: str, font_family: str) -> None:
        super().__init__(master, fg_color=COLOR_BG)
        self.confirmed = False

        self.title("Konfirmasi Timpa Berkas")
        self.resizable(False, False)
        self.transient(master)

        width, height = 440, 216
        master.update_idletasks()
        x = master.winfo_rootx() + (master.winfo_width() - width) // 2
        y = master.winfo_rooty() + (master.winfo_height() - height) // 2
        self.geometry(f"{width}x{height}+{max(x, 0)}+{max(y, 0)}")

        card = ctk.CTkFrame(
            self,
            fg_color=COLOR_CARD,
            corner_radius=16,
            border_width=2,
            border_color=COLOR_INK,
        )
        card.pack(fill="both", expand=True, padx=16, pady=16)

        ctk.CTkLabel(
            card,
            text="File tujuan sudah ada",
            font=ctk.CTkFont(family=font_family, size=16, weight="bold"),
            text_color=COLOR_INK,
            anchor="w",
        ).pack(fill="x", padx=16, pady=(16, 8))

        ctk.CTkLabel(
            card,
            text=(
                f'Di folder tujuan sudah ada "{target_name}".\n'
                "Mau ditimpa pakai hasil arsip ini?"
            ),
            font=ctk.CTkFont(family=font_family, size=13),
            text_color=COLOR_MUTED,
            justify="left",
            anchor="w",
            wraplength=372,
        ).pack(fill="x", padx=16, pady=(0, 16))

        btn_row = ctk.CTkFrame(card, fg_color="transparent")
        btn_row.pack(fill="x", padx=16, pady=(0, 16))

        self.btn_cancel = ctk.CTkButton(
            btn_row,
            text="Batal",
            width=112,
            height=36,
            corner_radius=18,
            fg_color=COLOR_CARD,
            hover_color=COLOR_BTN_HOVER,
            border_width=2,
            border_color=COLOR_INK,
            text_color=COLOR_INK,
            font=ctk.CTkFont(family=font_family, size=13, weight="bold"),
            command=self._on_cancel,
        )
        self.btn_cancel.pack(side="right", padx=(8, 0))

        self.btn_confirm = ctk.CTkButton(
            btn_row,
            text="Timpa File",
            width=128,
            height=36,
            corner_radius=18,
            fg_color=COLOR_ACCENT,
            hover_color=COLOR_ACCENT_HOVER,
            border_width=2,
            border_color=COLOR_INK,
            text_color=COLOR_INK,
            font=ctk.CTkFont(family=font_family, size=13, weight="bold"),
            command=self._on_confirm,
        )
        self.btn_confirm.pack(side="right")

        self.protocol("WM_DELETE_WINDOW", self._on_cancel)
        self.grab_set()
        self.focus_set()

    def _on_cancel(self) -> None:
        self.confirmed = False
        self.destroy()

    def _on_confirm(self) -> None:
        self.confirmed = True
        self.destroy()


class KecilinAjaApp(ctk.CTk):
    """Jendela utama aplikasi KecilinAja (900 x 640 tanpa scroll)."""

    def __init__(self) -> None:
        load_bundled_fonts()
        super().__init__(fg_color=COLOR_BG)

        self.font_family = self._resolve_font_family()
        self.title("KecilinAja")
        self.geometry("900x640")
        self.resizable(False, False)

        # State aplikasi
        self.selected_path: Optional[Path] = None
        self.selected_algo = tk.StringVar(value="LZ77")
        self._is_busy = False
        self._closing_after_cancel = False
        self._cancel_event: Optional[threading.Event] = None
        self._worker_thread: Optional[threading.Thread] = None
        self._event_queue: "queue.Queue[tuple]" = queue.Queue()
        self._last_progress_draw = 0.0

        self._algo_cards: Dict[str, ctk.CTkFrame] = {}
        self._algo_dots: Dict[str, tk.Canvas] = {}

        self._build_ui()
        self._refresh_algo_cards()
        self._show_tips_view()
        self.protocol("WM_DELETE_WINDOW", self._on_close_window)

    def _resolve_font_family(self) -> str:
        """Gunakan Plus Jakarta Sans bila tersedia, fallback ke Segoe UI."""
        available = set(tkfont.families())
        if FONT_PRIMARY in available:
            return FONT_PRIMARY
        return FONT_FALLBACK

    def _font(self, size: int, bold: bool = False) -> ctk.CTkFont:
        return ctk.CTkFont(
            family=self.font_family,
            size=size,
            weight="bold" if bold else "normal",
        )

    def _widget_scale(self, widget: tk.Misc) -> float:
        try:
            return float(ctk.ScalingTracker.get_widget_scaling(widget))
        except Exception:
            return 1.0

    # ------------------------------------------------------------------
    # Pembangunan tata letak utama (Header -> Kartu 1 -> Kartu 2 -> Tombol -> Area Bawah)
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        root_frame = ctk.CTkFrame(self, fg_color=COLOR_BG)
        root_frame.pack(fill="both", expand=True, padx=24, pady=16)

        self._build_header(root_frame)
        self._build_file_card(root_frame)
        self._build_algo_card(root_frame)
        self._build_action_row(root_frame)
        self._build_bottom_card(root_frame)

    def _build_header(self, parent: ctk.CTkFrame) -> None:
        header = ctk.CTkFrame(parent, fg_color="transparent", height=56)
        header.pack(fill="x", pady=(0, 8))
        header.pack_propagate(False)

        self.logo_canvas = tk.Canvas(
            header,
            width=44,
            height=44,
            bg=COLOR_BG,
            highlightthickness=0,
        )
        self.logo_canvas.pack(side="left", padx=(0, 16), pady=6)
        self.logo_canvas.bind("<Configure>", self._draw_logo)

        text_box = ctk.CTkFrame(header, fg_color="transparent")
        text_box.pack(side="left", fill="both", expand=True)

        ctk.CTkLabel(
            text_box,
            text="KecilinAja",
            font=self._font(22, bold=True),
            text_color=COLOR_INK,
            anchor="w",
        ).pack(anchor="w", pady=(0, 2))

        ctk.CTkLabel(
            text_box,
            text="Perkecil file tanpa ngerusak isinya.",
            font=self._font(12),
            text_color=COLOR_MUTED,
            anchor="w",
        ).pack(anchor="w")

    def _draw_logo(self, event: tk.Event) -> None:
        """Gambar logo kotak gelap minimalis dengan panah kompresi kuning."""
        c = self.logo_canvas
        c.delete("all")
        w, h = max(event.width, 10), max(event.height, 10)
        pad = 2
        r = max(6, round(w * 0.22))

        # Kotak gelap membulat
        self._draw_rounded_rect(c, pad, pad, w - pad, h - pad, r, fill=COLOR_INK, outline=COLOR_INK, width=1)

        # Dua panah saling mendekat di dalam kotak (melambangkan kompresi)
        lw = max(2, round(w * 0.08))
        mid_y = h / 2
        c.create_line(w * 0.22, mid_y, w * 0.44, mid_y, fill=COLOR_ACCENT, width=lw, capstyle="round")
        c.create_line(w * 0.36, mid_y - h * 0.14, w * 0.45, mid_y, w * 0.36, mid_y + h * 0.14,
                      fill=COLOR_ACCENT, width=lw, capstyle="round", joinstyle="round")

        c.create_line(w * 0.78, mid_y, w * 0.56, mid_y, fill=COLOR_ACCENT, width=lw, capstyle="round")
        c.create_line(w * 0.64, mid_y - h * 0.14, w * 0.55, mid_y, w * 0.64, mid_y + h * 0.14,
                      fill=COLOR_ACCENT, width=lw, capstyle="round", joinstyle="round")

    def _build_file_card(self, parent: ctk.CTkFrame) -> None:
        card = ctk.CTkFrame(
            parent,
            fg_color=COLOR_CARD,
            corner_radius=16,
            border_width=2,
            border_color=COLOR_INK,
            height=104,
        )
        card.pack(fill="x", pady=(0, 8))
        card.pack_propagate(False)

        ctk.CTkLabel(
            card,
            text="Pilih berkasnya",
            font=self._font(14, bold=True),
            text_color=COLOR_INK,
            anchor="w",
        ).pack(fill="x", padx=16, pady=(6, 2))

        # Area kotak garis putus-putus
        dash_wrap = ctk.CTkFrame(card, fg_color=COLOR_CARD, height=62)
        dash_wrap.pack(fill="x", padx=16, pady=(0, 8))
        dash_wrap.pack_propagate(False)

        self.dash_canvas = tk.Canvas(
            dash_wrap,
            bg=COLOR_CARD,
            highlightthickness=0,
        )
        self.dash_canvas.pack(fill="both", expand=True)
        self.dash_canvas.bind("<Configure>", self._draw_dashed_box)

        self.dash_inner = ctk.CTkFrame(dash_wrap, fg_color=COLOR_DASH_BG)
        self.dash_inner.place(relx=0.5, rely=0.5, anchor="center", relwidth=0.97, relheight=0.84)

        # Sub-tampilan 1: belum memilih file/folder
        self.pick_prompt_frame = ctk.CTkFrame(self.dash_inner, fg_color=COLOR_DASH_BG)
        self.pick_prompt_label = ctk.CTkLabel(
            self.pick_prompt_frame,
            text="Pilih satu file atau folder buat dikecilin atau dibalikin lagi",
            font=self._font(13),
            text_color=COLOR_MUTED,
            anchor="w",
        )
        self.pick_prompt_label.pack(side="left", padx=(12, 8), fill="x", expand=True)

        self.btn_pick_folder = ctk.CTkButton(
            self.pick_prompt_frame,
            text="Pilih Folder",
            width=120,
            height=34,
            corner_radius=17,
            fg_color=COLOR_CARD,
            hover_color=COLOR_BTN_HOVER,
            border_width=2,
            border_color=COLOR_INK,
            text_color=COLOR_INK,
            text_color_disabled=COLOR_DISABLED_INK,
            font=self._font(13, bold=True),
            command=self._choose_folder,
        )
        self.btn_pick_folder.pack(side="right", padx=(8, 12))

        self.btn_pick_file = ctk.CTkButton(
            self.pick_prompt_frame,
            text="Pilih File",
            width=112,
            height=34,
            corner_radius=17,
            fg_color=COLOR_CARD,
            hover_color=COLOR_BTN_HOVER,
            border_width=2,
            border_color=COLOR_INK,
            text_color=COLOR_INK,
            text_color_disabled=COLOR_DISABLED_INK,
            font=self._font(13, bold=True),
            command=self._choose_file,
        )
        self.btn_pick_file.pack(side="right")

        # Sub-tampilan 2: file/folder sudah dipilih
        self.selected_info_frame = ctk.CTkFrame(self.dash_inner, fg_color=COLOR_DASH_BG)
        info_text_col = ctk.CTkFrame(self.selected_info_frame, fg_color=COLOR_DASH_BG)
        info_text_col.pack(side="left", fill="both", expand=True, padx=(12, 8))

        self.lbl_selected_name = ctk.CTkLabel(
            info_text_col,
            text="",
            font=self._font(14, bold=True),
            text_color=COLOR_INK,
            anchor="w",
        )
        self.lbl_selected_name.pack(fill="x", pady=(2, 0))

        self.lbl_selected_meta = ctk.CTkLabel(
            info_text_col,
            text="",
            font=self._font(12),
            text_color=COLOR_MUTED,
            anchor="w",
        )
        self.lbl_selected_meta.pack(fill="x")

        self.btn_change = ctk.CTkButton(
            self.selected_info_frame,
            text="Ganti",
            width=96,
            height=34,
            corner_radius=17,
            fg_color=COLOR_CARD,
            hover_color=COLOR_BTN_HOVER,
            border_width=2,
            border_color=COLOR_INK,
            text_color=COLOR_INK,
            text_color_disabled=COLOR_DISABLED_INK,
            font=self._font(13, bold=True),
            command=self._reset_selection,
        )
        self.btn_change.pack(side="right", padx=12)

        self.pick_prompt_frame.pack(fill="both", expand=True)

    def _draw_dashed_box(self, event: tk.Event) -> None:
        """Gambar bingkai garis putus-putus yang tajam pada berbagai skala DPI."""
        c = self.dash_canvas
        c.delete("all")
        scale = self._widget_scale(c)
        w = max(event.width, 10)
        h = max(event.height, 10)
        stroke = max(2, round(2 * scale))
        inset = stroke
        dash_len = max(6, round(7 * scale))
        gap_len = max(4, round(5 * scale))

        c.create_rectangle(
            inset,
            inset,
            w - inset,
            h - inset,
            fill=COLOR_DASH_BG,
            outline=COLOR_INK,
            width=stroke,
            dash=(dash_len, gap_len),
        )

    def _build_algo_card(self, parent: ctk.CTkFrame) -> None:
        card = ctk.CTkFrame(
            parent,
            fg_color=COLOR_CARD,
            corner_radius=16,
            border_width=2,
            border_color=COLOR_INK,
            height=144,
        )
        card.pack(fill="x", pady=(0, 8))
        card.pack_propagate(False)

        ctk.CTkLabel(
            card,
            text="Pilih jurusnya",
            font=self._font(14, bold=True),
            text_color=COLOR_INK,
            anchor="w",
        ).pack(fill="x", padx=16, pady=(8, 4))

        grid_frame = ctk.CTkFrame(card, fg_color="transparent")
        grid_frame.pack(fill="both", expand=True, padx=16, pady=(0, 10))
        for col in range(3):
            grid_frame.grid_columnconfigure(col, weight=1, uniform="algo")
        grid_frame.grid_rowconfigure(0, weight=1)

        for idx, algo_id in enumerate(ALGORITHM_ORDER):
            spec = get_algorithm(algo_id)
            bg_idle, _bg_active = ALGO_PASTEL_COLORS[algo_id]

            radio_card = ctk.CTkFrame(
                grid_frame,
                fg_color=bg_idle,
                corner_radius=12,
                border_width=2,
                border_color=COLOR_INK,
            )
            padx_tuple = (0, 8) if idx == 0 else ((8, 0) if idx == 2 else (8, 8))
            radio_card.grid(row=0, column=idx, sticky="nsew", padx=padx_tuple)

            top_row = ctk.CTkFrame(radio_card, fg_color="transparent")
            top_row.pack(fill="x", padx=12, pady=(10, 4))

            dot = tk.Canvas(
                top_row,
                width=18,
                height=18,
                bg=bg_idle,
                highlightthickness=0,
            )
            dot.pack(side="left", padx=(0, 8))
            dot.bind("<Configure>", lambda _e, aid=algo_id: self._draw_single_radio_dot(aid))

            lbl_name = ctk.CTkLabel(
                top_row,
                text=spec.name,
                font=self._font(14, bold=True),
                text_color=COLOR_INK,
            )
            lbl_name.pack(side="left")

            lbl_ext = ctk.CTkLabel(
                top_row,
                text=spec.extension,
                font=self._font(11, bold=True),
                text_color=COLOR_INK,
                fg_color=COLOR_CARD,
                corner_radius=8,
                padx=8,
                pady=1,
            )
            lbl_ext.pack(side="right")

            lbl_desc = ctk.CTkLabel(
                radio_card,
                text=spec.description,
                font=self._font(11),
                text_color=COLOR_INK,
                justify="left",
                anchor="nw",
                wraplength=230,
            )
            lbl_desc.pack(fill="both", expand=True, padx=12, pady=(0, 10))

            self._algo_cards[algo_id] = radio_card
            self._algo_dots[algo_id] = dot

            for widget in (radio_card, top_row, dot, lbl_name, lbl_ext, lbl_desc):
                widget.bind("<Button-1>", lambda _e, aid=algo_id: self._select_algorithm(aid))
                widget.configure(cursor="hand2")

    def _refresh_algo_cards(self) -> None:
        current = self.selected_algo.get()
        for algo_id, card in self._algo_cards.items():
            bg_idle, bg_active = ALGO_PASTEL_COLORS[algo_id]
            is_selected = algo_id == current
            fill_color = bg_active if is_selected else bg_idle
            card.configure(fg_color=fill_color, border_width=3 if is_selected else 2)
            self._draw_single_radio_dot(algo_id)

    def _draw_single_radio_dot(self, algo_id: str) -> None:
        bg_idle, bg_active = ALGO_PASTEL_COLORS[algo_id]
        is_selected = algo_id == self.selected_algo.get()
        fill_color = bg_active if is_selected else bg_idle
        dot = self._algo_dots[algo_id]
        dot.configure(bg=fill_color)
        dot.delete("all")
        scale = self._widget_scale(dot)
        w = max(dot.winfo_width(), round(18 * scale))
        h = max(dot.winfo_height(), round(18 * scale))
        pad = max(2, round(2 * scale))
        stroke = max(2, round(2 * scale))
        dot.create_oval(
            pad,
            pad,
            w - pad,
            h - pad,
            outline=COLOR_INK,
            width=stroke,
            fill=COLOR_CARD,
        )
        if is_selected:
            inner_pad = max(5, round(5 * scale))
            dot.create_oval(
                inner_pad,
                inner_pad,
                w - inner_pad,
                h - inner_pad,
                outline=COLOR_INK,
                fill=COLOR_INK,
            )

    def _build_action_row(self, parent: ctk.CTkFrame) -> None:
        row = ctk.CTkFrame(parent, fg_color="transparent", height=44)
        row.pack(fill="x", pady=(0, 8))
        row.pack_propagate(False)

        self.btn_compress = ctk.CTkButton(
            row,
            text="Kecilin Sekarang",
            width=220,
            height=44,
            corner_radius=22,
            fg_color=COLOR_ACCENT,
            hover_color=COLOR_ACCENT_HOVER,
            border_width=2,
            border_color=COLOR_INK,
            text_color=COLOR_INK,
            text_color_disabled=COLOR_DISABLED_INK,
            font=self._font(14, bold=True),
            command=self._start_compress,
        )
        self.btn_compress.pack(side="left", padx=(0, 16))

        self.btn_decompress = ctk.CTkButton(
            row,
            text="Balikin Lagi",
            width=168,
            height=44,
            corner_radius=22,
            fg_color=COLOR_CARD,
            hover_color=COLOR_BTN_HOVER,
            border_width=2,
            border_color=COLOR_INK,
            text_color=COLOR_INK,
            text_color_disabled=COLOR_DISABLED_INK,
            font=self._font(14, bold=True),
            command=self._start_decompress,
        )
        self.btn_decompress.pack(side="left", padx=(0, 16))

        self.btn_compare = ctk.CTkButton(
            row,
            text="Adu Algoritma",
            width=176,
            height=44,
            corner_radius=22,
            fg_color=COLOR_CARD,
            hover_color=COLOR_BTN_HOVER,
            border_width=2,
            border_color=COLOR_INK,
            text_color=COLOR_INK,
            text_color_disabled=COLOR_DISABLED_INK,
            font=self._font(14, bold=True),
            command=self._start_compare,
        )
        self.btn_compare.pack(side="left")

    def _build_bottom_card(self, parent: ctk.CTkFrame) -> None:
        self.bottom_card = ctk.CTkFrame(
            parent,
            fg_color=COLOR_CARD,
            corner_radius=16,
            border_width=2,
            border_color=COLOR_INK,
        )
        self.bottom_card.pack(fill="both", expand=True)

    def _clear_bottom_card(self, bg_color: str = COLOR_CARD) -> None:
        self.bottom_card.configure(fg_color=bg_color)
        for child in self.bottom_card.winfo_children():
            child.destroy()

    # ------------------------------------------------------------------
    # Tampilan area bawah untuk berbagai kondisi
    # ------------------------------------------------------------------
    def _show_tips_view(self) -> None:
        self._clear_bottom_card(COLOR_CARD)
        wrap = ctk.CTkFrame(self.bottom_card, fg_color="transparent")
        wrap.pack(fill="both", expand=True, padx=16, pady=16)

        ctk.CTkLabel(
            wrap,
            text="Tips Singkat",
            font=self._font(14, bold=True),
            text_color=COLOR_INK,
            anchor="w",
        ).pack(fill="x", pady=(0, 8))

        tips = [
            "1. Pilih satu file atau satu folder di kotak atas, lalu pilih jurus kompresi (RLE, Huffman, atau LZ77).",
            "2. Klik Kecilin Sekarang untuk membuat arsip (.rle / .huff / .kres), atau Adu Algoritma untuk melihat mana yang paling hemat.",
            "3. Punya arsip buatan KecilinAja? Pilih file arsipnya lalu klik Balikin Lagi. Algoritmanya otomatis dibaca dari header dan dicek pakai SHA-256.",
        ]
        for line in tips:
            ctk.CTkLabel(
                wrap,
                text=line,
                font=self._font(12),
                text_color=COLOR_MUTED,
                anchor="w",
                justify="left",
                wraplength=800,
            ).pack(fill="x", pady=(0, 6))

    def _show_progress_view(self, title_text: str) -> None:
        self._clear_bottom_card(COLOR_CARD)
        wrap = ctk.CTkFrame(self.bottom_card, fg_color="transparent")
        wrap.pack(fill="both", expand=True, padx=16, pady=16)

        ctk.CTkLabel(
            wrap,
            text=title_text,
            font=self._font(15, bold=True),
            text_color=COLOR_INK,
            anchor="w",
        ).pack(fill="x", pady=(8, 12))

        bar_row = ctk.CTkFrame(wrap, fg_color="transparent")
        bar_row.pack(fill="x", pady=(0, 12))

        self.progress_bar = ctk.CTkProgressBar(
            bar_row,
            height=20,
            corner_radius=10,
            border_width=2,
            border_color=COLOR_INK,
            fg_color=COLOR_TRACK,
            progress_color=COLOR_ACCENT,
        )
        self.progress_bar.pack(side="left", fill="x", expand=True, padx=(0, 16))
        self.progress_bar.set(0)

        self.lbl_progress_pct = ctk.CTkLabel(
            bar_row,
            text="0%",
            width=56,
            font=self._font(15, bold=True),
            text_color=COLOR_INK,
            anchor="e",
        )
        self.lbl_progress_pct.pack(side="right")

        self.lbl_progress_status = ctk.CTkLabel(
            wrap,
            text="Menyiapkan proses...",
            font=self._font(12),
            text_color=COLOR_MUTED,
            anchor="w",
        )
        self.lbl_progress_status.pack(fill="x")
        self.update_idletasks()

    def _show_compress_result(self, res: ArchiveCompressResult) -> None:
        self._clear_bottom_card(COLOR_CARD)
        wrap = ctk.CTkFrame(self.bottom_card, fg_color="transparent")
        wrap.pack(fill="both", expand=True, padx=16, pady=16)

        header_text = (
            f"Selesai! Arsip {ALGORITHMS[res.algorithm].name} tersimpan"
            if res.is_smaller
            else f"Selesai! Arsip {ALGORITHMS[res.algorithm].name} dibuat"
        )
        ctk.CTkLabel(
            wrap,
            text=header_text,
            font=self._font(14, bold=True),
            text_color=COLOR_INK,
            anchor="w",
        ).pack(fill="x", pady=(0, 8))

        body = ctk.CTkFrame(wrap, fg_color="transparent")
        body.pack(fill="both", expand=True)

        # Kolom kiri: angka persentase penghematan paling menonjol
        left = ctk.CTkFrame(
            body,
            fg_color=COLOR_BG,
            corner_radius=12,
            border_width=2,
            border_color=COLOR_INK,
            width=216,
        )
        left.pack(side="left", fill="y", padx=(0, 16))
        left.pack_propagate(False)

        if res.original_size == 0:
            big_pct = "0,0%"
            pct_sub = "Berkas kosong (0 B)"
        elif res.savings_percent >= 0:
            big_pct = f"{res.savings_percent:.1f}%".replace(".", ",")
            pct_sub = "Lebih Hemat"
        else:
            big_pct = f"+{abs(res.savings_percent):.1f}%".replace(".", ",")
            pct_sub = "Lebih Besar"

        ctk.CTkLabel(
            left,
            text=big_pct,
            font=self._font(36, bold=True),
            text_color=COLOR_DANGER,
        ).pack(pady=(16, 2))

        ctk.CTkLabel(
            left,
            text=pct_sub,
            font=self._font(13, bold=True),
            text_color=COLOR_INK,
        ).pack()

        # Kolom kanan: rincian ukuran, waktu, lokasi, dan bar perbandingan
        right = ctk.CTkFrame(body, fg_color="transparent")
        right.pack(side="left", fill="both", expand=True)

        metrics_row = ctk.CTkFrame(right, fg_color="transparent")
        metrics_row.pack(fill="x", pady=(0, 8))

        ctk.CTkLabel(
            metrics_row,
            text=(
                f"Ukuran Asli: {format_size(res.original_size)}   |   "
                f"Ukuran Hasil: {format_size(res.archive_size)}   |   "
                f"Waktu: {res.elapsed_seconds:.3f} detik"
            ),
            font=self._font(12, bold=True),
            text_color=COLOR_INK,
            anchor="w",
        ).pack(fill="x")

        ctk.CTkLabel(
            right,
            text=f"Output: {res.output_path.name}  (disimpan di folder sumber)",
            font=self._font(12),
            text_color=COLOR_MUTED,
            anchor="w",
        ).pack(fill="x", pady=(0, 8))

        # Bar perbandingan ukuran visual
        bar_canvas = tk.Canvas(right, height=34, bg=COLOR_CARD, highlightthickness=0)
        bar_canvas.pack(fill="x", pady=(0, 6))
        bar_canvas.bind(
            "<Configure>",
            lambda e, orig=res.original_size, arc=res.archive_size: self._draw_size_bars(
                bar_canvas, e, orig, arc
            ),
        )

        if res.notice:
            ctk.CTkLabel(
                right,
                text=res.notice,
                font=self._font(11),
                text_color=COLOR_DANGER if not res.is_smaller else COLOR_MUTED,
                anchor="w",
                justify="left",
                wraplength=580,
            ).pack(fill="x")

    def _draw_size_bars(
        self, canvas: tk.Canvas, event: tk.Event, original_size: int, archive_size: int
    ) -> None:
        """Gambar bar perbandingan ukuran asli vs ukuran hasil."""
        canvas.delete("all")
        scale = self._widget_scale(canvas)
        w = max(event.width, 60)
        bar_x = round(56 * scale)
        max_bar_w = max(w - bar_x - round(16 * scale), 40)
        bar_h = round(10 * scale)
        stroke = max(1, round(1.5 * scale))

        ref = max(original_size, archive_size, 1)
        orig_w = max(round((original_size / ref) * max_bar_w), 4 if original_size > 0 else 2)
        arc_w = max(round((archive_size / ref) * max_bar_w), 4 if archive_size > 0 else 2)

        fnt = (self.font_family, 9, "bold")
        y1 = round(2 * scale)
        y2 = y1 + bar_h + round(6 * scale)

        canvas.create_text(0, y1 + bar_h // 2, text="Asli", anchor="w", fill=COLOR_INK, font=fnt)
        canvas.create_rectangle(
            bar_x, y1, bar_x + orig_w, y1 + bar_h, fill=COLOR_INK, outline=COLOR_INK, width=stroke
        )

        result_fill = COLOR_DANGER if archive_size >= original_size and original_size > 0 else COLOR_ACCENT
        canvas.create_text(0, y2 + bar_h // 2, text="Hasil", anchor="w", fill=COLOR_INK, font=fnt)
        canvas.create_rectangle(
            bar_x, y2, bar_x + arc_w, y2 + bar_h, fill=result_fill, outline=COLOR_INK, width=stroke
        )

    def _show_decompress_result(self, res: ArchiveDecompressResult) -> None:
        self._clear_bottom_card(COLOR_CARD)
        wrap = ctk.CTkFrame(self.bottom_card, fg_color="transparent")
        wrap.pack(fill="both", expand=True, padx=16, pady=16)

        ctk.CTkLabel(
            wrap,
            text="Berhasil dibalikin lagi dan lolos verifikasi SHA-256",
            font=self._font(14, bold=True),
            text_color=COLOR_INK,
            anchor="w",
        ).pack(fill="x", pady=(0, 8))

        body = ctk.CTkFrame(wrap, fg_color="transparent")
        body.pack(fill="both", expand=True)

        left = ctk.CTkFrame(
            body,
            fg_color="#E4FAEE",
            corner_radius=12,
            border_width=2,
            border_color=COLOR_INK,
            width=216,
        )
        left.pack(side="left", fill="y", padx=(0, 16))
        left.pack_propagate(False)

        ctk.CTkLabel(
            left,
            text="100%",
            font=self._font(36, bold=True),
            text_color=COLOR_SUCCESS_INK,
        ).pack(pady=(16, 2))

        ctk.CTkLabel(
            left,
            text="Utuh & Identik",
            font=self._font(13, bold=True),
            text_color=COLOR_INK,
        ).pack()

        right = ctk.CTkFrame(body, fg_color="transparent")
        right.pack(side="left", fill="both", expand=True)

        kind_text = (
            f"Folder ({res.file_count} berkas, {res.dir_count} subfolder)"
            if res.is_folder
            else "File tunggal"
        )
        lines = [
            f"Jurus asal    : {ALGORITHMS[res.algorithm].name}  |  Jenis: {kind_text}",
            f"Ukuran Arsip  : {format_size(res.archive_size)}  ->  Ukuran Pulih: {format_size(res.restored_size)}",
            f"Waktu Proses  : {res.elapsed_seconds:.3f} detik",
            f"Hasil disimpan: {res.output_path}",
        ]
        for line in lines:
            ctk.CTkLabel(
                right,
                text=line,
                font=self._font(12),
                text_color=COLOR_INK,
                anchor="w",
                wraplength=580,
            ).pack(fill="x", pady=(0, 6))

    def _show_error_view(self, title: str, message: str, suggestion: str) -> None:
        self._clear_bottom_card(COLOR_ERROR_BG)
        wrap = ctk.CTkFrame(self.bottom_card, fg_color="transparent")
        wrap.pack(fill="both", expand=True, padx=16, pady=16)

        ctk.CTkLabel(
            wrap,
            text=title,
            font=self._font(15, bold=True),
            text_color=COLOR_DANGER,
            anchor="w",
        ).pack(fill="x", pady=(4, 8))

        ctk.CTkLabel(
            wrap,
            text=message,
            font=self._font(13, bold=True),
            text_color=COLOR_INK,
            anchor="w",
            justify="left",
            wraplength=800,
        ).pack(fill="x", pady=(0, 8))

        ctk.CTkLabel(
            wrap,
            text=f"Cara ngatasin: {suggestion}",
            font=self._font(12),
            text_color=COLOR_MUTED,
            anchor="w",
            justify="left",
            wraplength=800,
        ).pack(fill="x")

    def _show_compare_view(self, results: List[ArchiveCompressResult]) -> None:
        self._clear_bottom_card(COLOR_CARD)
        wrap = ctk.CTkFrame(self.bottom_card, fg_color="transparent")
        wrap.pack(fill="both", expand=True, padx=16, pady=12)

        src_name = results[0].input_path.name if results else ""
        ctk.CTkLabel(
            wrap,
            text=f"Hasil Adu Algoritma — {src_name}",
            font=self._font(14, bold=True),
            text_color=COLOR_INK,
            anchor="w",
        ).pack(fill="x", pady=(0, 8))

        table = ctk.CTkFrame(
            wrap,
            fg_color=COLOR_BG,
            corner_radius=12,
            border_width=2,
            border_color=COLOR_INK,
        )
        table.pack(fill="both", expand=True)

        col_weights = [1, 2, 2, 2, 2, 2]
        for col_idx, w in enumerate(col_weights):
            table.grid_columnconfigure(col_idx, weight=w)

        headers = ["Jurus", "Ukuran Asli", "Ukuran Hasil", "Hemat (%)", "Waktu", "Catatan"]
        for col_idx, htext in enumerate(headers):
            ctk.CTkLabel(
                table,
                text=htext,
                font=self._font(12, bold=True),
                text_color=COLOR_INK,
                anchor="w",
            ).grid(row=0, column=col_idx, sticky="ew", padx=10, pady=(8, 4))

        best_algo = None
        smaller_list = [r for r in results if r.is_smaller]
        if smaller_list:
            best_algo = min(smaller_list, key=lambda r: r.archive_size).algorithm

        for row_idx, res in enumerate(results, start=1):
            is_best = res.algorithm == best_algo
            if res.original_size == 0:
                pct_str = "0,0%"
                note_str = "Berkas 0 byte"
            elif res.savings_percent >= 0:
                pct_str = f"{res.savings_percent:.1f}%".replace(".", ",")
                note_str = "Paling hemat" if is_best else ("Lebih kecil" if res.is_smaller else "Tidak mengecil")
            else:
                pct_str = f"+{abs(res.savings_percent):.1f}%".replace(".", ",")
                note_str = "Tidak mengecil"

            row_vals = [
                ALGORITHMS[res.algorithm].name,
                format_size(res.original_size),
                format_size(res.archive_size),
                pct_str,
                f"{res.elapsed_seconds:.3f} dtk",
                note_str,
            ]
            for col_idx, val in enumerate(row_vals):
                color = COLOR_DANGER if (col_idx == 3 and is_best) else COLOR_INK
                ctk.CTkLabel(
                    table,
                    text=val,
                    font=self._font(12, bold=(col_idx == 0 or is_best)),
                    text_color=color,
                    anchor="w",
                ).grid(row=row_idx, column=col_idx, sticky="ew", padx=10, pady=4)

    # ------------------------------------------------------------------
    # Interaksi pemilihan file/folder & kontrol state tombol
    # ------------------------------------------------------------------
    def _set_busy(self, busy: bool) -> None:
        self._is_busy = busy
        state = "disabled" if busy else "normal"
        for btn in (
            self.btn_pick_file,
            self.btn_pick_folder,
            self.btn_change,
            self.btn_compress,
            self.btn_decompress,
            self.btn_compare,
        ):
            btn.configure(state=state)

        cursor = "arrow" if busy else "hand2"
        for card in self._algo_cards.values():
            card.configure(cursor=cursor)
            for child in card.winfo_children():
                child.configure(cursor=cursor)

    def _select_algorithm(self, algo_id: str) -> None:
        if self._is_busy:
            return
        self.selected_algo.set(algo_id)
        self._refresh_algo_cards()

    def _choose_file(self) -> None:
        if self._is_busy:
            return
        chosen = filedialog.askopenfilename(title="Pilih file untuk KecilinAja")
        if chosen:
            self.set_selected_path(Path(chosen))

    def _choose_folder(self) -> None:
        if self._is_busy:
            return
        chosen = filedialog.askdirectory(title="Pilih folder untuk KecilinAja")
        if chosen:
            self.set_selected_path(Path(chosen))

    def set_selected_path(self, path: Path) -> None:
        """Perbarui tampilan dengan file atau folder yang dipilih pengguna."""
        self.selected_path = path
        self.pick_prompt_frame.pack_forget()
        self.selected_info_frame.pack(fill="both", expand=True)

        display_name = path.name if len(path.name) <= 52 else f"{path.name[:49]}..."
        self.lbl_selected_name.configure(text=display_name)

        if path.is_file() and path.suffix.lower() in SUPPORTED_ARCHIVE_EXTENSIONS:
            size_str = format_size(path.stat().st_size)
            try:
                info = inspect_archive(path)
                algo_id = info["algorithm"]
                self.selected_algo.set(algo_id)
                self._refresh_algo_cards()
                kind = "Folder arsip" if info["is_folder"] else "File arsip"
                self.lbl_selected_meta.configure(
                    text=(
                        f"{kind} ({ALGORITHMS[algo_id].name})  |  "
                        f"Ukuran arsip: {size_str}  |  Siap dibalikin lagi"
                    )
                )
            except ArchiveError:
                self.lbl_selected_meta.configure(
                    text=f"File arsip ({path.suffix})  |  Ukuran: {size_str}  |  Header perlu diperiksa saat dibuka"
                )
        elif path.is_dir():
            file_count, total_size = _compute_path_stats(path)
            self.lbl_selected_meta.configure(
                text=f"Folder ({file_count} berkas)  |  Total ukuran: {format_size(total_size)}"
            )
        elif path.is_file():
            self.lbl_selected_meta.configure(
                text=f"File tunggal  |  Ukuran: {format_size(path.stat().st_size)}"
            )
        else:
            self.lbl_selected_meta.configure(text="Berkas tidak ditemukan")

        self._show_tips_view()

    def _reset_selection(self) -> None:
        if self._is_busy:
            return
        self.selected_path = None
        self.selected_info_frame.pack_forget()
        self.pick_prompt_frame.pack(fill="both", expand=True)
        self._show_tips_view()

    # ------------------------------------------------------------------
    # Pekerjaan latar belakang (Thread terpisah + update via after)
    # ------------------------------------------------------------------
    def _ensure_path_selected(self) -> Optional[Path]:
        if self.selected_path is None:
            self._show_error_view(
                "Belum ada file atau folder yang dipilih",
                "Kamu belum memilih berkas untuk diproses.",
                "Klik tombol Pilih File atau Pilih Folder di kotak atas terlebih dahulu.",
            )
            return None
        if not self.selected_path.exists():
            self._show_error_view(
                "Berkas tidak ditemukan",
                f'"{self.selected_path.name}" sudah tidak ada di lokasi asalnya.',
                "Klik tombol Ganti lalu pilih ulang file atau folder yang masih ada.",
            )
            return None
        return self.selected_path

    def _start_worker(self, title_text: str, target_fn) -> None:
        if self._is_busy:
            return
        self._set_busy(True)
        self._cancel_event = threading.Event()
        while not self._event_queue.empty():
            self._event_queue.get_nowait()

        self._show_progress_view(title_text)
        self._last_progress_draw = 0.0
        cancel_ev = self._cancel_event

        def _runner() -> None:
            def _progress_cb(done: int, total: int, msg: str) -> None:
                self._event_queue.put(("progress", done, total, msg))

            try:
                result = target_fn(_progress_cb, cancel_ev)
                self._event_queue.put(("done", result))
            except Exception as exc:
                self._event_queue.put(("error", exc))

        self._worker_thread = threading.Thread(target=_runner, daemon=True)
        self._worker_thread.start()
        self.after(40, self._poll_worker)

    def _poll_worker(self) -> None:
        finished = False
        latest_progress: Optional[tuple] = None
        terminal_event: Optional[tuple] = None

        while True:
            try:
                item = self._event_queue.get_nowait()
            except queue.Empty:
                break

            if item[0] == "progress":
                latest_progress = item
            elif item[0] in ("done", "error"):
                terminal_event = item

        if latest_progress is not None and terminal_event is None:
            now = time.monotonic()
            if now - self._last_progress_draw >= 0.05:
                _, done, total, msg = latest_progress
                ratio = max(0.0, min(1.0, done / total)) if total > 0 else 1.0
                if hasattr(self, "progress_bar") and self.progress_bar.winfo_exists():
                    self.progress_bar.set(ratio)
                    self.lbl_progress_pct.configure(text=f"{int(ratio * 100)}%")
                    self.lbl_progress_status.configure(text=msg)
                self._last_progress_draw = now

        if terminal_event is not None:
            finished = True
            self._set_busy(False)
            if terminal_event[0] == "done":
                self._handle_worker_success(terminal_event[1])
            else:
                self._handle_worker_error(terminal_event[1])

        if self._closing_after_cancel and finished:
            self.destroy()
            return

        if not finished:
            self.after(30, self._poll_worker)

    def _start_compress(self) -> None:
        src = self._ensure_path_selected()
        if src is None:
            return
        algo_id = self.selected_algo.get()
        dst = default_output_path(src, algo_id)
        spec = get_algorithm(algo_id)

        self._start_worker(
            f"Lagi ngecilin pakai {spec.name}...",
            lambda cb, cancel: (
                "compress",
                compress_to_archive(src, dst, algo_id, progress_callback=cb, cancel_event=cancel),
            ),
        )

    def _start_decompress(self, overwrite: bool = False) -> None:
        src = self._ensure_path_selected()
        if src is None:
            return
        if src.is_dir():
            self._show_error_view(
                "Yang dipilih bukan file arsip",
                "Balikin Lagi hanya bisa membuka file arsip (.kres, .rle, atau .huff), bukan folder.",
                "Klik tombol Ganti lalu pilih satu file arsip yang ingin dikembalikan.",
            )
            return

        out_dir = src.parent
        self._start_worker(
            "Lagi balikin file dari arsip...",
            lambda cb, cancel: (
                "decompress",
                decompress_from_archive(
                    src,
                    out_dir,
                    overwrite=overwrite,
                    progress_callback=cb,
                    cancel_event=cancel,
                ),
            ),
        )

    def _start_compare(self) -> None:
        src = self._ensure_path_selected()
        if src is None:
            return
        self._start_worker(
            "Lagi Adu Algoritma (RLE vs Huffman vs LZ77)...",
            lambda cb, cancel: (
                "compare",
                compare_algorithms(src, progress_callback=cb, cancel_event=cancel),
            ),
        )

    def _handle_worker_success(self, payload: tuple) -> None:
        mode, data = payload
        if mode == "compress":
            self._show_compress_result(data)
        elif mode == "decompress":
            self._show_decompress_result(data)
        elif mode == "compare":
            self._show_compare_view(data)

    def _handle_worker_error(self, exc: Exception) -> None:
        if isinstance(exc, ArchiveCancelledError):
            self._show_tips_view()
            return

        if isinstance(exc, DestinationExistsError):
            target_name = self.selected_path.name if self.selected_path else "berkas tujuan"
            try:
                if self.selected_path and self.selected_path.is_file():
                    target_name = inspect_archive(self.selected_path)["root_name"]
            except Exception:
                pass
            dialog = OverwriteConfirmDialog(self, target_name, self.font_family)
            self.wait_window(dialog)
            if dialog.confirmed:
                self._start_decompress(overwrite=True)
            else:
                self._show_error_view(
                    "Dekompresi dibatalkan",
                    f'File atau folder "{target_name}" sudah ada dan tidak ditimpa.',
                    "Klik Balikin Lagi lalu pilih Timpa File jika ingin menimpanya, atau pindahkan arsip ke folder kosong.",
                )
            return

        msg, fix = _friendly_error_message(exc)
        self._show_error_view("Waduh, prosesnya gagal", msg, fix)

    def _on_close_window(self) -> None:
        if self._is_busy and self._cancel_event is not None:
            self._closing_after_cancel = True
            self._cancel_event.set()
            if hasattr(self, "lbl_progress_status") and self.lbl_progress_status.winfo_exists():
                self.lbl_progress_status.configure(text="Membatalkan proses dengan aman...")
            return
        self.destroy()

    @staticmethod
    def _draw_rounded_rect(
        canvas: tk.Canvas,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
        r: float,
        **kwargs,
    ) -> int:
        points = [
            x1 + r, y1,
            x2 - r, y1,
            x2, y1,
            x2, y1 + r,
            x2, y2 - r,
            x2, y2,
            x2 - r, y2,
            x1 + r, y2,
            x1, y2,
            x1, y2 - r,
            x1, y1 + r,
            x1, y1,
        ]
        return canvas.create_polygon(points, smooth=True, **kwargs)


def run_app() -> None:
    """Jalankan aplikasi GUI KecilinAja."""
    ctk.set_appearance_mode("light")
    app = KecilinAjaApp()
    app.mainloop()
