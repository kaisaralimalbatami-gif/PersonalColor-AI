from django.conf import settings
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm
from django.core.exceptions import PermissionDenied
from django.core.mail import send_mail
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from . import data, services
from .forms import KirimHasilForm

SESSION_KEY = "hasil_analisis"
SESSION_PERSETUJUAN = "persetujuan_foto"


@ensure_csrf_cookie
def beranda(request):
    """Halaman utama: tombol "Unggah foto" dan "Gunakan kamera"."""
    request.session.pop(SESSION_PERSETUJUAN, None)   # persetujuan diminta ulang tiap analisis
    return render(request, "analisis/beranda.html")


@require_POST
def setuju(request):
    """Catat persetujuan pengguna di sesi (bukan di basis data)."""
    if request.POST.get("setuju") == "1":
        request.session[SESSION_PERSETUJUAN] = True
    else:
        request.session.pop(SESSION_PERSETUJUAN, None)
    return JsonResponse({"ok": True})


@require_http_methods(["GET", "POST"])
def admin_login(request):
    """Masuk ke dashboard menggunakan akun staff Django."""
    if request.user.is_authenticated and request.user.is_staff:
        return redirect("analisis:dashboard")

    form = AuthenticationForm(request, data=request.POST or None)
    form.fields["username"].widget.attrs.pop("autofocus", None)
    form.fields["username"].widget.attrs.update({
        "placeholder": "Masukkan username",
        "autocomplete": "username",
    })
    form.fields["password"].widget.attrs.update({
        "placeholder": "Masukkan kata sandi",
        "autocomplete": "current-password",
    })

    if request.method == "POST" and form.is_valid():
        user = form.get_user()
        if not user.is_staff:
            form.add_error(None, "Akun ini tidak memiliki akses administrator.")
        else:
            login(request, user)
            return redirect("analisis:dashboard")

    return render(request, "analisis/admin/login.html", {"form": form})


@login_required(login_url="analisis:admin_login")
def dashboard(request):
    """Ringkasan admin; statistik pada tampilan saat ini adalah data pratinjau."""
    if not request.user.is_staff:
        raise PermissionDenied
    return render(request, "analisis/admin/dashboard.html", _admin_context(request, "Dashboard", "dashboard", {
        "tanggal_hari_ini": timezone.localdate(),
    }))


def _admin_context(request, page_title, active_page, extra=None):
    context = {
        "admin_name": request.user.get_full_name() or request.user.get_username(),
        "page_title": page_title,
        "active_page": active_page,
    }
    if extra:
        context.update(extra)
    return context


@login_required(login_url="analisis:admin_login")
def admin_users(request):
    if not request.user.is_staff:
        raise PermissionDenied
    users = [
        {"nama": "Alya Putri", "email": "alya@example.com", "analisis": 4, "bergabung": "12 Jan 2026", "aktif": True},
        {"nama": "Raka Mahendra", "email": "raka@example.com", "analisis": 2, "bergabung": "04 Feb 2026", "aktif": True},
        {"nama": "Sinta Dewi", "email": "sinta@example.com", "analisis": 7, "bergabung": "20 Feb 2026", "aktif": True},
        {"nama": "Nadia Laras", "email": "nadia@example.com", "analisis": 1, "bergabung": "17 Mar 2026", "aktif": False},
        {"nama": "Bima Pratama", "email": "bima@example.com", "analisis": 3, "bergabung": "08 Apr 2026", "aktif": True},
    ]
    return render(request, "analisis/admin/users.html", _admin_context(request, "Data pengguna", "users", {
        "users": users,
    }))


@login_required(login_url="analisis:admin_login")
def admin_references(request):
    if not request.user.is_staff:
        raise PermissionDenied
    seasons = []
    labels = {
        "warm-spring": ("spring", "Musim Semi", "Spring"),
        "cool-summer": ("summer", "Musim Panas", "Summer"),
        "warm-autumn": ("autumn", "Musim Gugur", "Autumn"),
        "cool-winter": ("winter", "Musim Dingin", "Winter"),
    }
    for key, (season_class, label, english_label) in labels.items():
        musim = data.MUSIM[key]
        seasons.append({
            "key": key,
            "kelas": season_class,
            "label": label,
            "english_label": english_label,
            "nama": musim["nama"],
            "deskripsi": musim["deskripsi"],
            "palet": musim["palet"],
            "fashion": musim["fashion"],
        })
    return render(request, "analisis/admin/references.html", _admin_context(
        request, "Referensi warna", "references", {"seasons": seasons},
    ))


@login_required(login_url="analisis:admin_login")
def admin_statistics(request):
    if not request.user.is_staff:
        raise PermissionDenied
    return render(request, "analisis/admin/statistics.html", _admin_context(
        request, "Statistik", "statistics", {},
    ))


@require_POST
@login_required(login_url="analisis:admin_login")
def admin_logout(request):
    if not request.user.is_staff:
        raise PermissionDenied
    logout(request)
    return redirect("analisis:admin_login")


def kamera(request):
    """Langkah 1 dari 3: ambil foto dengan kamera."""
    return render(request, "analisis/kamera.html")


@ensure_csrf_cookie
def proses(request):
    """Langkah 2 dari 3: foto dikirim ke API analisis oleh proses.js."""
    return render(request, "analisis/proses.html")


@require_POST
def api_analisis(request):
    """Terima foto, analisis di memori, simpan HASIL (bukan foto) di sesi."""
    if not request.session.get(SESSION_PERSETUJUAN):
        return JsonResponse({"ok": False, "kode": "persetujuan"}, status=403)
    foto = request.FILES.get("foto")
    if foto is None:
        return JsonResponse({"ok": False, "kode": "format"}, status=400)
    try:
        hasil = services.analisis_foto(foto.read(), path_model=getattr(settings, "MEDIAPIPE_FACE_MODEL", None))
    except services.AnalisisError as err:
        return JsonResponse({"ok": False, "kode": err.kode}, status=422 if err.kode != "server" else 500)
    if hasil["keyakinan"] < services.MIN_KEYAKINAN:
        request.session.pop(SESSION_KEY, None)   # hasil tidak dipaksakan
        return JsonResponse({"ok": False, "kode": "keyakinan_rendah"}, status=422)
    request.session[SESSION_KEY] = hasil
    return JsonResponse({"ok": True})


def _alasan(ringkas):
    """Satu kalimat dasar penentuan undertone (transparansi)."""
    hue = (ringkas.get("metrik") or {}).get("hue")
    if hue is None:
        return ""
    dingin, hangat = services.HUE_DINGIN_MAKS, services.HUE_HANGAT_MIN
    if ringkas["undertone"] == "hangat":
        return f"Undertone terbaca hangat karena nilai hue kulit ({hue:.0f}) berada di atas batas hangat ({hangat:.0f})."
    if ringkas["undertone"] == "dingin":
        return f"Undertone terbaca dingin karena nilai hue kulit ({hue:.0f}) berada di bawah batas dingin ({dingin:.0f})."
    return (f"Undertone terbaca netral karena nilai hue kulit ({hue:.0f}) berada di antara "
            f"batas dingin ({dingin:.0f}) dan batas hangat ({hangat:.0f}).")


@ensure_csrf_cookie
def hasil(request):
    """Langkah 3 dari 3: tampilkan hasil analisis dari sesi."""
    ringkas = request.session.get(SESSION_KEY)
    if not ringkas or ringkas.get("musim") not in data.MUSIM:
        return redirect("analisis:beranda")
    return render(request, "analisis/hasil.html", {
        "musim": data.MUSIM[ringkas["musim"]],
        "undertone": ringkas["undertone"].capitalize(),
        "kecerahan": ringkas["kecerahan"],
        "kontras": ringkas["kontras"],
        "keyakinan": round(ringkas.get("keyakinan", 0) * 100),
        "batas_keyakinan": round(services.MIN_KEYAKINAN * 100),
        "alasan": _alasan(ringkas),
        "form": KirimHasilForm(),
    })


@require_POST
def kirim_email(request):
    """Kirim ringkasan hasil ke email pengguna. Nama dan email tidak disimpan."""
    ringkas = request.session.get(SESSION_KEY)
    if not ringkas or ringkas.get("musim") not in data.MUSIM:
        return JsonResponse({"ok": False, "pesan": "Hasil analisis tidak ditemukan."}, status=400)
    form = KirimHasilForm(request.POST)
    if not form.is_valid():
        return JsonResponse({"ok": False, "galat": {k: v[0] for k, v in form.errors.items()}}, status=400)
    musim = data.MUSIM[ringkas["musim"]]
    isi = render(request, "analisis/email/hasil_email.txt", {
        "nama": form.cleaned_data["nama"], "musim": musim,
        "undertone": ringkas["undertone"].capitalize(),
    }).content.decode()
    try:
        send_mail(f"Hasil personal color Anda: {musim['nama']}", isi, None, [form.cleaned_data["email"]])
    except Exception:
        return JsonResponse({"ok": False, "pesan": "Email belum dapat dikirim. Coba lagi nanti."}, status=502)
    return JsonResponse({"ok": True})


@require_GET
def analisis_baru(request):
    """Hapus hasil dari sesi lalu kembali ke halaman utama."""
    request.session.pop(SESSION_KEY, None)
    request.session.pop(SESSION_PERSETUJUAN, None)
    return redirect("analisis:beranda")


def error(request):
    """Halaman Error: kode kesalahan dibaca dari query string (daftar putih)."""
    kode = request.GET.get("kode", "server")
    if kode not in data.KESALAHAN:
        kode = "server"
    judul, pesan, tips = data.KESALAHAN[kode]
    return render(request, "analisis/error.html", {"judul": judul, "pesan": pesan, "tips": tips, "kode": kode},
                  status=200)
