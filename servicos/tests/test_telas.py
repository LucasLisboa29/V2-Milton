"""Testes de integração: telas, banco e regras que dependem de persistência."""

import uuid
import re

from django.contrib.auth.models import User
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse

from servicos.models import Cliente, Configuracao, EventoServico, Recebimento, Servico, Tempo


class Base(TestCase):
    def setUp(self):
        self.usuario = User.objects.create_user('divino', password='senha-de-teste-123')
        self.client.force_login(self.usuario)

    def criar_servico(self, local='EXTERNO', cliente='João Pereira'):
        resposta = self.client.post(reverse('servicos:novo'), {
            'cliente': cliente, 'descricao': 'Troca de alternador', 'data': '2026-10-20', 'local': local,
        })
        self.assertEqual(resposta.status_code, 302)
        return Servico.objects.latest('id')

    def lancar(self, servico, tipo, **dados):
        dados.setdefault('chave', str(uuid.uuid4()))
        return self.client.post(reverse('servicos:adicionar', args=[servico.pk, tipo]), dados)


class AcessoTest(TestCase):
    def test_ct20_sem_login_redireciona(self):
        for rota in [reverse('servicos:lista'), reverse('servicos:novo'), reverse('servicos:configuracao')]:
            with self.subTest(rota=rota):
                resposta = self.client.get(rota)
                self.assertEqual(resposta.status_code, 302)
                self.assertTrue(resposta['Location'].startswith(reverse('login')))

    def test_login_bloqueia_depois_de_5_falhas(self):
        User.objects.create_user('divino', password='senha-de-teste-123')
        for _ in range(5):
            self.client.post(reverse('login'), {'username': 'divino', 'password': 'errada'})
        resposta = self.client.post(reverse('login'), {'username': 'divino', 'password': 'senha-de-teste-123'})
        self.assertEqual(resposta.status_code, 429)

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_recuperacao_por_codigo_altera_senha_e_codigo_so_pode_ser_usado_uma_vez(self):
        usuario = User.objects.create_user('recuperacao', email='divino@example.com', password='senha-antiga-123')
        self.client.post(reverse('servicos:recuperar_senha'), {'email': usuario.email})
        self.assertEqual(len(mail.outbox), 1)
        codigo = re.search(r'\b(\d{6})\b', mail.outbox[0].body).group(1)
        url = reverse('servicos:redefinir_senha')
        resposta = self.client.post(url, {'email': usuario.email, 'codigo': codigo,
                                          'nova_senha1': 'Senha-nova-234!', 'nova_senha2': 'Senha-nova-234!'})
        self.assertRedirects(resposta, reverse('login'))
        usuario.refresh_from_db()
        self.assertTrue(usuario.check_password('Senha-nova-234!'))
        resposta = self.client.post(url, {'email': usuario.email, 'codigo': codigo,
                                          'nova_senha1': 'Outra-senha-345!', 'nova_senha2': 'Outra-senha-345!'})
        usuario.refresh_from_db()
        self.assertTrue(usuario.check_password('Senha-nova-234!'))

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_recuperacao_nao_revela_se_email_existe(self):
        User.objects.create_user('recuperacao', email='divino@example.com', password='senha-antiga-123')
        existentes = self.client.post(reverse('servicos:recuperar_senha'), {'email': 'divino@example.com'}, follow=True)
        inexistentes = self.client.post(reverse('servicos:recuperar_senha'), {'email': 'ausente@example.com'}, follow=True)
        self.assertContains(existentes, 'Se o e-mail estiver cadastrado')
        self.assertContains(inexistentes, 'Se o e-mail estiver cadastrado')
        self.assertEqual(len(mail.outbox), 1)


class ServicoTest(Base):
    def test_exclusao_permitida_sem_recebimentos_e_rejeitada_com_recebimentos(self):
        servico = self.criar_servico(local='OFICINA')
        url = reverse('servicos:excluir', args=[servico.pk])
        self.assertEqual(self.client.get(url).status_code, 405)
        resposta = self.client.post(url)
        self.assertRedirects(resposta, reverse('servicos:lista'))
        self.assertFalse(Servico.objects.filter(pk=servico.pk).exists())

        protegido = self.criar_servico(local='OFICINA', cliente='Cliente com pagamento')
        Recebimento.objects.create(servico=protegido, valor_centavos=100, data='2026-10-20')
        resposta = self.client.post(reverse('servicos:excluir', args=[protegido.pk]))
        self.assertRedirects(resposta, reverse('servicos:lista'))
        self.assertTrue(Servico.objects.filter(pk=protegido.pk).exists())

    def test_criar_servico_como_orcamento_pendente(self):
        self.client.post(reverse('servicos:novo'), {'cliente':'Cliente Orçamento','descricao':'Reparo','data':'2026-10-20','local':'OFICINA','como_orcamento':'on'})
        servico = Servico.objects.latest('id')
        self.assertEqual(servico.situacao, Servico.Situacao.ORCAMENTO)
        self.assertEqual(servico.situacao_orcamento, Servico.Orcamento.PENDENTE)

    def test_aprovar_orcamento_inicia_servico(self):
        servico = self.criar_servico(local='OFICINA')
        servico.situacao = Servico.Situacao.ORCAMENTO
        servico.situacao_orcamento = Servico.Orcamento.PENDENTE
        servico.save()
        resposta = self.client.post(reverse('servicos:decidir_orcamento', args=[servico.pk]), {'decisao':'APROVADO'})
        self.assertEqual(resposta.status_code, 302)
        servico.refresh_from_db()
        self.assertEqual(servico.situacao, Servico.Situacao.EM_ANDAMENTO)
        self.assertEqual(servico.situacao_orcamento, Servico.Orcamento.APROVADO)

    def test_recusar_orcamento_nao_cancela_servico_e_decisao_nao_repete(self):
        servico = self.criar_servico(local='OFICINA')
        servico.situacao = Servico.Situacao.ORCAMENTO
        servico.situacao_orcamento = Servico.Orcamento.PENDENTE
        servico.save()
        url = reverse('servicos:decidir_orcamento', args=[servico.pk])
        self.client.post(url, {'decisao':'RECUSADO'})
        servico.refresh_from_db()
        self.assertEqual(servico.situacao, Servico.Situacao.ORCAMENTO)
        self.assertEqual(servico.situacao_orcamento, Servico.Orcamento.RECUSADO)
        self.client.post(url, {'decisao':'APROVADO'})
        servico.refresh_from_db()
        self.assertEqual(servico.situacao_orcamento, Servico.Orcamento.RECUSADO)

    def test_ct01_sem_cliente_nao_salva(self):
        resposta = self.client.post(reverse('servicos:novo'), {
            'cliente': '', 'descricao': 'x', 'data': '2026-10-20', 'local': 'OFICINA'})
        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, 'Informe o nome do cliente.')
        self.assertFalse(Servico.objects.exists())

    def test_cliente_reaproveitado_sem_diferenciar_acento(self):
        self.criar_servico(cliente='João Pereira')
        self.criar_servico(cliente='joao  pereira')
        self.assertEqual(Cliente.objects.count(), 1)

    def test_ct31_busca_sem_acento(self):
        self.criar_servico(cliente='João Pereira')
        self.criar_servico(cliente='Maria Souza')
        resposta = self.client.get(reverse('servicos:lista'), {'busca': 'joao'})
        self.assertContains(resposta, 'João Pereira')
        self.assertNotContains(resposta, 'Maria Souza')

    def test_filtros_por_data_situacao_e_cliente_sao_combinaveis_e_limpaveis(self):
        servico = self.criar_servico(cliente='João filtrado')
        servico.data = '2026-10-20'
        servico.situacao = Servico.Situacao.CONCLUIDO
        servico.save(update_fields=['data', 'situacao'])
        self.criar_servico(cliente='João fora do período')
        resposta = self.client.get(reverse('servicos:lista'), {
            'busca': 'joao', 'data_inicio': '2026-10-01', 'data_fim': '2026-10-31',
            'situacao': Servico.Situacao.CONCLUIDO,
        })
        self.assertEqual(len(resposta.context['linhas']), 1)
        self.assertEqual(resposta.context['linhas'][0][0].pk, servico.pk)
        limpa = self.client.get(reverse('servicos:lista'))
        self.assertEqual(len(limpa.context['linhas']), 2)

    def test_edicao_com_versao_desatualizada_e_recusada(self):
        servico = self.criar_servico()
        dados = {'cliente': 'João Pereira', 'descricao': 'Novo texto', 'data': '2026-10-20',
                 'local': 'EXTERNO', 'versao': servico.versao}
        self.lancar(servico, 'tempo', tempo='1h')  # outra alteração incrementa a versão
        self.client.post(reverse('servicos:editar', args=[servico.pk]), dados)
        servico.refresh_from_db()
        self.assertEqual(servico.descricao, 'Troca de alternador')


class CicloCompletoTest(Base):
    """Roteiro da demonstração da Review 1 (Seção 14.3)."""

    def test_ct08_resultado_112_pela_tela(self):
        servico = self.criar_servico()
        self.lancar(servico, 'material', descricao='Escova', quantidade='2', valor_unitario='15,50')
        self.lancar(servico, 'material', descricao='Regulador', quantidade='1', valor_unitario='42,00')
        self.lancar(servico, 'deslocamento', data='2026-10-20', km='25')
        self.lancar(servico, 'tempo', tempo='1h30')
        self.lancar(servico, 'tempo', tempo='0h45')
        self.client.post(reverse('servicos:preco', args=[servico.pk]), {'preco': '350,00'})

        resposta = self.client.get(reverse('servicos:detalhe', args=[servico.pk]))
        self.assertContains(resposta, 'R$ 238,00')
        self.assertContains(resposta, 'Resultado do serviço: R$ 112,00')
        self.assertContains(resposta, '25 km × R$ 1,20 = R$ 30,00')
        self.assertContains(resposta, 'despesas fixas não entram')


class RecebimentosTest(Base):
    def setUp(self):
        super().setUp()
        self.servico = self.criar_servico(local='OFICINA')
        self.servico.preco_centavos = 10000
        self.servico.save(update_fields=['preco_centavos'])
        self.url = reverse('servicos:recebimento', args=[self.servico.pk])

    def test_recebimento_parcial_mantem_saldo_e_lista_a_receber(self):
        self.client.post(self.url, {'valor': '40,00', 'data': '2026-11-01'})
        self.servico.refresh_from_db()
        self.assertEqual(self.servico.recebimentos.get().valor_centavos, 4000)
        self.assertEqual(self.servico.situacao, Servico.Situacao.EM_ANDAMENTO)
        resposta = self.client.get(reverse('servicos:a_receber'))
        self.assertContains(resposta, 'R$ 60,00')

    def test_recebimento_total_marca_recebido_e_some_da_lista(self):
        self.client.post(self.url, {'valor': '100,00', 'data': '2026-11-01'})
        self.servico.refresh_from_db()
        self.assertEqual(self.servico.situacao, Servico.Situacao.RECEBIDO)
        self.assertEqual(self.servico.recebimentos.count(), 1)
        self.assertNotContains(self.client.get(reverse('servicos:a_receber')), self.servico.cliente.nome)

    def test_nao_aceita_valor_acima_do_saldo(self):
        self.client.post(self.url, {'valor': '100,01', 'data': '2026-11-01'})
        self.assertFalse(Recebimento.objects.filter(servico=self.servico).exists())
        self.servico.refresh_from_db()
        self.assertEqual(self.servico.situacao, Servico.Situacao.EM_ANDAMENTO)


class PainelMesTest(Base):
    def test_painel_mensal_soma_servicos_custos_resultado_e_recebimentos(self):
        servico = self.criar_servico(local='OFICINA', cliente='Cliente do painel')
        servico.data = '2026-10-15'
        servico.preco_centavos = 10000
        servico.save(update_fields=['data', 'preco_centavos'])
        self.lancar(servico, 'tempo', tempo='1h')  # custo de R$ 60,00
        self.client.post(reverse('servicos:recebimento', args=[servico.pk]), {
            'valor': '25,00', 'data': '2026-10-20',
        })

        cancelado = self.criar_servico(local='OFICINA', cliente='Cancelado no painel')
        cancelado.data = '2026-10-18'
        cancelado.preco_centavos = 5000
        cancelado.situacao = Servico.Situacao.CANCELADO
        cancelado.save(update_fields=['data', 'preco_centavos', 'situacao'])

        resposta = self.client.get(reverse('servicos:painel_mes'), {'ano': '2026', 'mes': '10'})
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.context['quantidade'], 1)
        self.assertEqual(resposta.context['faturado'], 10000)
        self.assertEqual(resposta.context['custos'], 6000)
        self.assertEqual(resposta.context['resultado'], 4000)
        self.assertEqual(resposta.context['recebido'], 2500)
        self.assertContains(resposta, 'Cliente do painel')
        self.assertNotContains(resposta, 'Cancelado no painel')
    def test_ct09_prejuizo_em_destaque(self):
        servico = self.criar_servico(local='OFICINA')
        self.lancar(servico, 'tempo', tempo='4h')
        self.client.post(reverse('servicos:preco', args=[servico.pk]), {'preco': '200'})
        resposta = self.client.get(reverse('servicos:detalhe', args=[servico.pk]))
        self.assertContains(resposta, 'Prejuízo: − R$ 40,00')

    def test_ct03_remover_material_recalcula(self):
        servico = self.criar_servico(local='OFICINA')
        self.lancar(servico, 'material', descricao='A', quantidade='2', valor_unitario='15,50')
        self.lancar(servico, 'material', descricao='B', quantidade='1', valor_unitario='42,00')
        caro = servico.materiais.get(descricao='B')
        self.client.post(reverse('servicos:remover', args=[servico.pk, 'material', caro.pk]))
        self.assertEqual(servico.resumo().materiais, 3100)


class CopiaDeValoresTest(Base):
    def test_ct12_e_ct13_mudar_valor_da_hora_nao_altera_lancamentos_antigos(self):
        servico = self.criar_servico(local='OFICINA')
        self.lancar(servico, 'tempo', tempo='1h')

        self.client.post(reverse('servicos:configuracao'), {'valor_km': '1,20', 'valor_hora': '70,00'})
        self.assertEqual(Configuracao.atual().valor_hora_centavos, 7000)
        self.lancar(servico, 'tempo', tempo='1h')

        antigo, novo = servico.tempos.order_by('id')
        self.assertEqual(antigo.valor_hora_centavos, 6000)
        self.assertEqual(novo.valor_hora_centavos, 7000)

        # CT-13: editar os minutos do lançamento antigo mantém R$ 60,00.
        self.client.post(reverse('servicos:editar_lancamento', args=[servico.pk, 'tempo', antigo.pk]),
                         {'tempo': '2h'})
        antigo.refresh_from_db()
        self.assertEqual((antigo.minutos, antigo.valor_hora_centavos), (120, 6000))
        self.assertEqual(servico.resumo().mao_de_obra, 12000 + 7000)

    def test_configuracao_recusa_zero(self):
        resposta = self.client.post(reverse('servicos:configuracao'), {'valor_km': '0', 'valor_hora': '60'})
        self.assertContains(resposta, 'maior que zero')


class LancamentoTest(Base):
    def test_ct18_mesma_chave_duas_vezes_grava_um(self):
        servico = self.criar_servico(local='OFICINA')
        chave = str(uuid.uuid4())
        self.lancar(servico, 'tempo', tempo='1h', chave=chave)
        self.lancar(servico, 'tempo', tempo='1h', chave=chave)
        self.assertEqual(Tempo.objects.count(), 1)

    def test_ct17_tempo_ambiguo_oferece_opcoes(self):
        servico = self.criar_servico(local='OFICINA')
        resposta = self.lancar(servico, 'tempo', tempo='230')
        self.assertEqual(resposta.status_code, 422)
        self.assertContains(resposta, 'Você quis dizer 2h30 ou 230 min?', status_code=422)
        self.assertFalse(Tempo.objects.exists())

    def test_ct14_km_invalido_pela_tela(self):
        servico = self.criar_servico()
        for km in ['-10', 'abc', '0', '2500']:
            with self.subTest(km=km):
                self.assertEqual(self.lancar(servico, 'deslocamento', data='2026-10-20', km=km).status_code, 422)
        self.assertFalse(servico.deslocamentos.exists())

    def test_deslocamento_recusado_em_servico_de_oficina(self):
        servico = self.criar_servico(local='OFICINA')
        self.lancar(servico, 'deslocamento', data='2026-10-20', km='10')
        self.assertFalse(servico.deslocamentos.exists())

    def test_ct19_mudar_para_oficina_e_voltar(self):
        servico = self.criar_servico()
        self.lancar(servico, 'deslocamento', data='2026-10-20', km='25')
        servico.refresh_from_db()

        def mudar(local):
            servico.refresh_from_db()
            return self.client.post(reverse('servicos:editar', args=[servico.pk]), {
                'cliente': 'João Pereira', 'descricao': 'x', 'data': '2026-10-20',
                'local': local, 'versao': servico.versao}, follow=True)

        resposta = mudar('OFICINA')
        self.assertContains(resposta, 'Os km lançados deixam de contar')
        self.assertIsNone(Servico.objects.get(pk=servico.pk).resumo().deslocamento)

        mudar('EXTERNO')
        self.assertEqual(Servico.objects.get(pk=servico.pk).resumo().deslocamento, 3000)

    def test_cancelado_nao_aceita_lancamentos(self):
        servico = self.criar_servico(local='OFICINA')
        Servico.objects.filter(pk=servico.pk).update(situacao=Servico.Situacao.CANCELADO)
        self.lancar(servico, 'tempo', tempo='1h')
        self.assertFalse(Tempo.objects.exists())

    def test_lancamento_de_outro_servico_nao_e_editavel(self):
        a = self.criar_servico(local='OFICINA')
        b = self.criar_servico(local='OFICINA')
        self.lancar(a, 'tempo', tempo='1h')
        tempo = a.tempos.get()
        resposta = self.client.get(reverse('servicos:editar_lancamento', args=[b.pk, 'tempo', tempo.pk]))
        self.assertEqual(resposta.status_code, 404)


class SituacaoServicoTest(Base):
    def test_concluir_e_reabrir_registra_historico(self):
        servico = self.criar_servico(local='OFICINA')

        resposta = self.client.post(reverse('servicos:situacao', args=[servico.pk, 'concluir']))
        self.assertRedirects(resposta, reverse('servicos:detalhe', args=[servico.pk]))
        servico.refresh_from_db()
        self.assertEqual(servico.situacao, Servico.Situacao.CONCLUIDO)
        evento = servico.eventos.get()
        self.assertEqual(evento.situacao_anterior, Servico.Situacao.EM_ANDAMENTO)
        self.assertEqual(evento.situacao_nova, Servico.Situacao.CONCLUIDO)
        self.assertEqual(evento.usuario, self.usuario)

        self.client.post(reverse('servicos:situacao', args=[servico.pk, 'reabrir']))
        servico.refresh_from_db()
        self.assertEqual(servico.situacao, Servico.Situacao.EM_ANDAMENTO)
        self.assertEqual(servico.eventos.count(), 2)

    def test_cancelar_exige_motivo_e_registra_evento(self):
        servico = self.criar_servico(local='OFICINA')
        url = reverse('servicos:situacao', args=[servico.pk, 'cancelar'])

        resposta = self.client.post(url, {'motivo': '   '})
        self.assertEqual(resposta.status_code, 422)
        servico.refresh_from_db()
        self.assertEqual(servico.situacao, Servico.Situacao.EM_ANDAMENTO)
        self.assertFalse(servico.eventos.exists())

        self.client.post(url, {'motivo': ' Cliente desistiu '})
        servico.refresh_from_db()
        evento = servico.eventos.get()
        self.assertEqual(servico.situacao, Servico.Situacao.CANCELADO)
        self.assertEqual(evento.motivo, 'Cliente desistiu')
        self.assertEqual(evento.situacao_anterior, Servico.Situacao.EM_ANDAMENTO)

    def test_transicoes_invalidas_sao_recusadas(self):
        servico = self.criar_servico(local='OFICINA')

        resposta = self.client.post(reverse('servicos:situacao', args=[servico.pk, 'reabrir']))
        self.assertRedirects(resposta, reverse('servicos:detalhe', args=[servico.pk]))
        servico.refresh_from_db()
        self.assertEqual(servico.situacao, Servico.Situacao.EM_ANDAMENTO)
        self.assertFalse(servico.eventos.exists())

        self.client.post(reverse('servicos:situacao', args=[servico.pk, 'cancelar']), {'motivo': 'Encerrado'})
        resposta = self.client.post(reverse('servicos:situacao', args=[servico.pk, 'reabrir']))
        self.assertRedirects(resposta, reverse('servicos:detalhe', args=[servico.pk]))
        servico.refresh_from_db()
        self.assertEqual(servico.situacao, Servico.Situacao.CANCELADO)
        self.assertEqual(servico.eventos.count(), 1)
