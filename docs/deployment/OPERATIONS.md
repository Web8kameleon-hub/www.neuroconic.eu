# Runbook Operacional

## Gjendja dhe logjet

```bash
docker compose ps
docker compose logs --tail=100 web backend lightning-spp
curl --fail https://neurosonic.eu/healthz
curl --fail https://neurosonic.eu/api/health
curl --fail https://neurosonic.eu/api/shell/health
```

Deploy-i bazë është i shëndetshëm kur shërbimet default të deklaruara në
`scripts/guardrails/compose.services.txt` janë të nisura, healthcheck-et e tyre
janë `healthy`, dhe `/api/ui/runtime` raporton komponentët me gjendjen e tyre
të vërtetë. MEGALAYER është profil opsional dhe nuk bllokon deploy-in e GRAM;
aktivizohet me `docker compose --profile megalayer up -d megalayer`.
`available: true` nuk është pretendim faktesh; për GRAM dhe MEGALAYER do të
lexohet nga health/status i shërbimit.

```bash
docker compose logs -f --tail=200
docker compose restart backend
docker compose build --pull
docker compose up -d --remove-orphans
docker stats
docker system df
```

## API jep 502

Kontrollo backend-in dhe provo health endpoint-in brenda container-it:

```bash
docker compose exec backend python -c \
  "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8000/api/health').read().decode())"
```

## Lightning është inactive

```bash
docker compose logs --tail=200 lightning-spp
docker compose exec backend python -c \
  "import urllib.request; print(urllib.request.urlopen('http://lightning-spp:8080/health').read().decode())"
```

## LongoDB është një projekt i veçantë

LongoDB jeton në `/opt/longodb` me Compose-in dhe volume-t e veta. Neurosonic
nuk e ndërton dhe nuk e zotëron storage-in e tij; vetëm Nginx publikon
`longo.clisonix.com` ndaj binding-ut loopback `127.0.0.1:33333`.

Proxy publikon UI/health, ndërsa `/v1/` dhe `/admin/` kthejnë 404. Nuk duhet të
ekspozohet porta 33333 jashtë loopback-ut.

```bash
cd /opt/longodb
docker compose --env-file .env -f compose.yml ps
curl --fail http://127.0.0.1:33333/health
curl --fail https://longo.clisonix.com/health
```

## GRAM ose MEGALAYER janë unavailable

GRAM ndërtohet gjatë deploy-it direkt nga source kanonik
`Web8kameleon-hub/clisonix.com`, vetëm `packages/gram` dhe
`packages/__init__.py`. `RELEASE_PAT` duhet të ketë akses leximi te kjo repo
private; ai nuk kërkon `read:packages` dhe nuk kopjon source-in e GRAM në
Neurosonic. Imazhi lokal `neurosonic-gram:canonical` përdor `pull_policy:
never`, kështu që deploy-i nuk varet nga GHCR për GRAM.

Backend-it i jepet `NEUROSONIC_GRAM_BASE_URL=http://gram:9710` përmes
Compose. Deployment workflow e sinkronizon këtë vlerë edhe në `.env` dhe nuk
raporton deploy të suksesshëm kur mungojnë sekretet e kërkuara. Rollout-i
kontrollon `/api/gram/health` dhe dështon nëse GRAM nuk është i konfiguruar
ose i disponueshëm.

Për nisje lokale me `start_neurosonic.ps1`, `scripts/popup_backend.ps1`
lexon `.env` pa e printuar përmbajtjen. Nëse GRAM nuk është në rrjetin Compose,
ndrysho `NEUROSONIC_GRAM_BASE_URL` me URL-në e vërtetë të këtij shërbimi.

GRAM baza funksionon pa `GRAM_GITHUB_TOKEN`: default-i lexon vetëm metadata
publike. Për sinkronizimin opsional të repo-ve private, vendos
`GRAM_GITHUB_TOKEN` si fine-grained token i llogarisë personale
`Web8kameleon-hub` me vetëm `Contents: read` dhe `Metadata: read`.

MEGALAYER mbetet profil opsional dhe kërkon autentikim GHCR vetëm kur aktivizohet
me `docker compose --profile megalayer up -d megalayer`.

```bash
docker compose ps gram megalayer
docker compose logs --tail=200 gram megalayer
docker compose exec backend python -c \
  "import urllib.request; print(urllib.request.urlopen('http://gram:9710/health').read().decode())"
docker compose exec backend python -c \
  "import urllib.request; print(urllib.request.urlopen('http://megalayer:8040/health').read().decode())"
```

MEGALAYER raporton veçmas hapësirën `declared` dhe ekzekutimet `measured`.
Kërkesa e përfunduar me `OUTPUT_CONTRACT_PASSED` vërteton vetëm kontratën e
output-it, jo saktësinë faktuale, inteligjencën ose kapacitetin e prodhimit.

## Monitorimi

- uptime check çdo minutë për `/healthz` dhe `/api/health`;
- alarm për 5xx, latency, restart loops dhe disk mbi 80%;
- rotacion i logjeve;
- backup ditor dhe test rikthimi mujor.

## Incidenti

1. Izolo trafikun ose aktivizo maintenance page.
2. Ruaj logjet dhe gjendjen për analizë.
3. Rikthe digest-in e fundit të njohur si të mirë; mos përdor `latest`.
4. Rikthe volume vetëm kur të dhënat janë dëmtuar.
5. Verifiko health checks dhe Scan → Process → Print.
6. Dokumento shkakun, ndikimin dhe masat parandaluese.
