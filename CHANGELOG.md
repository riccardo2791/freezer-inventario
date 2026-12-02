# Diario delle versioni

## v1.2.0 — 2026-12-02
- Pulsante Impostazioni: mesi consigliati per categoria modificabili e salvati nel database (condivisi tra utenti), con ripristino dei predefiniti

## v1.1.0 — 2026-12-02
- Icone PNG per Android (192, 512 e maskable) e iOS (apple-touch-icon), favicon
- Manifest e icone serviti senza login, così Android mostra l'icona nella schermata Home

## v1.0.0 — 2026-12-02
- Prima versione: inventario condiviso con login per utente, storico movimenti
- Inserimento a voce (dettatura del browser) o a testo, con anteprima da confermare
- Parser italiano locale; interpretazione con Claude facoltativa (ANTHROPIC_API_KEY)
- 9 categorie con mesi di conservazione consigliati e sezione «Da consumare presto»
- Container Python minimale, stack compose per Portainer, build automatica su GHCR
