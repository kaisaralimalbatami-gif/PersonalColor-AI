from django.core.validators import RegexValidator
from django.db import models
from django.db.models import F
from django.utils import timezone


SEASON_COUNT_FIELDS = {
    "warm-spring": "warm_spring",
    "cool-summer": "cool_summer",
    "warm-autumn": "warm_autumn",
    "cool-winter": "cool_winter",
}

SEASON_CHOICES = (
    ("warm-spring", "Warm Spring"),
    ("cool-summer", "Cool Summer"),
    ("warm-autumn", "Warm Autumn"),
    ("cool-winter", "Cool Winter"),
)

HEX_COLOR_VALIDATOR = RegexValidator(
    regex=r"^#[0-9A-Fa-f]{6}$",
    message="Kode warna harus berupa HEX, contoh #B55F42.",
)


class ReferenceSeason(models.Model):
    key = models.SlugField(max_length=32, primary_key=True)
    name = models.CharField(max_length=40)
    css_class = models.SlugField(max_length=16)
    description = models.TextField()
    undertone = models.CharField(max_length=16)
    avoid_note = models.TextField()
    summary = models.TextField()
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ("position", "key")
        verbose_name = "kategori referensi warna"
        verbose_name_plural = "kategori referensi warna"

    def __str__(self):
        return self.name


class ReferenceColor(models.Model):
    class Category(models.TextChoices):
        RECOMMENDED = "recommended", "Palet rekomendasi"
        AVOID = "avoid", "Warna yang dihindari"

    season = models.ForeignKey(ReferenceSeason, on_delete=models.CASCADE, related_name="colors")
    category = models.CharField(max_length=12, choices=Category.choices)
    name = models.CharField(max_length=40)
    hex_code = models.CharField(max_length=7, validators=[HEX_COLOR_VALIDATOR])
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ("position", "id")
        verbose_name = "warna referensi"
        verbose_name_plural = "warna referensi"

    def __str__(self):
        return f"{self.name} ({self.hex_code})"


class FashionRecommendation(models.Model):
    season = models.ForeignKey(ReferenceSeason, on_delete=models.CASCADE, related_name="fashion")
    title = models.CharField(max_length=60)
    description = models.TextField(max_length=300)
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ("position", "id")
        verbose_name = "rekomendasi fashion"
        verbose_name_plural = "rekomendasi fashion"

    def __str__(self):
        return self.title


class AnalysisRecord(models.Model):
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    name = models.CharField(max_length=50)
    email = models.EmailField(max_length=254)
    season = models.CharField(max_length=20, choices=SEASON_CHOICES)
    undertone = models.CharField(max_length=16)
    brightness = models.CharField(max_length=16)
    contrast = models.CharField(max_length=16)

    class Meta:
        ordering = ("-created_at",)
        verbose_name = "rekaman hasil analisis"
        verbose_name_plural = "rekaman hasil analisis"


class DailyAnalysisStat(models.Model):
    date = models.DateField(unique=True)
    attempts = models.PositiveIntegerField(default=0)
    successes = models.PositiveIntegerField(default=0)
    warm_results = models.PositiveIntegerField(default=0)
    cool_results = models.PositiveIntegerField(default=0)
    neutral_results = models.PositiveIntegerField(default=0)
    warm_spring = models.PositiveIntegerField(default=0)
    cool_summer = models.PositiveIntegerField(default=0)
    warm_autumn = models.PositiveIntegerField(default=0)
    cool_winter = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ("-date",)
        verbose_name = "statistik analisis harian"
        verbose_name_plural = "statistik analisis harian"

    @classmethod
    def record_attempt(cls, season=None, undertone=None):
        if season is not None and season not in SEASON_COUNT_FIELDS:
            raise ValueError(f"Kategori musim tidak dikenal: {season}")
        if season is not None and undertone not in ("hangat", "dingin", "netral"):
            raise ValueError(f"Undertone tidak dikenal: {undertone}")
        if season is None and undertone is not None:
            raise ValueError("Undertone hanya boleh dicatat untuk analisis berhasil.")

        stat, _ = cls.objects.get_or_create(date=timezone.localdate())
        increments = {"attempts": F("attempts") + 1}
        if season is not None:
            increments["successes"] = F("successes") + 1
            season_field = SEASON_COUNT_FIELDS[season]
            increments[season_field] = F(season_field) + 1
            tone_field = {
                "hangat": "warm_results",
                "dingin": "cool_results",
                "netral": "neutral_results",
            }[undertone]
            increments[tone_field] = F(tone_field) + 1

        cls.objects.filter(pk=stat.pk).update(**increments)
