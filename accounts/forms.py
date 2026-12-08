from django import forms
from django.contrib.auth.forms import UserCreationForm

from core.forms import BootstrapFormMixin

from .models import User

MAX_AVATAR_SIZE = 2 * 1024 * 1024  # 2 MB


def validate_avatar(avatar):
    if avatar and hasattr(avatar, "size") and avatar.size > MAX_AVATAR_SIZE:
        raise forms.ValidationError("A imagem deve ter no máximo 2 MB.")
    return avatar


def clean_unique_email(form):
    """Salva o e-mail em minusculo e nao deixa repetir.

    Sem isso dava pra criar Ana@x.com e ana@x.com como contas diferentes.
    Na edicao do perfil o proprio usuario fica de fora da busca.
    """
    email = form.cleaned_data.get("email", "").strip().lower()
    outros = User.objects.filter(email__iexact=email)
    if form.instance.pk:
        outros = outros.exclude(pk=form.instance.pk)
    if outros.exists():
        raise forms.ValidationError("Já existe uma conta com esse e-mail.")
    return email


class RegisterForm(BootstrapFormMixin, UserCreationForm):
    class Meta:
        model = User
        fields = ["full_name", "username", "email", "avatar", "bio"]
        widgets = {"bio": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # os textos padrao do Django sao enormes, aqui fica so o resumo
        self.fields["username"].help_text = "Letras, números e @ . + - _"
        self.fields["password1"].help_text = "Pelo menos 8 caracteres e não pode ser só números."
        self.fields["password2"].help_text = ""

    def clean_email(self):
        return clean_unique_email(self)

    def clean_avatar(self):
        return validate_avatar(self.cleaned_data.get("avatar"))


class ProfileForm(BootstrapFormMixin, forms.ModelForm):
    remover_avatar = forms.BooleanField(label="Remover a foto atual", required=False)

    class Meta:
        model = User
        fields = ["full_name", "email", "avatar", "bio"]
        widgets = {
            "bio": forms.Textarea(attrs={"rows": 4}),
            # FileInput simples: o "limpar" do Django vira o checkbox remover_avatar
            "avatar": forms.FileInput(attrs={"accept": "image/*", "data-avatar-input": ""}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # guarda o arquivo de antes pra apagar do disco se ele for trocado
        self.avatar_antigo = self.instance.avatar.name if self.instance.avatar else ""
        self.fields["avatar"].help_text = "JPG ou PNG de até 2 MB."

    def clean_avatar(self):
        return validate_avatar(self.cleaned_data.get("avatar"))

    def clean_email(self):
        return clean_unique_email(self)

    def save(self, commit=True):
        if self.cleaned_data.get("remover_avatar") and "avatar" not in self.changed_data:
            self.instance.avatar = None
        user = super().save(commit=commit)
        if commit:
            avatar_novo = user.avatar.name if user.avatar else ""
            if self.avatar_antigo and self.avatar_antigo != avatar_novo:
                # sem isso a foto antiga ficava sobrando em media/avatars/
                User._meta.get_field("avatar").storage.delete(self.avatar_antigo)
        return user
