from datetime import timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm
from django.core.exceptions import PermissionDenied
from django.core.mail import send_mail
from django.db.models import Sum
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from . import data, services
from .forms import KirimHasilForm
from .models import AnalysisRecord, DailyAnalysisStat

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
    redirect_to = request.POST.get("next", "") if request.method == "POST" else request.GET.get("next", "")
    if not url_has_allowed_host_and_scheme(
        redirect_to,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        redirect_to = ""

    if request.user.is_authenticated and request.user.is_staff:
        return redirect(redirect_to or "analisis:dashboard")

    form = AuthenticationForm(request, data=request.POST if request.method == "POST" else None)
    form.fields["username"].widget.attrs.pop("autofocus", None)
    form.fields["username"].widget.attrs.update({
        "placeholder": "Masukkan username",
        "autocomplete": "username",
    })
    form.fields["password"].widget.attrs.update({
        "placeholder": "Masukkan kata sandi",
        "autocomplete": "current-password",
    })
    if form.errors.get("username"):
        form.fields["username"].widget.attrs.update({
            "aria-invalid": "true",
            "aria-describedby": "username-error",
        })
    if form.errors.get("password"):
        form.fields["password"].widget.attrs.update({
            "aria-invalid": "true",
            "aria-describedby": "password-error",
        })

    if request.method == "POST" and form.is_valid():
        user = form.get_user()
        if not user.is_staff:
            form.add_error(None, "Akun ini tidak memiliki akses administrator.")
        else:
            login(request, user)
            return redirect(redirect_to or "analisis:dashboard")

    return render(request, "analisis/admin/login.html", {"form": form, "next": redirect_to})


@login_required(login_url="analisis:admin_login")
def dashboard(request):
    """Ringkasan admin dari agregat analisis harian dan data aplikasi."""
    if not request.user.is_staff:
        raise PermissionDenied

    today = timezone.localdate()
    yesterday = today - timedelta(days=1)
    week_start = today - timedelta(days=6)
    stats_by_date = {
        stat.date: stat
        for stat in DailyAnalysisStat.objects.filter(date__range=(week_start, today))
    }
    season_fields = {
        key.replace("-", "_"): Sum(key.replace("-", "_"))
        for key in data.MUSIM
    }
    totals = DailyAnalysisStat.objects.aggregate(
        attempts=Sum("attempts"),
        successes=Sum("successes"),
        **season_fields,
    )
    total_attempts = totals["attempts"] or 0
    total_successes = totals["successes"] or 0
    today_stat = stats_by_date.get(today)
    yesterday_stat = DailyAnalysisStat.objects.filter(date=yesterday).first()
    attempts_today = today_stat.attempts if today_stat else 0
    attempts_yesterday = yesterday_stat.attempts if yesterday_stat else 0

    analysis_change = None
    analysis_change_is_negative = False
    if attempts_yesterday:
        change = (attempts_today - attempts_yesterday) * 100 / attempts_yesterday
        analysis_change = f"{change:+.1f}% dari kemarin".replace(".", ",")
        analysis_change_is_negative = change < 0
        analysis_comparison = ""
    elif attempts_today:
        analysis_comparison = "Belum ada data kemarin"
    else:
        analysis_comparison = "Belum ada analisis hari ini"

    chart_points = []
    for index in range(7):
        day = week_start + timedelta(days=index)
        stat = stats_by_date.get(day)
        count = stat.attempts if stat else 0
        chart_points.append({
            "x": round(25 + index * (490 / 6), 1),
            "date": day,
            "label": ("Sen", "Sel", "Rab", "Kam", "Jum", "Sab", "Min")[day.weekday()],
            "count": count,
        })

    chart_max = max((point["count"] for point in chart_points), default=0)
    for point in chart_points:
        point["y"] = round(172 - point["count"] / chart_max * 150, 1) if chart_max else 172
    chart_line = " ".join(f'{point["x"]},{point["y"]}' for point in chart_points)
    chart_area = f'M{chart_points[0]["x"]} 172 L' + " L".join(
        f'{point["x"]} {point["y"]}' for point in chart_points
    ) + f' L{chart_points[-1]["x"]} 172 Z'
    chart_y_labels = [
        str(round(chart_max * portion))
        for portion in (1, 0.75, 0.5, 0.25, 0)
    ]

    season_labels = {
        "warm-spring": "Musim Semi",
        "cool-summer": "Musim Panas",
        "warm-autumn": "Musim Gugur",
        "cool-winter": "Musim Dingin",
    }
    season_colors = {
        "spring": "#729aaa",
        "summer": "#e0a750",
        "autumn": "#b65f4c",
        "winter": "#554b70",
    }
    distribution = []
    gradient_stops = []
    offset = 0
    for key in ("warm-autumn", "warm-spring", "cool-summer", "cool-winter"):
        field = key.replace("-", "_")
        count = totals[field] or 0
        season = data.MUSIM[key]
        start = offset * 100 / total_successes if total_successes else 0
        offset += count
        end = offset * 100 / total_successes if total_successes else 0
        color = season_colors[season["kelas"]]
        distribution.append({
            "key": key,
            "label": season_labels[key],
            "css_class": season["kelas"],
            "count": count,
            "percentage": round(count * 100 / total_successes) if total_successes else 0,
        })
        if count:
            gradient_stops.append(f"{color} {start:.2f}% {end:.2f}%")

    distribution_gradient = (
        f'conic-gradient({", ".join(gradient_stops)})'
        if gradient_stops else "conic-gradient(#eee8e8 0% 100%)"
    )
    rate_display = (
        f"{total_successes * 100 / total_attempts:.1f}%".replace(".", ",")
        if total_attempts else None
    )
    hour = timezone.localtime().hour
    greeting = (
        "Selamat pagi" if 5 <= hour < 11 else
        "Selamat siang" if 11 <= hour < 15 else
        "Selamat sore" if 15 <= hour < 18 else
        "Selamat malam"
    )

    return render(request, "analisis/admin/dashboard.html", _admin_context(request, "Dashboard", "dashboard", {
        "tanggal_hari_ini": today,
        "greeting": greeting,
        "analysis_today": attempts_today,
        "analysis_comparison": analysis_comparison,
        "analysis_change": analysis_change,
        "analysis_change_is_negative": analysis_change_is_negative,
        "saved_email_count": AnalysisRecord.objects.order_by().values("email").distinct().count(),
        "palette_color_count": sum(len(season["palet"]) for season in data.MUSIM.values()),
        "success_rate": rate_display,
        "total_attempts": total_attempts,
        "has_analyses": bool(total_attempts),
        "total_successes": total_successes,
        "distribution": distribution,
        "distribution_gradient": distribution_gradient,
        "chart_points": chart_points,
        "chart_line": chart_line,
        "chart_area": chart_area,
        "chart_y_labels": chart_y_labels,
        "recent_days": DailyAnalysisStat.objects.filter(attempts__gt=0).order_by("-date")[:3],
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
    records = list(AnalysisRecord.objects.all())
    return render(request, "analisis/admin/users.html", _admin_context(request, "Data pengguna", "users", {
        "records": records,
    }))


@require_POST
@login_required(login_url="analisis:admin_login")
def admin_user_delete(request, record_id):
    if not request.user.is_staff:
        raise PermissionDenied
    record = get_object_or_404(AnalysisRecord, pk=record_id)
    record.delete()
    messages.success(request, "Rekaman hasil analisis berhasil dihapus.")
    return redirect("analisis:admin_users")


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
        DailyAnalysisStat.record_attempt()
        return JsonResponse({"ok": False, "kode": err.kode}, status=422 if err.kode != "server" else 500)
    if hasil["keyakinan"] < services.MIN_KEYAKINAN:
        request.session.pop(SESSION_KEY, None)   # hasil tidak dipaksakan
        DailyAnalysisStat.record_attempt()
        return JsonResponse({"ok": False, "kode": "keyakinan_rendah"}, status=422)
    DailyAnalysisStat.record_attempt(season=hasil["musim"])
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
    """Kirim hasil melalui email dan simpan ringkasannya tanpa menyimpan foto."""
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
        jumlah_email_terkirim = send_mail(
            f"Hasil personal color Anda: {musim['nama']}", isi, None, [form.cleaned_data["email"]],
        )
    except Exception:
        return JsonResponse({"ok": False, "pesan": "Email belum dapat dikirim. Coba lagi nanti."}, status=502)
    if jumlah_email_terkirim != 1:
        return JsonResponse({"ok": False, "pesan": "Email belum dapat dikirim. Coba lagi nanti."}, status=502)

    AnalysisRecord.objects.create(
        name=form.cleaned_data["nama"],
        email=form.cleaned_data["email"],
        season=ringkas["musim"],
        undertone=ringkas["undertone"],
        brightness=ringkas["kecerahan"],
        contrast=ringkas["kontras"],
    )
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
