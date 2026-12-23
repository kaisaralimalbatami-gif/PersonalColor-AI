"""
terapkan_etika.py
Menerapkan fitur etika AI ke aplikasi Personal Color (AuraVibe):
  1. Persetujuan pengguna (kotak centang di beranda + pengecekan di server)
  2. Skor keyakinan, alasan singkat, dan panel literasi di halaman Hasil
  3. Hasil berkeyakinan rendah tidak ditampilkan (diarahkan ke halaman Error)
  4. Tes Django untuk ketiganya (ditambahkan ke analisis/tests.py)

Jalankan dari folder project (yang berisi manage.py):
    python terapkan_etika.py

Skrip memeriksa SEMUA bagian kode dulu. Jika satu saja tidak cocok, tidak ada
file yang diubah. File asli disalin ke *.bak_etika sebelum diubah.
"""
import sys
from pathlib import Path

APP = Path("analisis")
TPL = APP / "templates" / "analisis"

SERVICES = APP / "services.py"
DATA = APP / "data.py"
VIEWS = APP / "views.py"
URLS = APP / "urls.py"
BERANDA = TPL / "beranda.html"
HASIL = TPL / "hasil.html"
TESTS = APP / "tests.py"

# ---------------------------------------------------------------- services.py
E_SERVICES = [(
    "def hitung_keyakinan(hue):",
    "MIN_KEYAKINAN = 0.60   # di bawah ini hasil tidak ditampilkan (sama dengan batas di ethics_audit.py)\n"
    "\n\n"
    "def hitung_keyakinan(hue):",
)]

# ---------------------------------------------------------------- data.py
E_DATA = [(
    '        ["Coba lagi beberapa saat lagi."],\n    ),\n',
    '        ["Coba lagi beberapa saat lagi."],\n    ),\n'
    '    "persetujuan": (\n'
    '        "Persetujuan diperlukan",\n'
    '        "Foto hanya dapat dianalisis setelah Anda menyetujui penggunaannya.",\n'
    '        ["Kembali ke halaman utama dan centang kotak persetujuan.",\n'
    '         "Foto Anda tidak disimpan dan dihapus setelah analisis selesai."],\n'
    '    ),\n'
    '    "keyakinan_rendah": (\n'
    '        "Hasil belum cukup meyakinkan",\n'
    '        "Kami tidak menampilkan hasil karena tingkat keyakinan analisis terlalu rendah.",\n'
    '        ["Gunakan cahaya alami yang merata di wajah.",\n'
    '         "Hindari filter, makeup tebal, dan bayangan di wajah.",\n'
    '         "Hadapkan wajah lurus ke kamera, lalu coba lagi."],\n'
    '    ),\n',
)]

# ---------------------------------------------------------------- urls.py
E_URLS = [(
    '    path("", views.beranda, name="beranda"),\n',
    '    path("", views.beranda, name="beranda"),\n'
    '    path("setuju/", views.setuju, name="setuju"),\n',
)]

# ---------------------------------------------------------------- views.py
E_VIEWS = [
    # konstanta sesi
    (
        'SESSION_KEY = "hasil_analisis"\n',
        'SESSION_KEY = "hasil_analisis"\n'
        'SESSION_PERSETUJUAN = "persetujuan_foto"\n',
    ),
    # beranda: minta persetujuan ulang tiap analisis + view setuju
    (
        'def beranda(request):\n'
        '    """Halaman utama: tombol "Unggah foto" dan "Gunakan kamera"."""\n'
        '    return render(request, "analisis/beranda.html")\n',
        '@ensure_csrf_cookie\n'
        'def beranda(request):\n'
        '    """Halaman utama: tombol "Unggah foto" dan "Gunakan kamera"."""\n'
        '    request.session.pop(SESSION_PERSETUJUAN, None)   # persetujuan diminta ulang tiap analisis\n'
        '    return render(request, "analisis/beranda.html")\n'
        '\n\n'
        '@require_POST\n'
        'def setuju(request):\n'
        '    """Catat persetujuan pengguna di sesi (bukan di basis data)."""\n'
        '    if request.POST.get("setuju") == "1":\n'
        '        request.session[SESSION_PERSETUJUAN] = True\n'
        '    else:\n'
        '        request.session.pop(SESSION_PERSETUJUAN, None)\n'
        '    return JsonResponse({"ok": True})\n',
    ),
    # api_analisis: tolak tanpa persetujuan
    (
        '    foto = request.FILES.get("foto")\n',
        '    if not request.session.get(SESSION_PERSETUJUAN):\n'
        '        return JsonResponse({"ok": False, "kode": "persetujuan"}, status=403)\n'
        '    foto = request.FILES.get("foto")\n',
    ),
    # api_analisis: keyakinan rendah -> tidak ada hasil
    (
        '    request.session[SESSION_KEY] = hasil\n'
        '    return JsonResponse({"ok": True})\n',
        '    if hasil["keyakinan"] < services.MIN_KEYAKINAN:\n'
        '        request.session.pop(SESSION_KEY, None)   # hasil tidak dipaksakan\n'
        '        return JsonResponse({"ok": False, "kode": "keyakinan_rendah"}, status=422)\n'
        '    request.session[SESSION_KEY] = hasil\n'
        '    return JsonResponse({"ok": True})\n',
    ),
    # hasil: fungsi alasan
    (
        '@ensure_csrf_cookie\ndef hasil(request):',
        'def _alasan(ringkas):\n'
        '    """Satu kalimat dasar penentuan undertone (transparansi)."""\n'
        '    hue = (ringkas.get("metrik") or {}).get("hue")\n'
        '    if hue is None:\n'
        '        return ""\n'
        '    dingin, hangat = services.HUE_DINGIN_MAKS, services.HUE_HANGAT_MIN\n'
        '    if ringkas["undertone"] == "hangat":\n'
        '        return f"Undertone terbaca hangat karena nilai hue kulit ({hue:.0f}) berada di atas batas hangat ({hangat:.0f})."\n'
        '    if ringkas["undertone"] == "dingin":\n'
        '        return f"Undertone terbaca dingin karena nilai hue kulit ({hue:.0f}) berada di bawah batas dingin ({dingin:.0f})."\n'
        '    return (f"Undertone terbaca netral karena nilai hue kulit ({hue:.0f}) berada di antara "\n'
        '            f"batas dingin ({dingin:.0f}) dan batas hangat ({hangat:.0f}).")\n'
        '\n\n'
        '@ensure_csrf_cookie\ndef hasil(request):',
    ),
    # hasil: konteks template
    (
        '        "kontras": ringkas["kontras"],\n'
        '        "form": KirimHasilForm(),\n',
        '        "kontras": ringkas["kontras"],\n'
        '        "keyakinan": round(ringkas.get("keyakinan", 0) * 100),\n'
        '        "batas_keyakinan": round(services.MIN_KEYAKINAN * 100),\n'
        '        "alasan": _alasan(ringkas),\n'
        '        "form": KirimHasilForm(),\n',
    ),
    # analisis_baru: hapus persetujuan juga
    (
        '    request.session.pop(SESSION_KEY, None)\n'
        '    return redirect("analisis:beranda")\n',
        '    request.session.pop(SESSION_KEY, None)\n'
        '    request.session.pop(SESSION_PERSETUJUAN, None)\n'
        '    return redirect("analisis:beranda")\n',
    ),
]

# ---------------------------------------------------------------- beranda.html
CSS_CONSENT = """{% block head %}<link rel="stylesheet" href="{% static 'analisis/css/beranda.css' %}">
<style>
.consent{border:1px solid rgba(0,0,0,.12);border-radius:12px;padding:14px 16px;margin:0 0 16px;background:rgba(255,255,255,.6);max-width:520px}
.consent__title{font-weight:600;margin:0 0 6px}
.consent__list{margin:0 0 10px;padding-left:18px;font-size:.9rem;line-height:1.5}
.consent__check{display:flex;gap:8px;align-items:flex-start;cursor:pointer;font-size:.92rem}
.consent__check input{margin-top:3px}
.consent__error{color:#a32d2d;margin:8px 0 0;font-size:.88rem}
</style>{% endblock %}"""

KOTAK_SETUJU = """<div class="consent" id="consent-box">
            <p class="consent__title">Sebelum mulai, mohon baca ini</p>
            <ul class="consent__list">
              <li>Foto wajah hanya dipakai untuk menganalisis undertone kulit.</li>
              <li>Foto tidak disimpan dan tidak dibagikan, serta dihapus setelah analisis selesai.</li>
              <li>Hasil adalah estimasi dan dipengaruhi pencahayaan, kamera, dan makeup. Ini bukan penilaian tentang diri Anda.</li>
            </ul>
            <label class="consent__check">
              <input type="checkbox" id="consent-check">
              <span>Saya mengerti dan setuju foto saya dianalisis untuk tujuan di atas.</span>
            </label>
            <p class="consent__error" id="consent-error" role="alert" hidden>Centang persetujuan dulu untuk melanjutkan.</p>
          </div>
          <div class="hero__actions">"""

SKRIP_SETUJU = """<script src="{% static 'analisis/js/beranda.js' %}"></script>
  <script>
  (function () {
    var cek = document.getElementById("consent-check");
    var err = document.getElementById("consent-error");
    var KAMERA = "{% url 'analisis:kamera' %}";
    function cookie(n) {
      var m = document.cookie.match("(^|;)\\\\s*" + n + "=([^;]*)");
      return m ? decodeURIComponent(m[2]) : "";
    }
    function kirim(nilai) {
      var f = new FormData();
      f.append("setuju", nilai ? "1" : "0");
      return fetch("{% url 'analisis:setuju' %}", {
        method: "POST", body: f, credentials: "same-origin", keepalive: true,
        headers: { "X-CSRFToken": cookie("csrftoken") }
      });
    }
    cek.addEventListener("change", function () {
      err.hidden = cek.checked;
      kirim(cek.checked);
    });
    document.addEventListener("click", function (e) {
      var t = e.target.closest('label[for="photo-input"], #photo-input, a[href="' + KAMERA + '"]');
      if (t && !cek.checked) {
        e.preventDefault();
        e.stopImmediatePropagation();
        err.hidden = false;
        cek.focus();
      }
    }, true);
  })();
  </script>"""

E_BERANDA = [
    ("""{% block head %}<link rel="stylesheet" href="{% static 'analisis/css/beranda.css' %}">{% endblock %}""",
     CSS_CONSENT),
    ('<div class="hero__actions">', KOTAK_SETUJU),
    ("""<script src="{% static 'analisis/js/beranda.js' %}"></script>""", SKRIP_SETUJU),
]

# ---------------------------------------------------------------- hasil.html
PANEL_LITERASI = """<section class="card" aria-labelledby="h-literasi">
    <h2 id="h-literasi">Bagaimana AI ini bekerja dan batasannya</h2>
    {% if alasan %}<p class="card__sub">{{ alasan }}</p>{% endif %}
    <p>Tingkat keyakinan analisis ini {{ keyakinan }}% (batas minimal untuk menampilkan hasil: {{ batas_keyakinan }}%).
       Aplikasi membaca warna kulit dari foto Anda dengan OpenCV dan MediaPipe. Hasilnya adalah estimasi, bukan diagnosis,
       dan dapat dipengaruhi pencahayaan, kamera, serta makeup. Foto Anda tidak disimpan.</p>
  </section>

  <section class="card card--form no-print" aria-labelledby="h-form">"""

E_HASIL = [
    ("<div><dt>Kontras</dt><dd>{{ kontras }}</dd></div>",
     "<div><dt>Kontras</dt><dd>{{ kontras }}</dd></div>\n"
     "        <div><dt>Keyakinan</dt><dd>{{ keyakinan }}%</dd></div>"),
    ('<section class="card card--form no-print" aria-labelledby="h-form">', PANEL_LITERASI),
]

# ---------------------------------------------------------------- tests.py
TES_BARU = '''

# --- Tes etika AI: persetujuan, keyakinan rendah, foto tidak disimpan --------------
import os
import tempfile
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse


class EtikaAITests(TestCase):
    def _foto(self):
        return SimpleUploadedFile("foto.jpg", b"bukan-foto-asli", content_type="image/jpeg")

    def _setuju(self):
        self.client.post(reverse("analisis:setuju"), {"setuju": "1"})

    def _hasil(self, keyakinan):
        return {"musim": "warm-autumn", "undertone": "hangat", "kecerahan": "Sedang",
                "kontras": "Rendah", "keyakinan": keyakinan, "metrik": {"hue": 62.0}}

    def test_tanpa_persetujuan_ditolak(self):
        r = self.client.post(reverse("analisis:api_analisis"), {"foto": self._foto()})
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()["kode"], "persetujuan")
        self.assertNotIn("hasil_analisis", self.client.session)

    def test_keyakinan_rendah_tidak_menampilkan_hasil(self):
        self._setuju()
        with mock.patch("analisis.services.analisis_foto", return_value=self._hasil(0.45)):
            r = self.client.post(reverse("analisis:api_analisis"), {"foto": self._foto()})
        self.assertEqual(r.status_code, 422)
        self.assertEqual(r.json()["kode"], "keyakinan_rendah")
        self.assertNotIn("hasil_analisis", self.client.session)

    def test_keyakinan_cukup_menampilkan_hasil_dan_panel_literasi(self):
        self._setuju()
        with mock.patch("analisis.services.analisis_foto", return_value=self._hasil(0.9)):
            r = self.client.post(reverse("analisis:api_analisis"), {"foto": self._foto()})
        self.assertEqual(r.status_code, 200)
        self.assertIn("hasil_analisis", self.client.session)
        halaman = self.client.get(reverse("analisis:hasil"))
        self.assertContains(halaman, "Bagaimana AI ini bekerja dan batasannya")
        self.assertContains(halaman, "90%")

    def test_halaman_error_baru_tersedia(self):
        for kode, judul in (("persetujuan", "Persetujuan diperlukan"),
                            ("keyakinan_rendah", "Hasil belum cukup meyakinkan")):
            r = self.client.get(reverse("analisis:error"), {"kode": kode})
            self.assertContains(r, judul)

    def test_foto_tidak_disimpan_di_media(self):
        with tempfile.TemporaryDirectory() as tmp, override_settings(MEDIA_ROOT=tmp):
            self._setuju()
            with mock.patch("analisis.services.analisis_foto", return_value=self._hasil(0.9)):
                self.client.post(reverse("analisis:api_analisis"), {"foto": self._foto()})
            self.assertEqual(os.listdir(tmp), [])
'''

# ---------------------------------------------------------------- mesin penerap
EDITS = [(SERVICES, E_SERVICES), (DATA, E_DATA), (URLS, E_URLS),
         (VIEWS, E_VIEWS), (BERANDA, E_BERANDA), (HASIL, E_HASIL)]


def baca(p):
    mentah = p.read_bytes().decode("utf-8")
    return mentah.replace("\r\n", "\n"), "\r\n" in mentah


def tulis(p, teks, crlf):
    if crlf:
        teks = teks.replace("\n", "\r\n")
    p.write_bytes(teks.encode("utf-8"))


def gagal(pesan):
    print("\n[BERHENTI]", pesan)
    print("Tidak ada file yang diubah.")
    sys.exit(1)


def main():
    if not APP.is_dir():
        gagal("Folder 'analisis' tidak ditemukan. Jalankan dari folder yang berisi manage.py.")

    hasil_rencana = []
    for path, edits in EDITS:
        if not path.exists():
            gagal(f"{path} tidak ditemukan.")
        asli, crlf = baca(path)
        if path == VIEWS and "SESSION_PERSETUJUAN" in asli:
            print("Sudah pernah diterapkan (views.py sudah berisi SESSION_PERSETUJUAN). Tidak ada yang diubah.")
            return
        if path == SERVICES and "def hitung_keyakinan" not in asli:
            gagal("services.py belum punya fungsi hitung_keyakinan. Tambahkan dulu (lihat pesan sebelumnya).")
        baru = asli
        for old, new in edits:
            n = asli.count(old)
            if n != 1:
                gagal(f"{path}: bagian kode yang dicari ditemukan {n} kali (harus tepat 1):\n---\n{old[:200]}\n---")
        for old, new in edits:
            baru = baru.replace(old, new, 1)
        hasil_rencana.append((path, asli, baru, crlf))

    tes_ada = TESTS.exists()
    tes_teks, tes_crlf = baca(TESTS) if tes_ada else ("", False)
    tambah_tes = "class EtikaAITests" not in tes_teks

    for path, asli, baru, crlf in hasil_rencana:
        path.with_name(path.name + ".bak_etika").write_bytes(
            (asli.replace("\n", "\r\n") if crlf else asli).encode("utf-8"))
        tulis(path, baru, crlf)
        print(f"[OK] {path} diubah (cadangan: {path.name}.bak_etika)")

    if tambah_tes:
        if tes_ada:
            TESTS.with_name(TESTS.name + ".bak_etika").write_bytes(
                (tes_teks.replace("\n", "\r\n") if tes_crlf else tes_teks).encode("utf-8"))
        tulis(TESTS, tes_teks.rstrip("\n") + "\n" + TES_BARU, tes_crlf)
        print(f"[OK] {TESTS} ditambah class EtikaAITests")
    else:
        print(f"[LEWAT] {TESTS} sudah berisi EtikaAITests")

    print("\nSelesai. Langkah berikutnya:")
    print("  python manage.py test analisis.tests.EtikaAITests")
    print("  python manage.py runserver   (lalu buka http://127.0.0.1:8000)")


if __name__ == "__main__":
    main()