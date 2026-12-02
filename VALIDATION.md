# Validação da base — 11/10/2026

## Executado e aprovado

- Toolchain Go 1.26.0 local temporário, arquivo conferido por SHA256 oficial: `aac1b08a0fb0c4e0a7c1555beb7b59180b05dfc5a3d62e40e9de90cd42f88235`.
- `go test -race ./...`: aprovado. Teste real runsc é opt-in e ficou skipped.
- `go vet -buildvcs=false ./...`: aprovado.
- `go build -buildvcs=false ./...`: aprovado.
- Compilação de sintaxe Python do harness e exemplo: aprovada.
- Smoke HTTP real de API compilada: criação, retry idempotente, tenant diferente recusado, cancelamento de pendente e purge.
- Fixture do exemplo XLSX: ordem de contas, valores, delta, percentual e base zero conferidos com openpyxl. Executado código confiável do exemplo com paths temporários; não executado Python de usuário fora de sandbox.
- Sintaxe YAML e separação de mounts/rede API/worker conferidas por parser. Isso não substitui `docker compose config` nem execução real.

O ambiente inicial não tinha Go. O compilador foi obtido apenas para este workspace; não foi instalado na máquina do usuário. `-buildvcs=false` foi necessário porque este workspace não tinha checkout Git válido durante a primeira compilação.

## Não executado

- Build de imagens Docker e resolução/instalação das dependências da imagem sandbox.
- `docker compose up` e validação do runtime gVisor.
- Isolamento real, limites cgroup, cancelamento/destruição de container e coleta tmpfs via Docker.
- OOM, fork bomb, falta de disco e testes de carga.
- Deploy na VPS/Dokploy.
- Integração ao Hubview, providers de IA ou R2.
- Extração/reconciliação de DRE em PDF real.

## Leitores das Rotinas — 01/12/2026 (branch `rotinas`)

- `sandbox/readers/`:
  - PDF de texto pelo `pdfplumber` com a posição das colunas;
  - Excel pelo `openpyxl`, OFX SGML ou XML e CSV em UTF-8 ou Windows-1252;
  - totais impressos, assinatura do layout, provas da soma e Markdown pelo MarkItDown 0.1.4.
- `pytest`: 60 testes aprovados, com Python 3.13 local num venv. Rodam só o código da biblioteca sobre arquivos
  fictícios gerados na hora, nunca um script de job.
- Cobertos: dois layouts de extrato em PDF (com quebra de página e histórico em duas linhas), OFX com ponto e com
  vírgula, CSV em Windows-1252, razão em Excel com título, total e débito/crédito em colunas. Um saldo impresso
  errado faz a prova falhar. Um layout trocado é recusado como "layout novo" antes da leitura.
- **Não executado:** build da imagem com os leitores (`sandbox/Dockerfile` e `requirements.txt` com o MarkItDown).
  Sem Docker nesta máquina. O MarkItDown traz o `magika` e o `onnxruntime`, que aumentam a imagem; medir no build.
- **Não testado ainda:** extratos reais de bancos (ficam na máquina do usuário, fora do repositório).

## Execuções simultâneas — 01/12/2026 (branch `rotinas`)

- `INFOEX_RUN_WORKERS` (1 a 4, padrão 1 no código e 2 no `.env.example`): o worker roda essa quantidade de
  execuções ao mesmo tempo, cada uma no seu sandbox (o nome do contêiner é o da execução). O `Claim` do Store
  continua atômico sob o `flock`.
- Testes compilados para Linux no Windows (`GOOS=linux go test -c`) e rodados no WSL Ubuntu 24.04: `worker`,
  `jobs`, `api` e `runner` aprovados, inclusive `TestSlotsRunJobsAtTheSameTime` (1 vaga: uma por vez; 2 vagas: as
  duas juntas). `go vet` (GOOS=linux) aprovado.
- **Não executado:** `go test -race` (precisa de cgo, e o WSL não tem Go) e `TestRunscIntegration` (o gVisor ainda
  não está instalado no WSL).

## gVisor no WSL — 02/12/2026 (branch `rotinas`)

- gVisor `release-20261123.2` instalado pelo repositório oficial no WSL Ubuntu 24.04 (Docker 28.5.1) e registrado
  como runtime `runsc` com `reload` do Docker. Num container `runsc`, o `uname -r` devolve `4.19.0-gvisor`; no
  `runc`, o kernel do WSL. Com `--network=none`, o container não alcança a internet.
- Imagem `infoex-run-sandbox:local` construída com os leitores e o MarkItDown: 548 MB.
- **Corrigido:** a coleta da `/workspace` usava `docker cp`, que não enxerga tmpfs: voltava vazia no `runc`, e no
  `runsc` a tmpfs existe só dentro do gVisor. A coleta agora empacota a `/workspace` dentro do sandbox
  (`docker exec … python3 -I -B -c`, `tarfile` sem recursão) e o pacote continua passando pelo `ExtractTar` (só
  arquivos planos, sem links, pastas nem dispositivos, dentro dos limites).
- `TestRunscIntegration` com runsc real: aprovado (execução, arquivo coletado, entrada somente leitura, sem rede,
  sem socket do Docker, tempo limite). Nenhum container `infoex.run.managed` ficou para trás.
- `api`, `jobs`, `runner` e `worker` (compilados para Linux) aprovados no WSL; `go vet` e `go build` com GOOS=linux.
- `docker compose up --build` no WSL (API e worker, `INFOEX_RUN_WORKERS=1`, fila em `~/infoex-run/data` com 0777 por
  não haver root): `healthz` 200, alcançado também pelo Windows. Ponta a ponta com o Hub (`TestRunViewEndToEnd` do
  Hub, branch `rotinas`): a conciliação de exemplo leu o extrato e o razão com os leitores no gVisor e devolveu 4
  provas, 4 rupturas, o Excel e a planilha do cliente em ~10 s.
- O WSL desliga sem sessão aberta e derruba os containers; no teste, uma sessão fica aberta (`sleep infinity`).
- **Não executado:** `go test -race` (sem Go no WSL) e os cenários de homologação da spec (OOM, excesso de processos,
  saída gigante, reinício do worker, falta de espaço).

## Gate de produção

Homologar em servidor Linux com Docker/runsc antes de disponibilizar a ferramenta ao consultor. O teste `TestRunscIntegration` ajuda no smoke; os demais cenários da spec também são necessários. Não interpretar os testes com fake runner como verificação de segurança do sandbox.

## Diferenças e limites do MVP

- Persistência em spool local com flock, sem PostgreSQL/Redis. Uma API e um worker por instalação; escala posterior exige evolução da fila.
- Entrada base64 limitada, sem fetch de URLs ou R2 no executor. Evita SSRF/segredos de storage; o cliente do Hub fará o transporte.
- Sandbox novo por job, com checkpoints explícitos entre etapas. Não mantém um contêiner permanente por conversa.
- Worker controla o Docker por socket. O socket confere poder amplo no host; só API/sandbox ficam sem ele. Broker mais estreito é evolução de hardening.
- Limites de recursos estão fixados nesta base e timeout admite redução por requisição. Parametrização pela TI pode ser adicionada sem permitir aumento arbitrário pelo modelo.
- Preços/tokens, consentimento Continuar e quotas pertencem ao Hub e não foram implementados aqui.
- Parser universal de PDFs, OCR e templates financeiros validados permanecem fases próprias.
