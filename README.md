# Freezer di casa

Inventario condiviso del freezer: dici (o scrivi) cosa metti e cosa togli, l'app lo cataloga per categoria e tiene il conto di quantità e date. Pensata per una famiglia: ognuno ha il suo login e lo storico mostra chi ha fatto cosa.

- **Container minimale**: Python standard + SQLite, nessuna dipendenza esterna (immagine di circa 60 MB).
- **Interpretazione delle frasi**: parser locale in italiano (funziona offline); facoltativamente Claude tramite API, più flessibile con frasi libere.
- **Dettatura**: microfono del browser (serve HTTPS) oppure microfono della tastiera del telefono.
- **Installabile come app** sul telefono (Aggiungi a schermata Home).

## Struttura

```
app/server.py          server HTTP + API + database
app/parser_it.py       parser italiano e categorie (modifica qui parole chiave e mesi consigliati)
app/static/            interfaccia web
Dockerfile
docker-compose.yml     stack per Portainer
.github/workflows/     build automatica dell'immagine su GitHub Container Registry
```

## Installazione con Portainer

1. Crea il repository su GitHub e fai il push di questi file sul branch `main`.
   GitHub Actions costruisce l'immagine `ghcr.io/<utente>/freezer-inventario:latest` (scheda *Actions*).
2. Se il repository è privato, il pacchetto su ghcr.io è privato: in Portainer aggiungi il registry
   *Registries > Add registry > Custom*, URL `ghcr.io`, utente GitHub e un token con permesso `read:packages`.
   In alternativa rendi pubblico il pacchetto (GitHub > Packages > Package settings).
3. In Portainer: *Stacks > Add stack*, incolla `docker-compose.yml` (sostituendo `TUO-UTENTE`)
   e nelle *Environment variables* imposta:
   - `FREEZER_USERS` = `riccardo:password,lavinia:password`
   - `ANTHROPIC_API_KEY` = facoltativa
4. Apri `http://IP-DEL-SERVER:8086`.

Per aggiornare: push su `main`, poi in Portainer *Pull and redeploy* sullo stack.

### Senza GitHub Actions
Nel compose commenta `image:` e usa `build: .`, poi crea lo stack da *Repository* in Portainer puntando al repo: l'immagine viene costruita sul server.

## Accesso da fuori casa

La dettatura nel browser funziona solo in HTTPS. Due strade:

**Tailscale (consigliata, nulla esposto su internet)**: sul server
```
sudo tailscale serve --bg --https=8443 http://localhost:8086
```
L'app è su `https://<nome-server>.<tailnet>.ts.net:8443` con certificato valido, raggiungibile solo dai dispositivi della tua tailnet (aggiungi il telefono di chi la usa). Su Tailscale va abilitato HTTPS (*DNS > HTTPS Certificates*).

**Reverse proxy pubblico (Nginx Proxy Manager, Caddy, Traefik)**: proxy host verso `freezer:8086` con certificato Let's Encrypt. In questo caso le password in `FREEZER_USERS` devono essere robuste; meglio ancora mettere davanti Authelia/Authentik.

## Backup
Il database è il file `freezer.db` nel volume `freezer_data`
(`/var/lib/docker/volumes/<stack>_freezer_data/_data/`): aggiungilo al backup restic.
Dall'app: *Storico movimenti > Scarica backup (JSON)*.

## API
Tutte con autenticazione Basic (utile per Home Assistant o n8n):

| Metodo | Percorso | Uso |
|---|---|---|
| GET | `/api/state` | inventario, storico, categorie |
| POST | `/api/interpret` `{"text": "..."}` | interpreta una frase, non salva |
| POST | `/api/apply` `{"text": "...", "actions": [...]}` | applica le azioni interpretate |
| POST | `/api/items` `{"name","qty","unit","cat","date","note"}` | aggiunge |
| POST | `/api/items/<id>/out` `{"qty": 1}` | toglie (senza qty: tutto) |
| PATCH / DELETE | `/api/items/<id>` | modifica / elimina senza registrare |
| GET | `/api/export` | backup JSON |
| GET | `/healthz` | stato, senza login |

## Sviluppo locale
```
cd app && DATA_DIR=./data USERS=prova:prova python server.py
```
