from datetime import date, timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm
from django.core.exceptions import PermissionDenied
from django.core.mail import send_mail
from django.db.models import Max, Sum
from django.http import HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from . import data, services
from .forms import FashionRecommendationForm, KirimHasilForm, ReferenceColorForm
from .models import AnalysisRecord, DailyAnalysisStat, FashionRecommendation, ReferenceColor, ReferenceSeason

SESSION_KEY = "hasil_analisis"
SESSION_PERSETUJUAN = "persetujuan_foto"

STATISTICS_TONE_SERIES = (
    ("warm", "warm", "Warm", "#c66b46"),
    ("cool", "cool", "Cool", "#6388a6"),
    ("neutral", "neutral", "Neutral", "#8d7b91"),
)
STATISTICS_SEASON_SERIES = (
    ("warm_spring", "warm-spring", "Warm Spring", "#c66b46"),
    ("cool_summer", "cool-summer", "Cool Summer", "#6388a6"),
    ("warm_autumn", "warm-autumn", "Warm Autumn", "#a7513e"),
    ("cool_winter", "cool-winter", "Cool Winter", "#4a8296"),
)


def _build_statistics_chart(buckets, categories):
    max_count = max(
        (bucket[data_key] for bucket in buckets for data_key, _, _, _ in categories),
        default=0,
    )
    scale_max = max(max_count, 4)
    x_start, x_width, y_bottom, y_range = 42, 578, 175, 155
    series = []
    for data_key, css_key, label, color in categories:
        points = []
        for index, bucket in enumerate(buckets):
            x = x_start + x_width * index / (len(buckets) - 1)
            value = bucket[data_key]
            y = y_bottom - value * y_range / scale_max
            points.append({
                "x": f"{x:.1f}",
                "y": f"{y:.1f}",
                "value": value,
                "label": bucket["label"],
            })
        series.append({
            "key": css_key,
            "label": label,
            "color": color,
            "points": points,
            "path": " ".join(f'{point["x"]},{point["y"]}' for point in points),
            "total": sum(bucket[data_key] for bucket in buckets),
        })
    y_labels = [
        {
            "value": round(scale_max * (4 - index) / 4),
            "y": f"{y_bottom - y_range * index / 4:.1f}",
        }
        for index in range(5)
    ]
    return series, y_labels


@ensure_csrf_cookie
def beranda(request):
    """Halaman utama: tombol "Unggah foto" dan "Gunakan kamera"."""
    request.session.pop(SESSION_PERSETUJUAN, None)   # persetujuan diminta ulang tiap analisis
    palettes = []
    for season in ReferenceSeason.objects.prefetch_related("colors"):
        palettes.append({
            "key": season.key,
            "name": season.name,
            "short_name": season.name.split()[-1],
            "css_class": season.css_class,
            "description": season.description,
            "undertone": season.undertone,
            "colors": [
                color for color in season.colors.all()
                if color.category == ReferenceColor.Category.RECOMMENDED
            ],
        })
    featured_palette = next(
        (palette for palette in palettes if palette["key"] == "warm-autumn"),
        palettes[0] if palettes else None,
    )
    return render(request, "analisis/beranda.html", {
        "palettes": palettes,
        "featured_palette": featured_palette,
    })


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
        "palette_color_count": ReferenceColor.objects.filter(
            category=ReferenceColor.Category.RECOMMENDED,
        ).count(),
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
    labels = {
        "warm-spring": "Musim Semi",
        "cool-summer": "Musim Panas",
        "warm-autumn": "Musim Gugur",
        "cool-winter": "Musim Dingin",
    }
    seasons = []
    for season in ReferenceSeason.objects.prefetch_related("colors", "fashion"):
        colors = list(season.colors.all())
        seasons.append({
            "key": season.key,
            "kelas": season.css_class,
            "label": labels[season.key],
            "english_label": season.name.split()[-1],
            "nama": season.name,
            "deskripsi": season.description,
            "palet": [color for color in colors if color.category == ReferenceColor.Category.RECOMMENDED],
            "hindari": [color for color in colors if color.category == ReferenceColor.Category.AVOID],
            "fashion": list(season.fashion.all()),
        })
    selected_season = request.GET.get("season", "warm-autumn")
    if selected_season not in {season["key"] for season in seasons}:
        selected_season = seasons[0]["key"] if seasons else ""
    selected_tab = request.GET.get("tab", "recommended")
    if selected_tab not in ("recommended", "avoid", "fashion"):
        selected_tab = "recommended"
    return render(request, "analisis/admin/references.html", _admin_context(
        request, "Referensi warna", "references", {
            "seasons": seasons,
            "selected_season": selected_season,
            "selected_tab": selected_tab,
        },
    ))


def _redirect_to_reference_season(season_key, tab="recommended"):
    return redirect(f"{reverse('analisis:admin_references')}?season={season_key}&tab={tab}")


@require_POST
@login_required(login_url="analisis:admin_login")
def admin_reference_color_add(request, season_key, category):
    if not request.user.is_staff:
        raise PermissionDenied
    season = get_object_or_404(ReferenceSeason, pk=season_key)
    if category not in ReferenceColor.Category.values:
        raise PermissionDenied

    form = ReferenceColorForm(request.POST)
    if form.is_valid():
        last_position = season.colors.filter(category=category).aggregate(value=Max("position"))["value"]
        color = form.save(commit=False)
        color.season = season
        color.category = category
        color.position = (last_position if last_position is not None else -1) + 1
        color.save()
        messages.success(request, "Warna referensi berhasil ditambahkan.")
    else:
        messages.error(request, f"Data warna tidak valid: {form.errors.as_text()}")
    return _redirect_to_reference_season(season.key, category)


@require_POST
@login_required(login_url="analisis:admin_login")
def admin_reference_color_update(request, color_id):
    if not request.user.is_staff:
        raise PermissionDenied
    color = get_object_or_404(ReferenceColor.objects.select_related("season"), pk=color_id)
    form = ReferenceColorForm(request.POST, instance=color)
    if form.is_valid():
        form.save()
        messages.success(request, "Warna referensi berhasil diperbarui.")
    else:
        messages.error(request, f"Data warna tidak valid: {form.errors.as_text()}")
    return _redirect_to_reference_season(color.season_id, color.category)


@require_POST
@login_required(login_url="analisis:admin_login")
def admin_reference_color_delete(request, color_id):
    if not request.user.is_staff:
        raise PermissionDenied
    color = get_object_or_404(ReferenceColor.objects.select_related("season"), pk=color_id)
    season_key = color.season_id
    color.delete()
    messages.success(request, "Warna referensi berhasil dihapus.")
    return _redirect_to_reference_season(season_key, color.category)


@require_POST
@login_required(login_url="analisis:admin_login")
def admin_reference_fashion_add(request, season_key):
    if not request.user.is_staff:
        raise PermissionDenied
    season = get_object_or_404(ReferenceSeason, pk=season_key)
    form = FashionRecommendationForm(request.POST)
    if form.is_valid():
        last_position = season.fashion.aggregate(value=Max("position"))["value"]
        fashion = form.save(commit=False)
        fashion.season = season
        fashion.position = (last_position if last_position is not None else -1) + 1
        fashion.save()
        messages.success(request, "Rekomendasi fashion berhasil ditambahkan.")
    else:
        messages.error(request, f"Data rekomendasi tidak valid: {form.errors.as_text()}")
    return _redirect_to_reference_season(season.key, "fashion")


@require_POST
@login_required(login_url="analisis:admin_login")
def admin_reference_fashion_update(request, fashion_id):
    if not request.user.is_staff:
        raise PermissionDenied
    fashion = get_object_or_404(FashionRecommendation.objects.select_related("season"), pk=fashion_id)
    form = FashionRecommendationForm(request.POST, instance=fashion)
    if form.is_valid():
        form.save()
        messages.success(request, "Rekomendasi fashion berhasil diperbarui.")
    else:
        messages.error(request, f"Data rekomendasi tidak valid: {form.errors.as_text()}")
    return _redirect_to_reference_season(fashion.season_id, "fashion")


@require_POST
@login_required(login_url="analisis:admin_login")
def admin_reference_fashion_delete(request, fashion_id):
    if not request.user.is_staff:
        raise PermissionDenied
    fashion = get_object_or_404(FashionRecommendation.objects.select_related("season"), pk=fashion_id)
    season_key = fashion.season_id
    fashion.delete()
    messages.success(request, "Rekomendasi fashion berhasil dihapus.")
    return _redirect_to_reference_season(season_key, "fashion")


@login_required(login_url="analisis:admin_login")
def admin_statistics(request):
    if not request.user.is_staff:
        raise PermissionDenied

    period = request.GET.get("period", "monthly")
    if period not in ("daily", "monthly"):
        return HttpResponseBadRequest("Filter periode tidak valid.")

    today = timezone.localdate()
    if period == "daily":
        start_date = today - timedelta(days=6)
        bucket_dates = [start_date + timedelta(days=offset) for offset in range(7)]
        period_label = "7 hari terakhir"
        average_unit = "/hari"
    else:
        month_index = today.year * 12 + today.month - 1 - 5
        start_date = date(month_index // 12, month_index % 12 + 1, 1)
        bucket_dates = []
        month_names = ("Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des")
        for offset in range(6):
            current_month = month_index + offset
            year, month = divmod(current_month, 12)
            bucket_dates.append(date(year, month + 1, 1))
        period_label = "6 bulan terakhir"
        average_unit = "/bulan"

    rows_by_date = {
        stat.date: stat
        for stat in DailyAnalysisStat.objects.filter(date__range=(start_date, today))
    }
    buckets = []
    for bucket_date in bucket_dates:
        if period == "daily":
            label = bucket_date.strftime("%d/%m")
            bucket_rows = [rows_by_date.get(bucket_date)]
        else:
            year, month = bucket_date.year, bucket_date.month
            label = f"{month_names[month - 1]} {str(year)[-2:]}"
            bucket_rows = [
                stat for date, stat in rows_by_date.items()
                if date.year == year and date.month == month
            ]
        bucket_rows = [stat for stat in bucket_rows if stat is not None]
        buckets.append({
            "label": label,
            "attempts": sum(stat.attempts for stat in bucket_rows),
            "successes": sum(stat.successes for stat in bucket_rows),
            "warm": sum(stat.warm_results for stat in bucket_rows),
            "cool": sum(stat.cool_results for stat in bucket_rows),
            "neutral": sum(stat.neutral_results for stat in bucket_rows),
            "warm_spring": sum(stat.warm_spring for stat in bucket_rows),
            "cool_summer": sum(stat.cool_summer for stat in bucket_rows),
            "warm_autumn": sum(stat.warm_autumn for stat in bucket_rows),
            "cool_winter": sum(stat.cool_winter for stat in bucket_rows),
        })

    total_attempts = sum(bucket["attempts"] for bucket in buckets)
    total_successes = sum(bucket["successes"] for bucket in buckets)
    tone_totals = {
        "warm": sum(bucket["warm"] for bucket in buckets),
        "cool": sum(bucket["cool"] for bucket in buckets),
        "neutral": sum(bucket["neutral"] for bucket in buckets),
    }
    season_totals = {
        key: sum(bucket[key] for bucket in buckets)
        for key, _, _, _ in STATISTICS_SEASON_SERIES
    }
    tone_total = sum(tone_totals.values())
    season_total = sum(season_totals.values())
    failed_attempts = max(total_attempts - total_successes, 0)
    failure_rate = failed_attempts * 100 / total_attempts if total_attempts else 0
    average_successes = total_successes / len(buckets) if buckets else 0
    tone_labels = {"warm": "Warm", "cool": "Cool", "neutral": "Neutral"}
    season_labels = {key: label for key, _, label, _ in STATISTICS_SEASON_SERIES}
    dominant_tone = max(tone_totals, key=tone_totals.get) if tone_total else None
    dominant_season = max(season_totals, key=season_totals.get) if season_total else None
    tone_chart_series, tone_chart_y_labels = _build_statistics_chart(
        buckets, STATISTICS_TONE_SERIES,
    )
    season_chart_series, season_chart_y_labels = _build_statistics_chart(
        buckets, STATISTICS_SEASON_SERIES,
    )

    return render(request, "analisis/admin/statistics.html", _admin_context(
        request, "Statistik", "statistics", {
            "period": period,
            "period_label": period_label,
            "average_unit": average_unit,
            "buckets": buckets,
            "total_attempts": total_attempts,
            "total_successes": total_successes,
            "failed_attempts": failed_attempts,
            "failure_rate": f"{failure_rate:.1f}".replace(".", ","),
            "average_successes": f"{average_successes:.1f}".replace(".", ","),
            "tone_totals": tone_totals,
            "tone_total": tone_total,
            "tone_labels": tone_labels,
            "dominant_tone": dominant_tone,
            "dominant_tone_label": tone_labels.get(dominant_tone),
            "dominant_tone_count": tone_totals.get(dominant_tone, 0),
            "season_totals": season_totals,
            "season_total": season_total,
            "dominant_season": dominant_season,
            "dominant_season_label": season_labels.get(dominant_season),
            "dominant_season_count": season_totals.get(dominant_season, 0),
            "tone_chart_series": tone_chart_series,
            "tone_chart_y_labels": tone_chart_y_labels,
            "season_chart_series": season_chart_series,
            "season_chart_y_labels": season_chart_y_labels,
            "has_data": total_attempts > 0,
            "has_tone_data": tone_total > 0,
            "has_season_data": season_total > 0,
            "missing_tone_results": max(total_successes - tone_total, 0),
        },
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
    DailyAnalysisStat.record_attempt(season=hasil["musim"], undertone=hasil["undertone"])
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


def _reference_display(season):
    colors = list(season.colors.all())
    return {
        "nama": season.name,
        "kelas": season.css_class,
        "deskripsi": season.description,
        "undertone": season.undertone,
        "palet": [
            (color.name, color.hex_code)
            for color in colors if color.category == ReferenceColor.Category.RECOMMENDED
        ],
        "hindari": [
            (color.name, color.hex_code)
            for color in colors if color.category == ReferenceColor.Category.AVOID
        ],
        "hindari_catatan": season.avoid_note,
        "fashion": [(item.title, item.description) for item in season.fashion.all()],
        "ringkasan": season.summary,
    }


@ensure_csrf_cookie
def hasil(request):
    """Langkah 3 dari 3: tampilkan hasil analisis dari sesi."""
    ringkas = request.session.get(SESSION_KEY)
    if not ringkas or ringkas.get("musim") not in data.MUSIM:
        return redirect("analisis:beranda")
    season = get_object_or_404(
        ReferenceSeason.objects.prefetch_related("colors", "fashion"),
        pk=ringkas["musim"],
    )
    musim = _reference_display(season)
    return render(request, "analisis/hasil.html", {
        "musim": musim,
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
    season = get_object_or_404(
        ReferenceSeason.objects.prefetch_related("colors", "fashion"),
        pk=ringkas["musim"],
    )
    musim = _reference_display(season)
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
