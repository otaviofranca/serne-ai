from django import forms
from django.contrib.auth.forms import UserCreationForm

from core.forms import BootstrapFormMixin

from .models import User

MAX_AVATAR_SIZE = 2 * 1024 * 1024  # 2 MB


def validate_avatar(avatar):
    if avatar and hasattr(avatar, "size") and avatar.size > MAX_AVATAR_SIZE:
        raise forms.ValidationError("A imagem deve ter no máximo 2 MB.")
    return avatar


class RegisterForm(BootstrapFormMixin, UserCreationForm):
    class Meta:
        model = User
        fields = ["full_name", "username", "email", "avatar", "bio"]
        widgets = {"bio": forms.Textarea(attrs={"rows": 3})}

    def clean_avatar(self):
        return validate_avatar(self.cleaned_data.get("avatar"))


class ProfileForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = User
        fields = ["full_name", "email", "avatar", "bio"]
        widgets = {"bio": forms.Textarea(attrs={"rows": 3})}

    def clean_avatar(self):
        return validate_avatar(self.cleaned_data.get("avatar"))
