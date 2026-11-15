import csv
import sys
from collections import Counter
from pathlib import Path

import numpy as np

from analisis import services

ROOT = Path(__file__).resolve().parent
DATASET = ROOT / "dataset"
MODEL = ROOT / "analisis" / "model_wajah" / "blaze_face_short_range.tflite"
EKSTENSI = {".jpg", ".jpeg", ".png"}
PEMETAAN_LABEL = {"warm": "hangat", "cool": "dingin", "neutral": "netral",
                  "hangat": "hangat", "dingin": "dingin", "netral": "netral"}


def nama_detektor():
    """Nama detektor wajah yang akan dipakai (urutan sama dengan services.ambil_detektor)."""
    if services._detektor_mediapipe_solutions() is not None:
        return "MediaPipe solutions"
    if services._detektor_mediapipe_tasks(MODEL) is not None:
        return "MediaPipe Tasks"
    if services._detektor_haar() is not None:
        return "Haar cascade OpenCV (cadangan, kurang akurat dari MediaPipe)"
    return "TIDAK ADA detektor yang tersedia (semua foto akan gagal)"


def baca_label(path, kolom_kunci="file"):
    """Baca CSV label menjadi dict {kunci: baris}. Kosong bila file tidak ada."""
    if not path.is_file():
        return {}
    with open(path, newline="", encoding="utf-8") as f:
        return {(b.get(kolom_kunci) or "").strip(): b for b in csv.DictReader(f)}


def daftar_foto(folder):
    if not folder.is_dir():
        return []
    return sorted(p for p in folder.iterdir() if p.suffix.lower() in EKSTENSI)


def proses_folder(folder, sumber, detektor=None, path_model=None):
    """Analisis semua foto di `folder`. Mengembalikan daftar dict hasil."""
    hasil = []
    for p in daftar_foto(folder):
        baris = {"file": p.name, "sumber": sumber, "status": "ok", "kode_error": "",
                 "musim": "", "undertone": "", "kecerahan": "", "kontras": "",
                 "L": "", "a": "", "b": "", "hue": "", "selisih_kontras": ""}
        try:
            r = services.analisis_foto(p.read_bytes(), path_model=path_model, detektor=detektor)
            m = r["metrik"]
            baris.update(musim=r["musim"], undertone=r["undertone"], kecerahan=r["kecerahan"],
                         kontras=r["kontras"], L=m["L"], a=m["a"], b=m["b"], hue=m["hue"],
                         selisih_kontras=m["kontras"])
        except services.AnalisisError as e:
            baris.update(status="gagal", kode_error=e.kode)
        except Exception as e:  # file rusak, dsb.; jangan hentikan seluruh proses
            baris.update(status="gagal", kode_error=f"error:{type(e).__name__}")
        hasil.append(baris)
    return hasil


def tambah_label(hasil, label_fairface, label_lokal):
    """Gabungkan metadata/label ke hasil (usia, gender, tone_label)."""
    for b in hasil:
        if b["sumber"] == "fairface":
            meta = label_fairface.get(b["file"], {})
            b["age"], b["gender"], b["tone_label"] = meta.get("age", ""), meta.get("gender", ""), ""
        else:
            meta = label_lokal.get(Path(b["file"]).stem, {})
            b["age"], b["gender"] = "", ""
            b["tone_label"] = PEMETAAN_LABEL.get((meta.get("tone_label") or "").strip().lower(), "")
    return hasil


def tulis_csv(hasil, path):
    kolom = ["file", "sumber", "status", "kode_error", "musim", "undertone", "kecerahan",
             "kontras", "L", "a", "b", "hue", "selisih_kontras", "age", "gender", "tone_label"]
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=kolom)
        w.writeheader()
        w.writerows(hasil)


def _ringkas(nama, nilai):
    a = np.array(nilai, dtype=float)
    return (f"  {nama:<6} min {a.min():6.1f} | P10 {np.percentile(a, 10):6.1f} | "
            f"median {np.median(a):6.1f} | P90 {np.percentile(a, 90):6.1f} | maks {a.max():6.1f}")


def _distribusi(judul, nilai):
    total = len(nilai)
    print(f"  {judul}:")
    for k, n in Counter(nilai).most_common():
        print(f"    {k:<14} {n:>4}  ({100 * n / total:5.1f}%)")


def cetak_ringkasan(hasil, judul):
    print(f"\n=== {judul} ===")
    if not hasil:
        print("  (tidak ada foto)")
        return
    ok = [b for b in hasil if b["status"] == "ok"]
    print(f"  Total foto           : {len(hasil)}")
    print(f"  Berhasil dianalisis  : {len(ok)} ({100 * len(ok) / len(hasil):.1f}%)")
    gagal = Counter(b["kode_error"] for b in hasil if b["status"] != "ok")
    for kode, n in gagal.most_common():
        print(f"  Gagal ({kode}): {n}")
    if not ok:
        return
    print("  Ringkasan nilai (hanya yang berhasil):")
    for nama in ("L", "a", "b", "hue"):
        print(_ringkas(nama, [b[nama] for b in ok]))
    _distribusi("Undertone", [b["undertone"] for b in ok])
    _distribusi("Musim", [b["musim"] for b in ok])
    _distribusi("Kecerahan", [b["kecerahan"] for b in ok])
    _distribusi("Kontras", [b["kontras"] for b in ok])


def evaluasi_akurasi(hasil):
    """Akurasi undertone vs tone_label (hanya foto lokal yang berlabel dan berhasil)."""
    pasangan = [(b["tone_label"], b["undertone"]) for b in hasil
                if b["status"] == "ok" and b["tone_label"]]
    print("\n=== Akurasi undertone (foto berlabel) ===")
    if not pasangan:
        print("  Belum ada foto berlabel. Isi dataset/lokal_labels.csv dan taruh fotonya di dataset/lokal/.")
        return
    benar = sum(1 for t, p in pasangan if t == p)
    print(f"  Jumlah foto berlabel : {len(pasangan)}")
    print(f"  Akurasi              : {100 * benar / len(pasangan):.1f}% ({benar}/{len(pasangan)})")
    kelas = ["hangat", "netral", "dingin"]
    cm = Counter(pasangan)
    print("\n  Confusion matrix (baris = label sebenarnya, kolom = prediksi sistem)")
    print("  " + " " * 10 + "".join(f"{k:>9}" for k in kelas))
    for t in kelas:
        print("  " + f"{t:<10}" + "".join(f"{cm[(t, p)]:>9}" for p in kelas))


def main():
    print("Detektor wajah yang dipakai:", nama_detektor())
    if not DATASET.is_dir():
        sys.exit("Folder dataset/ tidak ditemukan. Jalankan dari root proyek (sejajar manage.py).")

    label_ff = baca_label(DATASET / "fairface_sea_labels.csv", "file")
    label_lokal = baca_label(DATASET / "lokal_labels.csv", "id")

    ff = proses_folder(DATASET / "fairface_sea", "fairface", path_model=MODEL)
    lokal = proses_folder(DATASET / "lokal", "lokal", path_model=MODEL)
    semua = tambah_label(ff + lokal, label_ff, label_lokal)

    tulis_csv(semua, DATASET / "hasil_ekstraksi.csv")
    cetak_ringkasan(ff, "FairFace (Asia Tenggara)")
    cetak_ringkasan(lokal, "Foto lokal")
    evaluasi_akurasi(semua)
    print(f"\nHasil per foto disimpan di: {DATASET / 'hasil_ekstraksi.csv'}")


if __name__ == "__main__":
    main()