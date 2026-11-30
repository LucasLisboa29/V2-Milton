# Custos por Serviço

Sistema web (para celular) que soma materiais, deslocamento e horas de cada serviço do Divino e mostra quanto sobrou depois de cobrar.

Projeto da V2 de **Projeto e Desenvolvimento de Software** (2026/2), feito a partir da especificação do Grupo 2 (*Especificação de Software — Gestão de Custos por Serviço do Divino*, v1.0). Os códigos entre parênteses (RN-05, CT-08...) remetem a essa especificação.

> **Para a equipe:** o [Mapa do projeto](docs/MAPA_DO_PROJETO.md) explica onde está cada coisa, o que cada arquivo faz, onde está cada história e as perguntas que o professor pode fazer.

## Stack

- Python 3.12 + Django 5.2 (telas renderizadas no servidor, sem framework de front-end)
- SQLite em desenvolvimento
- Testes com o `unittest` do próprio Django

## Como rodar

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows  (Linux/macOS: source .venv/bin/activate)
pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser   # cria o usuário do Divino
python manage.py runserver
```

Abra http://localhost:8000 e entre com o usuário criado.

## Deploy Vercel (alternativo)

O disco da Vercel é apagado entre as requisições, então o banco precisa ser um **PostgreSQL externo** (o plano gratuito do [Neon](https://neon.tech) atende; dá para criar pela aba *Storage* da Vercel).

1. Em *Settings → Environment Variables* do projeto na Vercel, crie:
   - `DJANGO_SECRET_KEY`: um texto aleatório longo (gere com `python -c "import secrets; print(secrets.token_urlsafe(50))"`)
   - `DATABASE_URL`: a URL de conexão do PostgreSQL (`postgresql://...`). Se o banco foi criado pela aba *Storage*, ela já vem preenchida.
2. Rode as migrações e crie o usuário **do seu computador**, apontando para o banco de produção:
   ```bash
   set DATABASE_URL=postgresql://...      # Linux/macOS: export DATABASE_URL=...
   python manage.py migrate
   python manage.py createcachetable django_cache
   python manage.py collectstatic --noinput
   python manage.py createsuperuser
   ```
3. Faça *Redeploy* na Vercel.

Na Vercel, o `DEBUG` fica desligado por padrão. Sem `DJANGO_SECRET_KEY` ou sem `DATABASE_URL`, o site não sobe e o log mostra qual variável falta.

## Homologação (Render)

O arquivo `render.yaml` descreve uma aplicação web Python e um PostgreSQL separados para homologação. Para preparar o ambiente:

1. Envie este repositório ao provedor Git conectado ao Render e crie um **Blueprint** apontando para ele; confira o plano/custo do PostgreSQL antes de confirmar.
2. Configure `EMAIL_HOST`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` e `DEFAULT_FROM_EMAIL` com credenciais SMTP. Sem SMTP, o site funciona, mas não envia códigos de recuperação.
3. Na implantação, o build instala `requirements.txt` e roda `collectstatic`; o pre-deploy roda `migrate` e cria a tabela de cache compartilhada; o processo web inicia com Gunicorn. `DJANGO_DEBUG=0`, chave gerada, hosts/origens confiáveis e conexão PostgreSQL vêm do blueprint.
4. Crie o usuário de homologação com `python manage.py createsuperuser` usando um shell do serviço conectado ao banco de homologação. Cadastre o e-mail correto nessa conta para testar recuperação.
5. Confira os logs de build/pre-deploy e abra o endereço HTTPS informado pelo Render. Não use dados reais de clientes em homologação.

O blueprint não publica o sistema por esta alteração; a criação do ambiente e os custos dependem da conta e ficam para a equipe confirmar no provedor.

## Testes

```bash
python manage.py test
```

São 58 testes, incluindo os casos de aceitação da especificação (CT-01 a CT-20 e CT-31) e os fluxos novos de Sprint 2.

## Organização do código

| Arquivo | O que faz |
|---|---|
| `servicos/dominio.py` | **Núcleo do sistema.** Fórmulas de custo e resultado, arredondamento, leitura de "2h30" / "12,5" / "R$ 15,50". Não depende do Django. |
| `servicos/models.py` | Tabelas: configuração, cliente, serviço e os três lançamentos (material, deslocamento, tempo). |
| `servicos/forms.py` | Validação do que é digitado (usa as funções de `dominio`). |
| `servicos/views.py` | Telas: lista, cadastro, detalhe com resumo, lançamentos, preço, configuração e login. |
| `servicos/middleware.py` | Bloqueia todas as telas sem login. |
| `servicos/templates/` e `static/` | HTML e CSS, pensados primeiro para celular. |
| `servicos/tests/` | `test_dominio.py` testa só as contas; `test_telas.py` testa telas + banco. |

## Decisões importantes

- **Dinheiro em centavos inteiros** (P-01). R$ 1,20 é guardado como `120`. Quantidade e km usam `Decimal`, nunca `float`.
- **Arredondamento uma vez por lançamento**, meia unidade para cima (RN-13). Os totais somam centavos já arredondados.
- **Cópia de valores** (RN-05): cada deslocamento guarda o valor do km do dia e cada tempo guarda o valor da hora do dia. Mudar a configuração não altera serviços antigos.
- **Nada de total gravado no banco** (RN-12): o resumo é sempre recalculado no servidor a partir dos lançamentos.
- **Sem lançamento duplicado** (RNF-04): cada formulário leva uma chave única (`chave_idempotencia`). Se o mesmo envio chegar duas vezes, só o primeiro é gravado.
- **Versão do serviço** (UC08): a edição confere a versão para não sobrescrever uma alteração feita em outra aba.

## Sprint 1 — o que está pronto

Meta: *"O Divino lança um serviço completo e vê o resultado."*

- [x] US-01 Login (com bloqueio após 5 tentativas) e configuração do valor por km e da hora
- [x] US-02 Cadastrar serviço (cliente reaproveitado e sugerido ao digitar)
- [x] US-03 Lançar materiais
- [x] US-04 Lançar deslocamento (só em serviço externo)
- [x] US-05 Lançar horas ("2h30", "2:30", "150 min"; "230" pergunta o que se quis dizer)
- [x] US-06 Resumo com custo total, resultado, prejuízo em destaque e pendências
- [x] US-07 Editar serviço e lançamentos (mudança externo → oficina com aviso)
- [x] Busca pelo nome do cliente (adiantada do Sprint 2)

## Sprint 2

- [x] US-09 Situação do serviço: concluir, reabrir, cancelar (com motivo) e histórico de eventos
- [x] US-10 Recebimentos e lista "a receber"
- [x] US-11 Orçamento (aprovar / recusar)
- [x] US-12 Painel do mês
- [x] US-07 Excluir serviço sem recebimentos
- [x] US-08 Filtros por período e situação
- [x] RF-03 Recuperação de acesso por código
- [x] Preparação do deploy em homologação (Render; publicação manual)

## Roteiro da demonstração (Review 1)

1. Entrar e abrir **+ Novo serviço**: cliente "João Pereira", local **Externo**.
2. **+ Material**: 2 × 15,50 e 1 × 42,00 → materiais R$ 73,00.
3. **+ Km**: 25 → R$ 30,00 (aparece "25 km × R$ 1,20 = R$ 30,00").
4. **+ Horas**: 1h30 e depois 0h45 → R$ 135,00.
5. Preço cobrado 350,00 → custo R$ 238,00 e **resultado R$ 112,00**.
6. Em **Valores**, mudar a hora para 70,00 e voltar ao serviço: o resultado continua R$ 112,00.

## Testar US-09 — situação do serviço

1. Entre no sistema e abra um serviço **Em andamento**.
2. Toque em **Concluir serviço**. A situação muda para **Concluído** e o histórico registra a mudança, data e usuário.
3. Toque em **Reabrir serviço**. A situação volta para **Em andamento** e uma nova linha aparece no histórico.
4. Abra **Cancelar serviço**, informe um motivo e confirme. A situação muda para **Cancelado**; o motivo aparece no histórico e os lançamentos ficam bloqueados.
5. Tente cancelar sem motivo: o formulário mostra uma validação e o estado não muda.

Regras: serviços em andamento podem ser concluídos ou cancelados; concluídos podem ser reabertos ou cancelados; cancelados não podem ser reabertos. Cada transição é enviada por POST e registrada no histórico.

## Testar US-10 — recebimentos e lista “A receber”

1. Rode `python manage.py migrate` e `python manage.py runserver`, entre no sistema e abra um serviço.
2. No detalhe, salve um **Preço cobrado** maior que zero, por exemplo, R$ 100,00.
3. Registre um recebimento parcial, como R$ 40,00. Ele aparece no histórico e o saldo em aberto fica em R$ 60,00.
4. Abra **A receber** na barra superior e confira o serviço e seu saldo.
5. Registre os R$ 60,00 restantes. O serviço passa para **Recebido** e deixa a lista **A receber**.
6. Tente registrar um valor acima do saldo: o sistema recusa e não grava o recebimento.

**Novidades:** cada recebimento guarda valor, data e observação; o detalhe mostra o histórico e calcula o saldo com base nos recebimentos registrados.

**Limitações:** o serviço precisa ter preço maior que zero para entrar em **A receber**. A lista mostra somente serviços com saldo positivo, não um histórico geral de pagamentos. Nesta versão, recebimentos não podem ser editados ou removidos pela interface.

## Testar US-11 — orçamento

1. Na tela **Novo serviço**, marque **Cadastrar como orçamento** e salve. O serviço deve aparecer como **Orçamento pendente**.
2. Abra o serviço e escolha **Aprovar orçamento**. Ele passa para **Em andamento**, e a decisão aparece como aprovada.
3. Crie outro orçamento e escolha **Recusar orçamento**. Ele fica como **Orçamento recusado**.
4. Depois da decisão, os botões de aprovar e recusar não aparecem mais; uma tentativa repetida também é recusada.

**Novidades:** é possível iniciar um serviço como orçamento e registrar a decisão do cliente. Aprovar inicia o serviço; recusar marca o orçamento como recusado sem cancelar o serviço.

**Limitações:** não há campos próprios para validade ou observações do orçamento, nem envio da proposta ao cliente. A decisão não pode ser revertida pela interface; para uma nova proposta, cadastre outro orçamento.

## Testar US-12 — painel do mês

Abra **Painel do mês** pela barra superior. O painel resume serviços pela data do serviço e mostra valores cobrados, custos, resultado e recebimentos ocorridos no mês. Use **Anterior** e **Próximo** para navegar entre meses; também é possível abrir `?ano=2026&mes=11` diretamente.

Serviços cancelados não entram nos totais. Recebimentos são somados pelo mês em que foram registrados, enquanto faturamento, custos e resultado consideram serviços pela data do serviço. Valores de resultado só incluem custos variáveis cadastrados no sistema.
