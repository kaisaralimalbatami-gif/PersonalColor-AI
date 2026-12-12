import os, csv, random, argparse
from pathlib import Path

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import django
django.setup()

from analisis import services


PETA = {"hangat": "warm", "dingin": "cool", "netral": "neutral"}


def jalankan_analisis(data, model=None):
    """Panggil analisis_foto asli di services.py.
    Mengembalikan (label, confidence, wajah_terdeteksi, alasan_gagal, kecerahan)."""
    try:
        hasil = services.analisis_foto(data, path_model=model)
    except services.AnalisisError as e:
        return None, 0.0, False, str(e), ""
    return (PETA[hasil["undertone"]], float(hasil["keyakinan"]), True, "",
            hasil.get("kecerahan", ""))


ap = argparse.ArgumentParser()
ap.add_argument("--labels")
ap.add_argument("--images", default="dataset")
ap.add_argument("--per-group", type=int, default=30)
ap.add_argument("--seed", type=int, default=42)
ap.add_argument("--by", default="auto", choices=["auto", "race", "gender", "kecerahan"],
                help="dasar pengelompokan: race, gender, atau kecerahan (hasil analisis); auto = pilih otomatis")
ap.add_argument("--model", default=None, help="path model MediaPipe (jika dipakai aplikasi)")
a = ap.parse_args()

IMG_ROOT = Path(a.images)


def cari_file_label():
    if a.labels:
        return Path(a.labels)
    for p in sorted(IMG_ROOT.rglob("*.csv")):
        with open(p, newline="", encoding="utf-8") as f:
            head = f.readline().strip().lower().split(",")
        if "file" in head and "race" in head:
            return p
    raise SystemExit("File label FairFace (kolom file dan race) tidak ditemukan. "
                     "Pakai --labels path\\ke\\file.csv")


label_path = cari_file_label()
print("File label :", label_path)

with open(label_path, newline="", encoding="utf-8") as f:
    semua = list(csv.DictReader(f))
kolom = set(semua[0].keys()) if semua else set()
print("Kolom label:", sorted(kolom))

by = a.by
if by == "auto":
    jml_ras = len({r["race"] for r in semua})
    by = "race" if jml_ras > 1 else ("gender" if "gender" in kolom else "kecerahan")
    print(f"Pengelompokan otomatis: {by}" + ("" if jml_ras > 1 else " (dataset hanya punya satu ras)"))
if by in ("race", "gender") and by not in kolom:
    raise SystemExit(f"Kolom '{by}' tidak ada di file label. Pakai --by kecerahan.")

per_grup = {}
if by == "kecerahan":
    per_grup["(semua)"] = [r["file"] for r in semua]
else:
    for r in semua:
        per_grup.setdefault(r[by], []).append(r["file"])
print("Kelompok   :", {k: len(v) for k, v in per_grup.items()})

index = None


def temukan(rel):
    """Cari file foto: coba path langsung, lalu cari berdasarkan nama."""
    global index
    for base in (IMG_ROOT, label_path.parent):
        p = base / rel
        if p.exists():
            return p
    if index is None:
        index = {p.name: p for p in IMG_ROOT.rglob("*")
                 if p.suffix.lower() in {".jpg", ".jpeg", ".png"}}
    return index.get(Path(rel).name)


random.seed(a.seed)
total = 0
gagal = {}
hitung = {}
with open("hasil.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["group", "pred_label", "confidence", "face_detected"])
    for grup, files in per_grup.items():
        n_ambil = a.per_group * (3 if by == "kecerahan" else 1)
        sampel = random.sample(files, min(n_ambil, len(files)))
        for rel in sampel:
            p = temukan(rel)
            if p is None:
                continue
            try:
                data = p.read_bytes()
            except OSError:
                continue
            pred, conf, wajah, alasan, kec = jalankan_analisis(data, a.model)
            if alasan:
                gagal[alasan] = gagal.get(alasan, 0) + 1
            if by == "kecerahan":
                if not wajah:      # kecerahan hanya diketahui bila wajah terdeteksi
                    continue
                g = kec or "tidak_diketahui"
            else:
                g = grup
            w.writerow([g, pred or "", conf if wajah else 0, wajah])
            hitung[g] = hitung.get(g, 0) + 1
            total += 1

for g, n in hitung.items():
    print(f"  {g}: {n} foto dianalisis")
if total == 0:
    raise SystemExit("Tidak ada foto yang terbaca. Cek --images dan isi file label.")
print(f"Selesai. hasil.csv dibuat ({total} foto).")
if gagal:
    print("Alasan analisis gagal:", gagal)
if by == "kecerahan":
    print("Catatan: pada mode kecerahan, foto tanpa wajah terdeteksi tidak ikut (tingkat deteksi tidak bermakna).")