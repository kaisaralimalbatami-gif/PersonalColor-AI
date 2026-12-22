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
    warm_spring = models.PositiveIntegerField(default=0)
    cool_summer = models.PositiveIntegerField(default=0)
    warm_autumn = models.PositiveIntegerField(default=0)
    cool_winter = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ("-date",)
        verbose_name = "statistik analisis harian"
        verbose_name_plural = "statistik analisis harian"

    @classmethod
    def record_attempt(cls, season=None):
        if season is not None and season not in SEASON_COUNT_FIELDS:
            raise ValueError(f"Kategori musim tidak dikenal: {season}")

        stat, _ = cls.objects.get_or_create(date=timezone.localdate())
        increments = {"attempts": F("attempts") + 1}
        if season is not None:
            increments["successes"] = F("successes") + 1
            season_field = SEASON_COUNT_FIELDS[season]
            increments[season_field] = F(season_field) + 1

        cls.objects.filter(pk=stat.pk).update(**increments)
