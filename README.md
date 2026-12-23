# PersonalColor-AI (AuraVibe)

Aplikasi web Personal Color Analysis berbasis OpenCV dan MediaPipe.

## Menjalankan

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -r requirements.txt
python manage.py migrate        # tabel sesi, statistik, hasil tersimpan, dan referensi warna
python manage.py runserver
```

Buka http://127.0.0.1:8000/

## Halaman pengguna

| Langkah | URL | Template | Keterangan |
|---|---|---|---|
| Halaman Utama | `/` | `beranda.html` | Tombol "Unggah foto" dan "Gunakan kamera" |
| 1 dari 3 | `/kamera/` | `kamera.html` | Pratinjau kamera, panduan wajah, tombol rana, Unggah |
| 2 dari 3 | `/proses/` | `proses.html` | Foto dikirim ke `/api/analisis/`, tahapan analisis ditampilkan |
| 3 dari 3 | `/hasil/` | `hasil.html` | Musim, undertone, palet, fashion, kirim email, unduh PNG/PDF |
| Error | `/error/?kode=...` | `error.html` | `tidak_ada_wajah`, `banyak_wajah`, `format`, `ukuran`, `jaringan`, `server` |

Kode analisis ada di `analisis/services.py` (tanpa Django, mudah diuji). Referensi palet warna dan saran fashion
tersimpan di database dan dapat dikelola admin melalui halaman Referensi Warna. Migrasi awal mengisi data palet
dan rekomendasi bawaan.
Foto hanya diproses di memori dan tidak disimpan. Hasil individual berada di sesi selama proses pengguna.
Jika pengguna mengirim hasil melalui email, nama, email, waktu pengiriman, dan ringkasan hasil (musim, undertone,
kecerahan, kontras) disimpan agar admin dapat mengelola rekamannya; hanya admin yang dapat menghapus rekaman tersebut.
Dashboard menyimpan agregat harian jumlah percobaan pemrosesan, jumlah analisis berhasil, dan hitungan per kategori
musim. Halaman Statistik menampilkan dua rincian dari database: undertone (Warm, Cool, Neutral) dan empat musim
(Warm Spring, Cool Summer, Warm Autumn, Cool Winter), dengan filter 7 hari atau 6 bulan. Rincian undertone hanya
tersedia untuk hasil yang dicatat setelah migrasi statistik; hasil historis sebelumnya tidak dapat dipilah secara
akurat berdasarkan undertone. Permintaan tanpa persetujuan atau tanpa foto tidak dihitung. Tidak ada foto wajah
yang disimpan.

## Detektor wajah

`services.ambil_detektor()` memilih yang pertama tersedia: MediaPipe `solutions` (versi lama),
MediaPipe Tasks (butuh `analisis/model_wajah/blaze_face_short_range.tflite`), lalu Haar cascade OpenCV.

## Pengujian

```bash
python manage.py test analisis
```

## Skrip audit dan dataset (opsional)

Dependensi skrip bantu dipisah dari aplikasi web agar paket analisis FairFace tidak perlu dipasang untuk menjalankan situs.

Audit etika:

```bash
pip install -r requirements-audit.txt
python ethics_audit.py
```

Tanpa argumen, audit memakai data simulasi. Untuk audit data sendiri, gunakan `python ethics_audit.py --csv <file.csv>`.
CSV perlu memiliki kolom `group`, `pred_label`, `confidence`, dan `face_detected`; `true_label` dibutuhkan jika ingin
mengukur akurasi. Hasil simulasi bukan bukti akurasi aplikasi.

Pengunduh sampel FairFace:

```bash
pip install -r requirements-fairface.txt
python unduh_fairface.py
```

Skrip ini memerlukan koneksi internet dan mengunduh foto ke folder `dataset/` yang diabaikan Git. Pastikan penggunaan
dan penyimpanan dataset mengikuti ketentuan lisensi sumbernya.

## Kalibrasi

Ambang undertone, kecerahan, dan kontras ada di bagian atas `analisis/services.py`.
Kalibrasi dengan data uji tim sebelum dipakai untuk validasi akurasi.
