from datasets import load_dataset
import os, csv

OUT = os.path.join("dataset", "fairface_sea")
os.makedirs(OUT, exist_ok=True)

# padding 0.25 = wajah lebih memenuhi gambar
ds = load_dataset("HuggingFaceM4/FairFace", "0.25", split="train")

sea_id = ds.features["race"].str2int("Southeast Asian")
age_names = ds.features["age"].names
gender_names = ds.features["gender"].names

# saring tanpa memuat gambar dulu, lalu ambil 300 acak
sea = ds.filter(lambda r: r == sea_id, input_columns="race")
sea = sea.shuffle(seed=42).select(range(min(300, len(sea))))

with open(os.path.join("dataset", "fairface_sea_labels.csv"), "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["file", "age", "gender", "race"])
    for i, row in enumerate(sea):
        name = f"ff_{i+1:04d}.jpg"
        row["image"].convert("RGB").save(os.path.join(OUT, name))
        w.writerow([name, age_names[row["age"]], gender_names[row["gender"]], "Southeast Asian"])

print("Selesai:", len(sea), "foto")