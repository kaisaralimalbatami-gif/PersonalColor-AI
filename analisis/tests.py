from datetime import date, timedelta

import cv2
import numpy as np
from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import timezone

from . import data, services
from .models import AnalysisRecord, DailyAnalysisStat, FashionRecommendation, ReferenceColor, ReferenceSeason


def foto_sintetis(bgr_kulit, ukuran=400, format=".jpg"):
    """Gambar latar abu dengan 'wajah' elips berwarna kulit di tengah."""
    img = np.full((ukuran, ukuran, 3), (200, 200, 200), np.uint8)
    cv2.ellipse(img, (ukuran // 2, ukuran // 2), (ukuran // 4, ukuran // 3), 0, 0, 360, bgr_kulit, -1)
    ok, buf = cv2.imencode(format, img)
    assert ok
    return buf.tobytes()


def detektor_tetap(ukuran=400):
    kotak = (ukuran // 4, ukuran // 6, ukuran // 2, int(ukuran * 0.66))
    return lambda bgr: [kotak]


class AnalisisServiceTests(SimpleTestCase):
    def test_kulit_hangat_gelap_menjadi_warm_autumn(self):
        hasil = services.analisis_foto(foto_sintetis((70, 120, 170)), detektor=detektor_tetap())
        self.assertEqual(hasil["undertone"], "hangat")
        self.assertEqual(hasil["musim"], "warm-autumn")

    def test_kulit_hangat_terang_menjadi_warm_spring(self):
        hasil = services.analisis_foto(foto_sintetis((160, 195, 235)), detektor=detektor_tetap())
        self.assertEqual(hasil["musim"], "warm-spring")

    def test_semua_musim_ada_di_data(self):
        for kunci in ("warm-spring", "cool-summer", "warm-autumn", "cool-winter"):
            self.assertIn(kunci, data.MUSIM)

    def test_tanpa_wajah(self):
        with self.assertRaises(services.AnalisisError) as ctx:
            services.analisis_foto(foto_sintetis((70, 120, 170)), detektor=lambda b: [])
        self.assertEqual(ctx.exception.kode, "tidak_ada_wajah")

    def test_dua_wajah(self):
        k = (100, 66, 200, 264)
        with self.assertRaises(services.AnalisisError) as ctx:
            services.analisis_foto(foto_sintetis((70, 120, 170)), detektor=lambda b: [k, k])
        self.assertEqual(ctx.exception.kode, "banyak_wajah")

    def test_format_tidak_didukung(self):
        with self.assertRaises(services.AnalisisError) as ctx:
            services.analisis_foto(b"GIF89a-bukan-jpg-atau-png", detektor=detektor_tetap())
        self.assertEqual(ctx.exception.kode, "format")

    def test_ukuran_terlalu_besar(self):
        with self.assertRaises(services.AnalisisError) as ctx:
            services.analisis_foto(b"\xff\xd8\xff" + b"0" * (services.MAKS_BYTES + 1), detektor=detektor_tetap())
        self.assertEqual(ctx.exception.kode, "ukuran")

    def test_klasifikasi_batas(self):
        self.assertEqual(services.klasifikasi_undertone(60), "hangat")
        self.assertEqual(services.klasifikasi_undertone(45), "dingin")
        self.assertEqual(services.klasifikasi_undertone(53), "netral")
        self.assertEqual(services.klasifikasi_kecerahan(70), "Terang")
        self.assertEqual(services.klasifikasi_kecerahan(40), "Gelap")


class HalamanTests(TestCase):
    def test_halaman_dapat_dibuka(self):
        for nama in ("beranda", "kamera", "proses", "error"):
            self.assertEqual(self.client.get(reverse(f"analisis:{nama}")).status_code, 200, nama)

    def test_palete_beranda_diambil_dari_referensi_database(self):
        color = ReferenceColor.objects.filter(
            season_id="warm-autumn",
            category=ReferenceColor.Category.RECOMMENDED,
        ).order_by("position").first()
        color.name = "Warna DB Terkini"
        color.hex_code = "#123ABC"
        color.save()

        response = self.client.get(reverse("analisis:beranda"))

        self.assertEqual(len(response.context["palettes"]), 4)
        self.assertEqual(response.context["featured_palette"]["name"], "Warm Autumn")
        self.assertContains(response, "Warm Autumn")
        self.assertContains(response, "Warna DB Terkini")
        self.assertContains(response, "#123ABC")
        self.assertNotContains(response, "Terracotta")

    def test_hasil_tanpa_sesi_kembali_ke_beranda(self):
        self.assertRedirects(self.client.get(reverse("analisis:hasil")), reverse("analisis:beranda"))

    def test_hasil_dengan_sesi(self):
        s = self.client.session
        s["hasil_analisis"] = {"musim": "warm-autumn", "undertone": "hangat", "kecerahan": "Sedang", "kontras": "Sedang"}
        s.save()
        resp = self.client.get(reverse("analisis:hasil"))
        self.assertContains(resp, "Warm Autumn")
        self.assertContains(resp, "#B55F42")
        self.assertContains(resp, 'id="foto-hasil"')
        self.assertContains(resp, 'data-clear-photo')
        self.assertNotContains(resp, "data:image/")
        html = resp.content.decode()
        self.assertLess(html.index("analisis/js/photo.js"), html.index("analisis/js/hasil.js"))
        self.assertContains(resp, "analisis/js/hasil.js?v=2")
        self.assertContains(resp, "analisis/css/hasil.css?v=3")

    def test_hal_proses_memuat_javascript_terbaru(self):
        response = self.client.get(reverse("analisis:proses"))
        self.assertContains(response, "analisis/js/proses.js?v=2")

    def test_kode_error_tidak_dikenal_memakai_default(self):
        self.assertContains(self.client.get(reverse("analisis:error") + "?kode=<script>"), "Terjadi kesalahan")

    def test_api_tanpa_foto(self):
        self.client.post(reverse("analisis:setuju"), {"setuju": "1"})
        self.assertEqual(self.client.post(reverse("analisis:api_analisis")).status_code, 400)
        self.assertFalse(DailyAnalysisStat.objects.exists())

    def test_kirim_email_valid_dan_tidak_valid(self):
        s = self.client.session
        s["hasil_analisis"] = {"musim": "warm-autumn", "undertone": "hangat", "kecerahan": "Sedang", "kontras": "Sedang"}
        s.save()
        url = reverse("analisis:kirim_email")
        self.assertEqual(self.client.post(url, {"nama": "", "email": "salah"}).status_code, 400)
        with mock.patch("analisis.views.send_mail", return_value=1):
            response = self.client.post(url, {"nama": "Divani", "email": "d@example.com"})
        self.assertEqual(response.status_code, 200)
        record = AnalysisRecord.objects.get()
        self.assertEqual(record.name, "Divani")
        self.assertEqual(record.email, "d@example.com")
        self.assertEqual(record.season, "warm-autumn")
        self.assertEqual(record.undertone, "hangat")
        self.assertEqual(record.brightness, "Sedang")
        self.assertEqual(record.contrast, "Sedang")

    def test_email_gagal_tidak_menyimpan_rekaman_pengguna(self):
        s = self.client.session
        s["hasil_analisis"] = {"musim": "warm-autumn", "undertone": "hangat", "kecerahan": "Sedang", "kontras": "Sedang"}
        s.save()

        with mock.patch("analisis.views.send_mail", side_effect=OSError("SMTP unavailable")):
            response = self.client.post(reverse("analisis:kirim_email"), {
                "nama": "Divani",
                "email": "d@example.com",
            })

        self.assertEqual(response.status_code, 502)
        self.assertFalse(AnalysisRecord.objects.exists())

        with mock.patch("analisis.views.send_mail", return_value=0):
            response = self.client.post(reverse("analisis:kirim_email"), {
                "nama": "Divani",
                "email": "d@example.com",
            })
        self.assertEqual(response.status_code, 502)
        self.assertFalse(AnalysisRecord.objects.exists())


class DashboardAdminTests(TestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_user(
            username="admin-ui",
            password="Secure-test-pass-123",
            is_staff=True,
        )

    def test_dashboard_memerlukan_login(self):
        response = self.client.get(reverse("analisis:dashboard"))
        self.assertRedirects(
            response,
            f"{reverse('analisis:admin_login')}?next={reverse('analisis:dashboard')}",
        )

    def test_admin_dapat_login_dan_membuka_dashboard(self):
        login_response = self.client.post(reverse("analisis:admin_login"), {
            "username": "admin-ui",
            "password": "Secure-test-pass-123",
        })
        self.assertRedirects(login_response, reverse("analisis:dashboard"))
        dashboard_response = self.client.get(reverse("analisis:dashboard"))
        self.assertContains(dashboard_response, "Dashboard")
        self.assertContains(dashboard_response, "Belum ada data analisis")
        self.assertContains(dashboard_response, "Admin-Ui")
        self.assertNotContains(dashboard_response, "Tambah referensi")
        self.assertNotContains(dashboard_response, "Data contoh")

    def test_dashboard_menggunakan_agregat_analisis_database(self):
        today = timezone.localdate()
        DailyAnalysisStat.objects.create(
            date=today,
            attempts=4,
            successes=3,
            warm_autumn=2,
            cool_summer=1,
        )
        DailyAnalysisStat.objects.create(
            date=today - timedelta(days=1),
            attempts=2,
            successes=1,
            cool_winter=1,
        )
        AnalysisRecord.objects.create(
            name="Divani",
            email="d@example.com",
            season="warm-autumn",
            undertone="hangat",
            brightness="Sedang",
            contrast="Sedang",
        )
        AnalysisRecord.objects.create(
            name="Divani",
            email="d@example.com",
            season="warm-spring",
            undertone="hangat",
            brightness="Terang",
            contrast="Sedang",
        )

        self.client.force_login(self.admin)
        response = self.client.get(reverse("analisis:dashboard"))

        self.assertEqual(response.context["analysis_today"], 4)
        self.assertEqual(response.context["saved_email_count"], 1)
        self.assertEqual(response.context["palette_color_count"], 24)
        self.assertEqual(response.context["total_attempts"], 6)
        self.assertEqual(response.context["total_successes"], 4)
        self.assertEqual(response.context["success_rate"], "66,7%")
        self.assertEqual(response.context["analysis_change"], "+100,0% dari kemarin")
        self.assertEqual(
            next(point for point in response.context["chart_points"] if point["date"] == today)["count"],
            4,
        )
        distribution = {item["key"]: item for item in response.context["distribution"]}
        self.assertEqual(distribution["warm-autumn"]["percentage"], 50)
        self.assertEqual(distribution["cool-summer"]["percentage"], 25)
        self.assertEqual(distribution["cool-winter"]["percentage"], 25)
        self.assertContains(response, "Analisis harian")
        self.assertNotContains(response, "Pengguna guest terdeteksi")

    def test_statistik_mengagregasi_undertone_dan_filter_7_hari_atau_6_bulan(self):
        today = timezone.localdate()
        start_month_index = today.year * 12 + today.month - 1 - 5
        monthly_start = date(start_month_index // 12, start_month_index % 12 + 1, 1)
        DailyAnalysisStat.objects.create(
            date=today - timedelta(days=2),
            attempts=4,
            successes=3,
            warm_results=1,
            cool_results=1,
            neutral_results=1,
            warm_autumn=2,
            cool_summer=1,
        )
        DailyAnalysisStat.objects.create(
            date=today.replace(day=1) - timedelta(days=8),
            attempts=5,
            successes=5,
            warm_results=2,
            cool_results=2,
            neutral_results=1,
            warm_spring=2,
            cool_winter=3,
        )
        DailyAnalysisStat.objects.create(
            date=monthly_start - timedelta(days=1),
            attempts=6,
            successes=6,
            warm_results=3,
            cool_results=2,
            neutral_results=1,
        )
        self.client.force_login(self.admin)

        daily = self.client.get(reverse("analisis:admin_statistics"), {"period": "daily"})
        self.assertEqual(daily.context["total_attempts"], 4)
        self.assertEqual(daily.context["total_successes"], 3)
        self.assertEqual(daily.context["tone_totals"], {"warm": 1, "cool": 1, "neutral": 1})
        self.assertEqual(daily.context["season_totals"], {
            "warm_spring": 0,
            "cool_summer": 1,
            "warm_autumn": 2,
            "cool_winter": 0,
        })
        self.assertEqual(len(daily.context["buckets"]), 7)
        self.assertEqual(daily.context["failure_rate"], "25,0")
        self.assertContains(daily, "Warm Autumn")
        self.assertContains(daily, "Cool Winter")
        self.assertNotContains(daily, "Data pada halaman ini adalah contoh")

        monthly = self.client.get(reverse("analisis:admin_statistics"), {"period": "monthly"})
        self.assertEqual(monthly.context["total_attempts"], 9)
        self.assertEqual(monthly.context["tone_totals"], {"warm": 3, "cool": 3, "neutral": 2})
        self.assertEqual(monthly.context["season_totals"], {
            "warm_spring": 2,
            "cool_summer": 1,
            "warm_autumn": 2,
            "cool_winter": 3,
        })
        self.assertEqual(len(monthly.context["buckets"]), 6)

    def test_statistik_menampilkan_keadaan_kosong_dan_menolak_filter_tidak_valid(self):
        self.client.force_login(self.admin)
        response = self.client.get(reverse("analisis:admin_statistics"), {"period": "yearly"})
        self.assertEqual(response.status_code, 400)

        response = self.client.get(reverse("analisis:admin_statistics"), {"period": "daily"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Belum ada data analisis untuk 7 hari terakhir")
        self.assertContains(response, "Belum ada data kategori musim")

        DailyAnalysisStat.objects.create(
            date=timezone.localdate(),
            attempts=2,
            successes=2,
        )
        response = self.client.get(reverse("analisis:admin_statistics"), {"period": "daily"})
        self.assertContains(response, "2 hasil historis")
        self.assertContains(response, "Belum ada hasil undertone yang tercatat")

    def test_login_kosong_menampilkan_peringatan_per_field(self):
        response = self.client.post(reverse("analisis:admin_login"), {})

        self.assertTrue(response.context["form"].is_bound)
        self.assertIn("username", response.context["form"].errors)
        self.assertIn("password", response.context["form"].errors)
        self.assertContains(response, 'aria-invalid="true"')

    def test_kredensial_salah_menampilkan_peringatan_umum(self):
        response = self.client.post(reverse("analisis:admin_login"), {
            "username": "admin-ui",
            "password": "kata-sandi-salah",
        })

        self.assertIn("__all__", response.context["form"].errors)
        self.assertFalse(response.wsgi_request.user.is_authenticated)
        self.assertContains(response, 'role="alert"')

    def test_login_mengikuti_next_internal_dan_mengabaikan_next_eksternal(self):
        login_url = reverse("analisis:admin_login")
        credentials = {"username": "admin-ui", "password": "Secure-test-pass-123"}
        users_url = reverse("analisis:admin_users")

        response = self.client.post(login_url, {**credentials, "next": users_url})
        self.assertRedirects(response, users_url)
        self.client.logout()

        response = self.client.post(login_url, {**credentials, "next": "https://example.com/"})
        self.assertRedirects(response, reverse("analisis:dashboard"))

    def test_tiga_halaman_admin_memerlukan_staff_dan_dapat_dibuka(self):
        AnalysisRecord.objects.create(
            name="Alya Putri",
            email="alya@example.com",
            season="warm-autumn",
            undertone="hangat",
            brightness="Sedang",
            contrast="Sedang",
        )
        routes = (
            ("admin_users", ("Data pengguna", "Alya Putri", "alya@example.com", "Warm Autumn")),
            ("admin_references", ("Referensi warna", "Terracotta")),
            ("admin_statistics", ("Statistik penggunaan", "Tren undertone")),
        )
        for route, expected_content in routes:
            response = self.client.get(reverse(f"analisis:{route}"))
            self.assertRedirects(
                response,
                f"{reverse('analisis:admin_login')}?next={reverse(f'analisis:{route}')}",
            )
            self.client.force_login(self.admin)
            response = self.client.get(reverse(f"analisis:{route}"))
            self.assertEqual(response.status_code, 200, route)
            for content in expected_content:
                self.assertContains(response, content)
            self.client.logout()

    def test_admin_dapat_menghapus_rekaman_pengguna(self):
        record = AnalysisRecord.objects.create(
            name="Alya Putri",
            email="alya@example.com",
            season="warm-autumn",
            undertone="hangat",
            brightness="Sedang",
            contrast="Sedang",
        )
        self.client.force_login(self.admin)
        delete_url = reverse("analisis:admin_user_delete", args=[record.pk])

        self.assertEqual(self.client.get(delete_url).status_code, 405)
        response = self.client.post(delete_url, follow=True)

        self.assertRedirects(response, reverse("analisis:admin_users"))
        self.assertFalse(AnalysisRecord.objects.filter(pk=record.pk).exists())
        self.assertContains(response, "Rekaman hasil analisis berhasil dihapus")
        self.assertContains(response, "Belum ada hasil tersimpan")

    def test_pengguna_non_staff_tidak_dapat_login_admin(self):
        pengguna = get_user_model().objects.create_user(username="pengguna", password="User-pass-123")
        response = self.client.post(reverse("analisis:admin_login"), {
            "username": "pengguna",
            "password": "User-pass-123",
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "tidak memiliki akses administrator")
        self.assertFalse(response.wsgi_request.user.is_authenticated)
        self.client.force_login(pengguna)
        for route in ("dashboard", "admin_users", "admin_references", "admin_statistics"):
            self.assertEqual(self.client.get(reverse(f"analisis:{route}")).status_code, 403, route)
        record = AnalysisRecord.objects.create(
            name="Alya Putri",
            email="alya@example.com",
            season="warm-autumn",
            undertone="hangat",
            brightness="Sedang",
            contrast="Sedang",
        )
        self.assertEqual(
            self.client.post(reverse("analisis:admin_user_delete", args=[record.pk])).status_code,
            403,
        )
        self.assertTrue(AnalysisRecord.objects.filter(pk=record.pk).exists())

    def test_logout_memerlukan_post_dan_mengakhiri_sesi_admin(self):
        self.client.force_login(self.admin)
        logout_response = self.client.post(reverse("analisis:admin_logout"))
        self.assertRedirects(logout_response, reverse("analisis:admin_login"))
        dashboard_response = self.client.get(reverse("analisis:dashboard"))
        self.assertEqual(dashboard_response.status_code, 302)


class ReferenceManagementTests(TestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_user(
            username="reference-admin",
            password="Secure-test-pass-123",
            is_staff=True,
        )
        self.season = ReferenceSeason.objects.get(pk="warm-autumn")
        self.client.force_login(self.admin)

    def test_seeded_references_are_available_in_admin_and_database(self):
        self.assertEqual(ReferenceSeason.objects.count(), 4)
        self.assertEqual(ReferenceColor.objects.filter(category=ReferenceColor.Category.RECOMMENDED).count(), 24)
        self.assertEqual(ReferenceColor.objects.filter(category=ReferenceColor.Category.AVOID).count(), 16)
        self.assertEqual(FashionRecommendation.objects.count(), 12)

        response = self.client.get(reverse("analisis:admin_references"))
        self.assertContains(response, "Terracotta")
        self.assertContains(response, "Smart casual")
        self.assertNotContains(response, "hanya tersimpan sementara di browser")

    def test_color_crud_updates_user_result_using_database(self):
        add_url = reverse("analisis:admin_reference_color_add", args=[self.season.key, "recommended"])
        response = self.client.post(add_url, {"name": "Test Rose", "hex_code": "#abc123"})
        self.assertRedirects(
            response,
            f"{reverse('analisis:admin_references')}?season=warm-autumn&tab=recommended",
        )
        color = ReferenceColor.objects.get(season=self.season, name="Test Rose")
        self.assertEqual(color.hex_code, "#ABC123")

        response = self.client.post(reverse("analisis:admin_reference_color_update", args=[color.pk]), {
            "name": "Updated Rose",
            "hex_code": "#102030",
        })
        self.assertEqual(response.status_code, 302)
        color.refresh_from_db()
        self.assertEqual(color.name, "Updated Rose")
        self.assertEqual(color.hex_code, "#102030")

        fashion = FashionRecommendation.objects.filter(season=self.season).first()
        self.client.post(reverse("analisis:admin_reference_fashion_update", args=[fashion.pk]), {
            "title": "Gaya baru",
            "description": "Rekomendasi yang diperbarui dari database.",
        })

        session = self.client.session
        session["hasil_analisis"] = {
            "musim": self.season.key,
            "undertone": "hangat",
            "kecerahan": "Sedang",
            "kontras": "Sedang",
        }
        session.save()
        result = self.client.get(reverse("analisis:hasil"))
        self.assertContains(result, "Updated Rose")
        self.assertContains(result, "#102030")
        self.assertContains(result, "Gaya baru")
        self.assertContains(result, "Rekomendasi yang diperbarui dari database.")
        self.assertNotContains(result, "Test Rose")

        delete_url = reverse("analisis:admin_reference_color_delete", args=[color.pk])
        self.assertEqual(self.client.get(delete_url).status_code, 405)
        self.client.post(delete_url)
        self.assertFalse(ReferenceColor.objects.filter(pk=color.pk).exists())
        self.assertNotContains(self.client.get(reverse("analisis:hasil")), "Updated Rose")

    def test_color_hex_dan_category_divalidasi(self):
        initial_count = ReferenceColor.objects.count()
        response = self.client.post(
            reverse("analisis:admin_reference_color_add", args=[self.season.key, "recommended"]),
            {"name": "Warna tidak valid", "hex_code": "merah"},
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(ReferenceColor.objects.count(), initial_count)
        self.assertContains(response, "Kode warna harus berupa HEX")

        invalid_category = self.client.post(
            reverse("analisis:admin_reference_color_add", args=[self.season.key, "unknown"]),
            {"name": "Warna", "hex_code": "#112233"},
        )
        self.assertEqual(invalid_category.status_code, 403)

    def test_fashion_recommendation_can_be_created_and_deleted(self):
        add_url = reverse("analisis:admin_reference_fashion_add", args=[self.season.key])
        response = self.client.post(add_url, {
            "title": "Gaya tambahan",
            "description": "Saran yang disimpan.",
        })
        self.assertEqual(response.status_code, 302)
        fashion = FashionRecommendation.objects.get(season=self.season, title="Gaya tambahan")

        response = self.client.post(reverse("analisis:admin_reference_fashion_delete", args=[fashion.pk]))
        self.assertEqual(response.status_code, 302)
        self.assertFalse(FashionRecommendation.objects.filter(pk=fashion.pk).exists())

    def test_non_staff_cannot_change_references(self):
        self.client.logout()
        user = get_user_model().objects.create_user(username="regular-user", password="User-pass-123")
        self.client.force_login(user)
        initial_count = ReferenceColor.objects.count()

        response = self.client.post(
            reverse("analisis:admin_reference_color_add", args=[self.season.key, "recommended"]),
            {"name": "No access", "hex_code": "#112233"},
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(ReferenceColor.objects.count(), initial_count)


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
        self.assertFalse(DailyAnalysisStat.objects.exists())

    def test_keyakinan_rendah_tidak_menampilkan_hasil(self):
        self._setuju()
        with mock.patch("analisis.services.analisis_foto", return_value=self._hasil(0.45)):
            r = self.client.post(reverse("analisis:api_analisis"), {"foto": self._foto()})
        self.assertEqual(r.status_code, 422)
        self.assertEqual(r.json()["kode"], "keyakinan_rendah")
        self.assertNotIn("hasil_analisis", self.client.session)
        stat = DailyAnalysisStat.objects.get(date=timezone.localdate())
        self.assertEqual(stat.attempts, 1)
        self.assertEqual(stat.successes, 0)

    def test_keyakinan_cukup_menampilkan_hasil_dan_panel_literasi(self):
        self._setuju()
        with mock.patch("analisis.services.analisis_foto", return_value=self._hasil(0.9)):
            r = self.client.post(reverse("analisis:api_analisis"), {"foto": self._foto()})
        self.assertEqual(r.status_code, 200)
        self.assertIn("hasil_analisis", self.client.session)
        self.assertNotIn("foto", self.client.session["hasil_analisis"])
        self.assertFalse(AnalysisRecord.objects.exists())
        stat = DailyAnalysisStat.objects.get(date=timezone.localdate())
        self.assertEqual(stat.attempts, 1)
        self.assertEqual(stat.successes, 1)
        self.assertEqual(stat.warm_autumn, 1)
        self.assertEqual(stat.warm_results, 1)
        self.assertEqual(stat.cool_results, 0)
        self.assertEqual(stat.neutral_results, 0)
        halaman = self.client.get(reverse("analisis:hasil"))
        self.assertContains(halaman, "Bagaimana AI ini bekerja dan batasannya")
        self.assertContains(halaman, "90%")

    def test_api_mencatat_undertone_dingin_dan_netral(self):
        self._setuju()
        for undertone in ("dingin", "netral"):
            hasil = self._hasil(0.9)
            hasil["musim"] = "cool-summer"
            hasil["undertone"] = undertone
            with mock.patch("analisis.services.analisis_foto", return_value=hasil):
                response = self.client.post(
                    reverse("analisis:api_analisis"),
                    {"foto": self._foto()},
                )
            self.assertEqual(response.status_code, 200)

        stat = DailyAnalysisStat.objects.get(date=timezone.localdate())
        self.assertEqual(stat.warm_results, 0)
        self.assertEqual(stat.cool_results, 1)
        self.assertEqual(stat.neutral_results, 1)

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
