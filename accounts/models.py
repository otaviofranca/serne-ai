"""Modelo de usuário (RF-001).

Herda de AbstractUser, que já traz: username, password (com hash),
email, date_joined (data de criação automática), is_active etc.
"""
import uuid

from django.contrib.auth.models import AbstractUser
from django.db import models


def avatar_upload_path(instance, filename):
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else "jpg"
    return f"avatars/{uuid.uuid4().hex}.{ext}"


class User(AbstractUser):
    # Obrigatórios: username e password (herdados) + os dois abaixo
    full_name = models.CharField("nome completo", max_length=150)
    email = models.EmailField("e-mail", unique=True)

    # Opcionais
    avatar = models.ImageField("imagem de perfil", upload_to=avatar_upload_path, blank=True)
    bio = models.TextField("descrição", max_length=500, blank=True)

    REQUIRED_FIELDS = ["email", "full_name"]

    def __str__(self):
        return self.full_name or self.username
