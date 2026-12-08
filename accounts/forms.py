from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm

from . import protecao
from .models import Usuario


class CadastroForm(UserCreationForm):
    class Meta:
        model = Usuario
        fields = ('email', 'username')
        labels = {'username': 'Nome de usuário'}
        help_texts = {'username': 'Como você vai aparecer no TrackVault.'}

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if Usuario.objects.filter(email=email).exists():
            raise forms.ValidationError('Já existe uma conta com este e-mail.')
        return email


class LoginForm(AuthenticationForm):
    username = forms.EmailField(
        label='E-mail',
        widget=forms.EmailInput(attrs={'autofocus': True, 'autocomplete': 'email'}),
    )

    error_messages = {
        'invalid_login': 'E-mail ou senha incorretos.',
        'inactive': 'Esta conta está desativada.',
        'bloqueado': 'Muitas tentativas de login. Aguarde 15 minutos e tente novamente.',
    }

    def clean_username(self):
        return self.cleaned_data['username'].strip().lower()

    def clean(self):
        email = self.cleaned_data.get('username')
        if email and protecao.bloqueado(email):
            raise forms.ValidationError(self.error_messages['bloqueado'], code='bloqueado')
        try:
            dados = super().clean()
        except forms.ValidationError:
            if email:
                protecao.registrar_falha(email)
            raise
        protecao.limpar(email)
        return dados
