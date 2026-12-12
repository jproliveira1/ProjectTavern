# ProjectTavern

Site de Honkai: Star Rail para listar Endgames e manter clears registrados
(equipes, Cones de Luz e Relíquias).

(Desenvolvido inteiramente para fins de aprendizado)

## Como rodar (Windows)

```powershell
cd backend
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env      # depois edite o .env: senha do banco e SECRET_KEY
python -m scripts.create_tables
python -m scripts.seed          # personagens, cones de luz e relíquias
python -m scripts.download_icons  # imagens (frontend/assets/)
python -m scripts.seed_demo     # endgames de exemplo
python -m scripts.seed_rotations # rotações de endgame de 2027
python -m scripts.make_admin SEU_USUARIO  # depois de criar a conta no site
uvicorn app.main:app --reload
```

Abra http://localhost:8000. A própria API serve o site; ela fica em `/api`, e a documentação
interativa em http://localhost:8000/api/docs.

O jeito antigo, com o front aberto à parte (`cd frontend` e `python -m http.server 5500`, depois
http://localhost:5500), continua funcionando: nessa porta o site chama a API na 8000.

## Publicar de graça (Render + Neon)

O site inteiro (páginas e API) roda num único serviço gratuito do Render, e o banco fica no Neon,
também gratuito. O banco do Render não serve: no plano grátis ele é apagado depois de 30 dias.

Limites do plano grátis, bons para um projeto de teste:
- **Render:** o site "dorme" após 15 minutos sem visitas; a primeira visita depois disso leva
  cerca de 1 minuto para abrir. As outras são normais.
- **Neon:** 1 GB de dados (o site usa poucos MB) e um tempo de processamento mensal que um site
  pequeno não esgota. O banco também pausa quando ninguém usa e volta sozinho.

### 1. Código no GitHub

Crie um repositório (pode ser privado) em github.com e, na pasta `ProjectTavern/`:

```powershell
git init
git add .
git status          # confira: nenhum .env, venv/ ou backend/.cache/ na lista
git commit -m "Primeira versão do ProjectTavern"
git branch -M main
git remote add origin https://github.com/SEU_USUARIO/SEU_REPOSITORIO.git
git push -u origin main
```

### 2. Banco no Neon

1. Crie uma conta em neon.com e um projeto (região: a mais perto, ex.: São Paulo, se houver).
2. Em **Connect**, copie o endereço de conexão (começa com `postgresql://` e termina com
   `?sslmode=require`). Ele contém a senha: não cole em nenhum arquivo do projeto.
3. Copie o conteúdo do seu banco local para lá (personagens, cones, relíquias, endgames e
   inimigos; contas e clears não vão). Dentro de `backend/`, com o venv ativo:

```powershell
python -m scripts.copy_content "COLE_AQUI_O_ENDERECO_DO_NEON"
```

### 3. Site no Render

1. Crie uma conta em render.com e ligue ao seu GitHub.
2. **New > Blueprint**, escolha o repositório. O Render lê o `render.yaml` e pede o
   `DATABASE_URL`: cole o endereço do Neon. A `SECRET_KEY` é gerada pelo próprio Render.
3. Aguarde o deploy. O endereço fica algo como `https://projecttavern.onrender.com`.

### 4. Sua conta de admin

Crie a conta pelo site publicado e torne-a admin rodando o script no seu computador, apontando
para o banco do Neon só nesse terminal:

```powershell
$env:DATABASE_URL = "COLE_AQUI_O_ENDERECO_DO_NEON"
python -m scripts.make_admin SEU_USUARIO
Remove-Item Env:DATABASE_URL    # volta a usar o banco local do .env
```

Os outros scripts (`seed_rotations`, `import_enemies --atualizar`) funcionam do mesmo jeito.

### Atualizar o site depois

Faça as mudanças, teste local, e `git add .`, `git commit -m "..."`, `git push`. O Render
publica sozinho a cada push. Se a mudança precisar de um script de migração (`migrate_00X`),
rode-o contra o Neon como no passo 4.

### O que muda entre local e publicado

As configurações ficam no `render.yaml` (e o `.env.example` lista todas): `PRODUCTION=true`
liga o HSTS e desliga o `/api/docs`; o site e a API ficam no mesmo endereço, então não há CORS.
Em qualquer ambiente o site manda cabeçalhos de segurança (Content-Security-Policy e outros), e
as fontes ficam em `frontend/assets/fonts/`, sem chamar o Google.

## Imagens (ícones)

Personagens, cones de luz, relíquias, caminhos e elementos têm ícones. Eles não vêm no projeto:
um script baixa do StarRailRes, reduz para 96 px, converte para WebP (cerca de 2 MB no total) e
salva em `frontend/assets/`. Essa pasta vai junto no Git (o servidor precisa dela). Para baixar
de novo ou buscar ícones de personagens novos, dentro de `backend/`, com o venv ativo:

```powershell
pip install -r requirements.txt          # inclui o Pillow, que reduz as imagens
python -m scripts.migrate_002_icons      # só se o banco já existia antes dos ícones
python -m scripts.seed                   # grava no banco qual ícone é de quem
python -m scripts.download_icons         # baixa as imagens
```

Pode rodar de novo à vontade: o que já foi baixado é pulado (`--force` baixa tudo outra vez).
Sem as imagens o site continua funcionando; só aparece o texto. As imagens são de Honkai: Star Rail
(HoYoverse): confira os termos de uso antes de publicar o site.

## Atualizando um banco que já existe (Starward Mode)

Bancos criados antes do envio de clears precisam de uma atualização (nova coluna `clears.starward` e
terceira equipe permitida). Dentro de `backend/`, uma vez:

```powershell
python -m scripts.migrate_001_starward
```

Pode rodar mais de uma vez sem problema. Bancos novos (`scripts.create_tables`) já nascem atualizados.

## Pontuação e rotações de endgame

Cada clear guarda a pontuação de cada equipe (node) e as estrelas obtidas (0 a 3):

- **Memory of Chaos**: ciclos por equipe; menos é melhor.
- **Pure Fiction** e **Apocalyptic Shadow**: pontos por equipe; mais é melhor.

O total é a soma das equipes e define o ranking de cada endgame (em `clears.html`, botão "Ranking").
Os limites ficam em `backend/app/endgame_modes.py`.

Cada modo volta com uma rotação nova a cada 6 semanas. `python -m scripts.seed_rotations` cadastra as de 2027
(Memory of Chaos a partir de 11/01, Apocalyptic Shadow de 25/01, Pure Fiction de 08/02). Para outras, entre com uma
conta admin e use a página **Admin** (`admin.html`): ela gera rotações em série, cadastra endgames avulsos e edita
nomes e datas. Para dar ou tirar a permissão de admin:

```powershell
python -m scripts.make_admin SEU_USUARIO
python -m scripts.make_admin SEU_USUARIO --remover
```

Bancos criados antes desta mudança precisam de uma atualização, uma vez (pode repetir sem problema):

```powershell
python -m scripts.migrate_003_scoring
```

## Inimigos dos endgames

A página de cada endgame (`endgame.html?id=N`, aberta pela lista da página inicial) mostra os nodes (incluindo o
do Starward Mode), as ondas de inimigos com HP, velocidade, toughness, fraquezas e resistências, os efeitos do desafio e as opções de buff
(no Pure Fiction, valem para todos os nodes; no Apocalyptic Shadow, cada node tem as suas). Funciona para
Memory of Chaos, Pure Fiction e Apocalyptic Shadow.

Os dados vêm das tabelas do jogo publicadas em
[TurnBasedGameData](https://gitlab.com/Dimbreath/turnbasedgamedata), e as imagens dos inimigos de
static.nanoka.cc. Dentro de `backend/`:

```powershell
python -m scripts.migrate_004_enemies          # uma vez, em bancos que já existiam
python -m scripts.import_enemies --listar      # iterações de cada modo no jogo
python -m scripts.import_enemies               # para cada modo: a iteração mais recente no próximo endgame
                                               # daquele modo que ainda não começou e não tem inimigos
python -m scripts.import_enemies --modo pf     # só um modo: moc, pf ou as
python -m scripts.import_enemies --grupo 2028 --endgame 22   # escolhendo a iteração e o endgame
python -m scripts.import_enemies --atualizar   # baixa as tabelas de novo após um patch do jogo
```

HP, velocidade e toughness são calculados por estágio, como o jogo faz: valor base do inimigo x multiplicador
do nível do estágio x multiplicador de elite do estágio. A conta foi conferida com valores publicados do Memory of
Chaos 3.6.

Depois de um patch, o fluxo normal é `--atualizar` seguido do comando sem opções: cada iteração nova vai para
a próxima rotação do site. As tabelas ficam em cache em `backend/.cache/gamedata/` (cerca de 95 MB, fora do Git).

## Proteções contra abuso

- **Limite de tentativas por IP** (`backend/app/rate_limit.py`): login 10 por minuto e 50 por hora,
  cadastro 5 por hora, envio de clears 10 por hora e 30 por dia. Passou do limite, a API responde 429
  com o tempo de espera, e o site mostra a mensagem.
  - As contagens ficam na memória: reiniciar a API (ou salvar um arquivo com `--reload`) zera tudo.
    Útil se você mesmo travar testando.
  - Com vários processos (`--workers`), cada um conta separado. Atrás de um proxy (nginx, Cloudflare),
    rode o uvicorn com `--proxy-headers --forwarded-allow-ips=<IP do proxy>`; sem isso todos os
    visitantes aparecem com o IP do proxy e dividem o mesmo limite.
- **Números com limite**: ids, `offset` e pontuações acima do que o banco guarda dão 422, não erro 500.
- **Link do vídeo**: só YouTube, Bilibili e Twitch. Para mudar a lista, edite `VIDEO_HOSTS` em
  `backend/app/routes/clears.py` e em `frontend/js/common.js`.
- **Cadastro**: um e-mail já usado recebe uma mensagem genérica, sem confirmar que ele tem conta.

## Contas e moderação

- **Minha conta** (`account.html`, pelo nome de usuário no menu): trocar a senha (os outros aparelhos
  saem da conta na hora) e apagar a conta, com todos os clears dela, para sempre.
- **Moderação** (página Admin, seção Usuários): buscar contas e desativar ou reativar. Uma conta
  desativada sai de todas as sessões, não consegue entrar, e os clears dela somem das listas até ser
  reativada. Contas de admin não podem ser desativadas por ali: tire o admin antes com
  `python -m scripts.make_admin NOME --remover`.
- **Remover um clear** de qualquer pessoa: admins veem "Remover (moderação)" em cada clear da página Clears.
- **Ranking**: entra só o melhor clear de cada usuário (um no Starward e um no comum). A lista
  "Mais recentes" continua mostrando todos.

Banco que já existia: rode uma vez `python -m scripts.migrate_005_accounts`.

## Chave secreta do login

O login usa tokens JWT assinados com a `SECRET_KEY` do `backend/.env`. Gere uma chave e cole no `.env`:

```powershell
python -c "import secrets; print(secrets.token_hex(32))"
```

Nunca versione nem compartilhe essa chave. Se ela for trocada, todo mundo é deslogado.

## Banco de dados

```sql
CREATE USER tavern_user WITH PASSWORD 'uma_senha_forte';
CREATE DATABASE projecttavern OWNER tavern_user;
```

Créditos: dados de personagens, cones de luz e relíquias importados de [StarRailRes](https://github.com/Mar-7th/StarRailRes) (AGPL-3.0). Honkai: Star Rail pertence à HoYoverse. Este é um projeto de fãs, sem fins lucrativos.
