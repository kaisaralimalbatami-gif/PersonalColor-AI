from django import forms

from .models import FashionRecommendation, ReferenceColor


class KirimHasilForm(forms.Form):
    nama = forms.CharField(
        label="Nama Anda", max_length=50,
        error_messages={"required": "Nama wajib diisi.", "max_length": "Nama maksimal 50 karakter."},
        widget=forms.TextInput(attrs={"placeholder": "Masukkan nama Anda", "autocomplete": "name"}),
    )
    email = forms.EmailField(
        label="Alamat Email", max_length=254,
        error_messages={
            "required": "Email wajib diisi.",
            "invalid": "Alamat email tidak valid.",
            "max_length": "Alamat email maksimal 254 karakter.",
        },
        widget=forms.EmailInput(attrs={"placeholder": "nama@email.com", "autocomplete": "email"}),
    )


class ReferenceColorForm(forms.ModelForm):
    class Meta:
        model = ReferenceColor
        fields = ("name", "hex_code")
        labels = {"name": "Nama warna", "hex_code": "Kode HEX"}
        widgets = {
            "name": forms.TextInput(attrs={"maxlength": 40}),
            "hex_code": forms.TextInput(attrs={"maxlength": 7, "placeholder": "#B55F42"}),
        }

    def clean_hex_code(self):
        return self.cleaned_data["hex_code"].upper()


class FashionRecommendationForm(forms.ModelForm):
    class Meta:
        model = FashionRecommendation
        fields = ("title", "description")
        labels = {"title": "Judul rekomendasi", "description": "Deskripsi"}
        widgets = {
            "title": forms.TextInput(attrs={"maxlength": 60}),
            "description": forms.Textarea(attrs={"rows": 3, "maxlength": 300}),
        }
