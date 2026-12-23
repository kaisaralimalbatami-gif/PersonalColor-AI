from django.urls import path
from . import views

app_name = "analisis"

urlpatterns = [
    path("", views.beranda, name="beranda"),
    path("setuju/", views.setuju, name="setuju"),
    path("dashboard/login/", views.admin_login, name="admin_login"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("dashboard/pengguna/<int:record_id>/hapus/", views.admin_user_delete, name="admin_user_delete"),
    path("dashboard/pengguna/", views.admin_users, name="admin_users"),
    path("dashboard/referensi/", views.admin_references, name="admin_references"),
    path("dashboard/referensi/<slug:season_key>/warna/<str:category>/tambah/", views.admin_reference_color_add, name="admin_reference_color_add"),
    path("dashboard/referensi/warna/<int:color_id>/ubah/", views.admin_reference_color_update, name="admin_reference_color_update"),
    path("dashboard/referensi/warna/<int:color_id>/hapus/", views.admin_reference_color_delete, name="admin_reference_color_delete"),
    path("dashboard/referensi/<slug:season_key>/fashion/tambah/", views.admin_reference_fashion_add, name="admin_reference_fashion_add"),
    path("dashboard/referensi/fashion/<int:fashion_id>/ubah/", views.admin_reference_fashion_update, name="admin_reference_fashion_update"),
    path("dashboard/referensi/fashion/<int:fashion_id>/hapus/", views.admin_reference_fashion_delete, name="admin_reference_fashion_delete"),
    path("dashboard/statistik/", views.admin_statistics, name="admin_statistics"),
    path("dashboard/logout/", views.admin_logout, name="admin_logout"),
    path("kamera/", views.kamera, name="kamera"),
    path("proses/", views.proses, name="proses"),
    path("api/analisis/", views.api_analisis, name="api_analisis"),
    path("hasil/", views.hasil, name="hasil"),
    path("hasil/email/", views.kirim_email, name="kirim_email"),
    path("baru/", views.analisis_baru, name="baru"),
    path("error/", views.error, name="error"),
]
