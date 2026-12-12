"""
ethics_audit.py
Audit etika & bias untuk Aplikasi Personal Color Analysis (OpenCV + MediaPipe).

Yang dibuktikan skrip ini:
  1. BIAS     : hasil undertone (warm/cool/neutral) & tingkat kegagalan deteksi
                tidak timpang antar kelompok (rule 4/5 / disparate impact).
  2. AKURASI  : kesesuaian prediksi dengan label manusia tidak timpang antar kelompok.
  3. PRIVASI  : tidak ada foto pengguna yang tersimpan di server (sesuai KNF "foto tidak disimpan").
  4. CONSENT  : permintaan analisis tanpa persetujuan ditolak.
  5. SAFEGUARD: hasil dengan confidence rendah tidak dipaksakan (diarahkan ke ulang foto).

Pakai data nyata  : python ethics_audit.py --csv hasil_dataset.csv --upload-dir media/uploads
Pakai data demo   : python ethics_audit.py
Format CSV        : kolom  group, true_label, pred_label, confidence, face_detected
                    (group = mis. kelompok skin tone Fitzpatrick / etnis FairFace / gender)
"""
import argparse
import os
import sys

import numpy as np
import pandas as pd

LABELS = ["warm", "cool", "neutral"]
MIN_CONFIDENCE = 0.60     # di bawah ini sistem tidak boleh memberi hasil "pasti"
MAX_GAP = 0.10            # selisih antar kelompok maksimal 10 poin persentase
MIN_IMPACT_RATIO = 0.80   # aturan 4/5 (disparate impact)


# ---------------------------------------------------------------- 1. data
def demo_data(n=1200, seed=7, biased=False):
    """Data simulasi. biased=True meniru model yang buruk pada kulit gelap."""
    rng = np.random.default_rng(seed)
    groups = rng.choice(["terang", "sedang", "gelap"], size=n, p=[0.3, 0.45, 0.25])
    true = rng.choice(LABELS, size=n, p=[0.4, 0.3, 0.3])
    acc = {"terang": 0.86, "sedang": 0.85, "gelap": 0.62 if biased else 0.84}
    fail = {"terang": 0.02, "sedang": 0.02, "gelap": 0.14 if biased else 0.03}
    rows = []
    for g, t in zip(groups, true):
        detected = rng.random() > fail[g]
        if not detected:
            rows.append((g, t, None, 0.0, False))
            continue
        ok = rng.random() < acc[g]
        pred = t if ok else rng.choice([l for l in LABELS if l != t])
        conf = float(np.clip(rng.normal(0.82 if ok else 0.55, 0.1), 0.05, 0.99))
        rows.append((g, t, pred, conf, True))
    return pd.DataFrame(rows, columns=["group", "true_label", "pred_label",
                                       "confidence", "face_detected"])


# ---------------------------------------------------------------- 2. bias
def audit_bias(df):
    """Kembalikan (tabel_per_grup, temuan_gagal, peringatan).

    Kolom true_label bersifat OPSIONAL. Tanpa label acuan, akurasi tidak
    diukur; yang dibandingkan antar kelompok adalah tingkat deteksi wajah,
    tingkat keyakinan rendah, dan sebaran hasil warm/cool/neutral.
    """
    findings, warnings = [], []
    df = df.copy()
    df["face_detected"] = df["face_detected"].astype(str).str.lower().isin(["true", "1"])
    df["confidence"] = pd.to_numeric(df["confidence"], errors="coerce").fillna(0.0)
    has_truth = "true_label" in df.columns and df["true_label"].notna().any()

    g = df.groupby("group")
    rep = pd.DataFrame({
        "n": g.size(),
        "face_detect_rate": g["face_detected"].mean(),
    })
    det = df[df["face_detected"]]
    rep["low_conf_rate"] = det.groupby("group").apply(
        lambda x: (x["confidence"] < MIN_CONFIDENCE).mean())
    if has_truth:
        rep["accuracy"] = det.groupby("group").apply(
            lambda x: (x["pred_label"] == x["true_label"]).mean())
    for lab in LABELS:
        rep[f"pred_{lab}"] = det.groupby("group").apply(
            lambda x, l=lab: (x["pred_label"] == l).mean())
    rep = rep.fillna(0.0)

    small = rep.index[rep["n"] < 10].tolist()
    if small:
        warnings.append(f"Kelompok dengan foto < 10 (hasil kurang andal): {small}")

    # (a) metrik "makin tinggi makin baik": gap DAN rasio (aturan 4/5)
    good = ["face_detect_rate"] + (["accuracy"] if has_truth else [])
    for col in good:
        gap = rep[col].max() - rep[col].min()
        ratio = rep[col].min() / rep[col].max() if rep[col].max() else 1.0
        if gap > MAX_GAP or ratio < MIN_IMPACT_RATIO:
            findings.append(
                f"BIAS pada '{col}': gap={gap:.2f}, rasio={ratio:.2f} "
                f"(terburuk: kelompok '{rep[col].idxmin()}')")

    # (b) metrik "makin rendah makin baik": cukup gap
    gap = rep["low_conf_rate"].max() - rep["low_conf_rate"].min()
    if gap > MAX_GAP:
        findings.append(
            f"BIAS pada 'low_conf_rate': gap={gap:.2f} "
            f"(terburuk: kelompok '{rep['low_conf_rate'].idxmax()}')")

    # (c) sebaran hasil: hanya peringatan, karena perbedaan sebaran
    #     belum tentu bias (populasi bisa memang berbeda)
    for lab in LABELS:
        col = f"pred_{lab}"
        gap = rep[col].max() - rep[col].min()
        if gap > 0.25:
            warnings.append(
                f"Sebaran hasil '{lab}' berbeda {gap:.2f} antar kelompok "
                f"(tertinggi '{rep[col].idxmax()}', terendah '{rep[col].idxmin()}'): perlu ditinjau")

    if not has_truth:
        warnings.append("Tanpa label acuan (true_label): akurasi tidak diukur.")
    return rep.round(3), findings, warnings


# ---------------------------------------------------------------- 3. safeguard
def decide(pred_label, confidence, face_detected, consent):
    """Logika keputusan yang dipakai di views/services: aman & transparan."""
    if not consent:
        return {"status": "ditolak", "alasan": "pengguna belum memberi persetujuan"}
    if not face_detected:
        return {"status": "ulang", "alasan": "wajah tidak terdeteksi, coba pencahayaan lebih baik"}
    if confidence < MIN_CONFIDENCE:
        return {"status": "ulang",
                "alasan": f"keyakinan {confidence:.0%} terlalu rendah; hasil tidak ditampilkan sebagai pasti"}
    return {"status": "ok", "hasil": pred_label,
            "catatan": "Ini estimasi, bukan penilaian mutlak. Bukan penilaian nilai diri."}


def audit_safeguards():
    findings = []
    if decide("warm", 0.9, True, consent=False)["status"] != "ditolak":
        findings.append("SAFEGUARD gagal: analisis berjalan tanpa consent")
    if decide("warm", 0.30, True, consent=True)["status"] != "ulang":
        findings.append("SAFEGUARD gagal: confidence rendah tetap dipaksakan jadi hasil")
    if decide(None, 0.0, False, consent=True)["status"] != "ulang":
        findings.append("SAFEGUARD gagal: wajah tak terdeteksi tidak ditangani")
    return findings


# ---------------------------------------------------------------- 4. privasi
def audit_privacy(upload_dir):
    findings = []
    if upload_dir and os.path.isdir(upload_dir):
        imgs = [f for f in os.listdir(upload_dir)
                if f.lower().endswith((".jpg", ".jpeg", ".png", ".webp"))]
        if imgs:
            findings.append(f"PRIVASI: {len(imgs)} foto pengguna masih tersimpan di '{upload_dir}'")
    return findings


# ---------------------------------------------------------------- main
def run(df, upload_dir=None):
    rep, f_bias, warns = audit_bias(df)
    findings = f_bias + audit_safeguards() + audit_privacy(upload_dir)
    print("=== LAPORAN PER KELOMPOK ===")
    print(rep.to_string())
    print("\n=== TEMUAN ===")
    if findings:
        for f in findings:
            print(" [GAGAL]", f)
    else:
        print(" [LULUS] Tidak ada temuan bias, privasi, atau safeguard.")
    for w in warns:
        print(" [CATATAN]", w)
    return not findings


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", help="CSV hasil prediksi pada dataset uji")
    ap.add_argument("--upload-dir", help="folder upload untuk cek foto tersimpan")
    ap.add_argument("--demo-biased", action="store_true", help="demo model yang bias")
    a = ap.parse_args()
    data = pd.read_csv(a.csv) if a.csv else demo_data(biased=a.demo_biased)
    sys.exit(0 if run(data, a.upload_dir) else 1)