"""Formulários. A conversão do que é digitado fica em ``dominio`` (RN-11)."""

import uuid

from django import forms
from django.contrib.auth.password_validation import validate_password
from django.utils import timezone

from . import dominio
from .models import Servico


def _campo_texto(rotulo, exemplo='', numerico=True, **kwargs):
    """Campo de texto livre: aceita vírgula ("12,5"), que o <input type=number> recusa."""
    attrs = {'placeholder': exemplo, 'autocomplete': 'off'}
    if numerico:
        attrs['inputmode'] = 'decimal'  # abre o teclado numérico no celular
    return forms.CharField(label=rotulo, widget=forms.TextInput(attrs=attrs), **kwargs)


def _ler(campo, funcao, valor, **kwargs):
    try:
        return funcao(valor, **kwargs)
    except dominio.ValorInvalido as erro:
        raise forms.ValidationError(str(erro), code=campo)


class ServicoForm(forms.Form):
    como_orcamento = forms.BooleanField(label='Cadastrar como orçamento', required=False)
    cliente = forms.CharField(
        label='Cliente', min_length=2, max_length=100,
        error_messages={'required': 'Informe o nome do cliente.',
                        'min_length': 'O nome precisa ter pelo menos 2 letras.'},
        widget=forms.TextInput(attrs={'list': 'clientes', 'autocomplete': 'off'}),
    )
    telefone = forms.CharField(label='Telefone (opcional)', max_length=20, required=False,
                               widget=forms.TextInput(attrs={'inputmode': 'tel'}))
    descricao = forms.CharField(
        label='O que foi feito', max_length=500,
        error_messages={'required': 'Descreva o serviço.'},
        widget=forms.Textarea(attrs={'rows': 2}),
    )
    data = forms.DateField(label='Data', initial=timezone.localdate,
                           widget=forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'))
    local = forms.ChoiceField(label='Local', choices=Servico.Local.choices, initial=Servico.Local.OFICINA,
                              widget=forms.RadioSelect)
    observacoes = forms.CharField(label='Observações (opcional)', required=False,
                                  widget=forms.Textarea(attrs={'rows': 2}))
    versao = forms.IntegerField(widget=forms.HiddenInput, required=False)

    def clean_cliente(self):
        return ' '.join(self.cleaned_data['cliente'].split())


class _LancamentoForm(forms.Form):
    # Uma chave nova a cada formulário aberto; o reenvio da mesma chave é ignorado (Seção 10.2).
    chave = forms.UUIDField(widget=forms.HiddenInput, required=False)
    tipo = ''  # prefixo dos ids no HTML: os três formulários ficam na mesma página

    def __init__(self, *args, **kwargs):
        kwargs.setdefault('auto_id', f'{self.tipo}_%s')
        super().__init__(*args, **kwargs)
        if not self.is_bound:
            self.initial.setdefault('chave', uuid.uuid4())


class MaterialForm(_LancamentoForm):
    tipo = 'material'
    descricao = forms.CharField(label='Material', max_length=200,
                                error_messages={'required': 'Informe o material.'},
                                widget=forms.TextInput(attrs={'placeholder': 'Ex.: fio 2,5 mm'}))
    quantidade = _campo_texto('Quantidade', '1', initial='1')
    valor_unitario = _campo_texto('Valor unitário (R$)', '15,50')

    def clean_quantidade(self):
        return _ler('quantidade', dominio.ler_quantidade, self.cleaned_data['quantidade'])

    def clean_valor_unitario(self):
        # Zero é permitido: material fornecido pelo próprio cliente (RN-02).
        return _ler('valor_unitario', dominio.ler_dinheiro, self.cleaned_data['valor_unitario'])


class DeslocamentoForm(_LancamentoForm):
    tipo = 'deslocamento'
    data = forms.DateField(label='Data da visita', initial=timezone.localdate,
                           widget=forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'))
    km = _campo_texto('Km rodados (ida + volta)', '25')

    def clean_km(self):
        return _ler('km', dominio.ler_km, self.cleaned_data['km'])


class TempoForm(_LancamentoForm):
    tipo = 'tempo'
    tempo = _campo_texto('Tempo trabalhado', '2h30', numerico=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.opcoes_tempo = []  # preenchido quando o número vem sem unidade

    def clean_tempo(self):
        try:
            return dominio.ler_tempo(self.cleaned_data['tempo'])
        except dominio.TempoAmbiguo as ambiguo:
            self.opcoes_tempo = ambiguo.opcoes
            raise forms.ValidationError(str(ambiguo), code='ambiguo')
        except dominio.ValorInvalido as erro:
            raise forms.ValidationError(str(erro))


class PrecoForm(forms.Form):
    preco = _campo_texto('Preço cobrado (R$)', '350,00')

    def clean_preco(self):
        return _ler('preco', dominio.ler_dinheiro, self.cleaned_data['preco'])


class MotivoCancelamentoForm(forms.Form):
    motivo = forms.CharField(
        label='Motivo do cancelamento', max_length=500,
        widget=forms.Textarea(attrs={'rows': 2}),
        error_messages={'required': 'Informe o motivo do cancelamento.'},
    )

    def clean_motivo(self):
        motivo = ' '.join(self.cleaned_data['motivo'].split())
        if not motivo:
            raise forms.ValidationError('Informe o motivo do cancelamento.')
        return motivo


class ConfiguracaoForm(forms.Form):
    valor_km = _campo_texto('Valor por km (R$)', '1,20')
    valor_hora = _campo_texto('Valor da hora (R$)', '60,00')

    def clean_valor_km(self):
        return _ler('valor_km', dominio.ler_dinheiro, self.cleaned_data['valor_km'], permitir_zero=False)

    def clean_valor_hora(self):
        return _ler('valor_hora', dominio.ler_dinheiro, self.cleaned_data['valor_hora'], permitir_zero=False)


class RecebimentoForm(forms.Form):
    valor = _campo_texto('Valor recebido (R$)', '100,00')
    data = forms.DateField(label='Data', initial=timezone.localdate, widget=forms.DateInput(attrs={'type': 'date'}))
    observacao = forms.CharField(label='Observação (opcional)', max_length=200, required=False)
    def clean_valor(self):
        return _ler('valor', dominio.ler_dinheiro, self.cleaned_data['valor'], permitir_zero=False)


class FiltroServicosForm(forms.Form):
    busca = forms.CharField(required=False, label='Cliente')
    data_inicio = forms.DateField(required=False, label='De', widget=forms.DateInput(attrs={'type': 'date'}))
    data_fim = forms.DateField(required=False, label='Até', widget=forms.DateInput(attrs={'type': 'date'}))
    situacao = forms.ChoiceField(required=False, label='Situação', choices=[('', 'Todas')] + list(Servico.Situacao.choices))

    def clean(self):
        dados = super().clean()
        if dados.get('data_inicio') and dados.get('data_fim') and dados['data_inicio'] > dados['data_fim']:
            raise forms.ValidationError('A data inicial deve ser anterior à data final.')
        return dados


class SolicitarCodigoForm(forms.Form):
    email = forms.EmailField(label='E-mail cadastrado', widget=forms.EmailInput(attrs={'autocomplete': 'email'}))


class RedefinirSenhaCodigoForm(forms.Form):
    email = forms.EmailField(label='E-mail cadastrado', widget=forms.EmailInput(attrs={'autocomplete': 'email'}))
    codigo = forms.CharField(label='Código de verificação', min_length=6, max_length=6,
                             widget=forms.TextInput(attrs={'inputmode': 'numeric', 'autocomplete': 'one-time-code'}))
    nova_senha1 = forms.CharField(label='Nova senha', widget=forms.PasswordInput(attrs={'autocomplete': 'new-password'}))
    nova_senha2 = forms.CharField(label='Confirme a nova senha', widget=forms.PasswordInput(attrs={'autocomplete': 'new-password'}))

    def __init__(self, *args, user=None, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean(self):
        dados = super().clean()
        senha = dados.get('nova_senha1')
        confirmacao = dados.get('nova_senha2')
        if senha and confirmacao and senha != confirmacao:
            self.add_error('nova_senha2', 'As senhas não coincidem.')
        elif senha and self.user:
            try:
                validate_password(senha, self.user)
            except forms.ValidationError as erro:
                self.add_error('nova_senha1', erro)
        return dados


class DecisaoOrcamentoForm(forms.Form):
    decisao = forms.ChoiceField(choices=[('APROVADO','Aprovar orçamento'),('RECUSADO','Recusar orçamento')])


def centavos_para_texto(centavos):
    """1550 -> "15,50", para preencher formulários de edição."""
    if centavos is None:
        return ''
    return dominio.formatar_reais(centavos).replace('R$ ', '').replace('.', '')
