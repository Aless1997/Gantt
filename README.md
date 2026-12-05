# Project & Production Planner

Applicazione personale e locale per la pianificazione di progetti, commesse e produzione,
ispirata a Microsoft Project. Funziona offline: un solo processo sul PC, dati in un file SQLite.

Stato attuale: **Fasi 0-3 completate** (progetti, WBS, calendari, dipendenze, motore di pianificazione con
percorso critico, vincoli, pianificazione a ritroso, baseline, Gantt interattivo, risorse, carico e
livellamento assistito). Dettagli e fasi successive in [PLAN.md](PLAN.md).

## Versione portabile (consigliata per usare l'app su altri PC)

`dist\Planner-portabile.zip` contiene la cartella `Planner` con `Planner.exe` e tutto il necessario (Python,
librerie, interfaccia già compilata): **sul PC di destinazione non va installato nulla**. Requisiti: Windows
10/11 a 64 bit. Funziona senza Internet.

1. Copiare lo zip sul PC ed estrarlo in una cartella scrivibile (Documenti, Desktop, chiavetta; non
   `C:\Programmi`).
2. Doppio clic su `Planner.exe`: si apre una finestra (lasciarla aperta) e poi il browser. Chiudere la finestra
   per spegnere l'app.
3. I dati sono in `Planner\data\` accanto all'exe: copiando la cartella `Planner` (con l'app chiusa) si spostano
   programma e dati insieme.

Al primo avvio Windows SmartScreen può avvisare che il programma non è firmato: «Ulteriori informazioni» →
«Esegui comunque».

Per portare nella versione portabile i dati esistenti: con entrambe le app chiuse fare un backup
(`.\scriptsackup.ps1`) e poi, nella cartella di Planner, `Planner.exe restore <file di backup>`.

Comandi della versione portabile (da un prompt aperto nella cartella `Planner`): `Planner.exe backup`,
`Planner.exe restore FILE`, `Planner.exe list-backups`, `Planner.exe --port 8790` (se la porta 8765 è occupata).

**Ricreare lo zip** dopo un aggiornamento del codice (sul PC di sviluppo):

```powershell
.\scriptsuild-portable.ps1
```

Lo script compila l'interfaccia, crea l'eseguibile con PyInstaller, lo avvia in prova su una cartella dati
temporanea e solo se risponde produce lo zip.

## Requisiti (installazione di sviluppo)

- Windows 10/11 (testato su Windows 10 Pro)
- Python 3.11 o superiore
- Node.js 20 o superiore (serve solo per compilare il frontend)

Internet serve solo durante l'installazione per scaricare le dipendenze.

Tutti i comandi vanno eseguiti in PowerShell **dalla cartella principale del progetto**. In ogni nuova finestra,
consentire prima l'esecuzione degli script (vale solo per quella finestra):

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force
```

## Installazione (una volta)

```powershell
.\scripts\setup.ps1
```

Lo script crea l'ambiente Python (`backend\.venv`), installa le dipendenze, compila il frontend
(`frontend\dist`) e crea il database con le migrazioni.

## Avvio (uso quotidiano)

**Doppio clic su `Avvia Planner.bat`** nella cartella principale del progetto: si apre una finestra con il server
e, appena pronto, il browser. Per spegnere l'applicazione chiudere quella finestra. Se l'app è già accesa, il
doppio clic apre soltanto il browser.

In alternativa, da PowerShell:

```powershell
.\scripts\start.ps1
```

Si apre il browser su http://127.0.0.1:8765. Per chiudere l'applicazione premere `Ctrl+C` nella finestra
di PowerShell. Opzioni: `-Port 9000`, `-NoBrowser`, `-Rebuild` (ricompila il frontend), `-DataDir D:\Planner`.

Documentazione delle API (OpenAPI/Swagger): http://127.0.0.1:8765/docs

## Dove sono i dati

| Cosa | Percorso predefinito |
|---|---|
| Database | `data\planner.db` (+ file temporanei `-wal`/`-shm` mentre l'app è aperta) |
| Backup | `data\backups\` |
| Log | `data\logs\app.log` (rotazione automatica, 5 file da 2 MB) |

La cartella dati si può spostare con la variabile d'ambiente `PLANNER_DATA_DIR` o il parametro `-DataDir`.
Il database usa `journal_mode=WAL` e `synchronous=FULL`: ogni modifica confermata è già scritta su disco,
quindi una chiusura improvvisa non perde dati salvati.

## Backup e ripristino

Backup (si può fare anche con l'app aperta; usa l'API di backup di SQLite e verifica il file prodotto):

```powershell
.\scripts\backup.ps1
```

Backup in una cartella specifica (es. chiavetta o cartella sincronizzata):

```powershell
.\scripts\backup.ps1 -Dest E:\BackupPlanner
```

Verifica di un file di backup (integrità SQLite, tabelle, revisione schema, conteggi):

```powershell
backend\.venv\Scripts\python -m app.cli verify data\backups\planner_20261202_210000.db
```

Ripristino (**chiudere prima l'applicazione**). Il backup viene verificato; il database corrente viene
salvato in `data\backups` prima di essere sostituito; viene chiesta conferma:

```powershell
.\scripts\restore.ps1 -File data\backups\planner_20261202_210000.db
```

Elenco dei backup presenti:

```powershell
backend\.venv\Scripts\python -m app.cli list-backups
```

Backup automatico pianificato e ripristino guidato dall'interfaccia sono previsti in Fase 6.

## Sviluppo

```powershell
.\scripts\dev.ps1
```

Avvia il backend con ricaricamento automatico (porta 8765) e Vite (http://localhost:5173, con proxy `/api`).

Test automatici (backend pytest + typecheck e test frontend):

```powershell
.\scripts\test.ps1
```

Nuova migrazione del database dopo una modifica ai modelli:

```powershell
cd backend; .\.venv\Scripts\alembic revision --autogenerate -m "descrizione"
```

Le migrazioni vengono applicate automaticamente all'avvio.

## Struttura

```
backend/            FastAPI + SQLAlchemy + Alembic
  app/scheduling/   motore di calendario e pianificazione (puro, senza DB, testato)
  app/services/     logica applicativa e transazioni
  app/api/          endpoint REST
  app/models/       modelli ORM
  alembic/          migrazioni
  tests/            pytest
frontend/           React + TypeScript + Vite
  src/features/gantt/      Gantt (tabella, timeline SVG, dialoghi)
  src/features/projects/   anagrafica progetti
  src/features/calendars/  calendari
docs/               architettura e regole di pianificazione
scripts/            installazione, avvio, test, backup
```

Documenti tecnici: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), [docs/SCHEDULING.md](docs/SCHEDULING.md),
[docs/RESOURCES.md](docs/RESOURCES.md).

## Guida rapida al Gantt

- **Ins** nuova attività sotto la selezionata, **Canc** elimina (con conferma), **F2** rinomina,
  **Invio** dettagli, **Alt+Maiusc+→/←** rientro, **Ctrl+C / Ctrl+V / Ctrl+D** copia, incolla, duplica,
  **↑/↓** selezione (con Maiusc per estendere), **Ctrl+clic** selezione multipla.
- Doppio clic su una cella modificabile per la modifica in linea (durata: `3`, `2,5g`, `4h`, `1 sett`;
  predecessori: `1.2; 3SS+2g; 4FF-4h` usando i codici WBS).
- Trascinare una barra per spostarla (imposta il vincolo «Non iniziare prima di»), il bordo destro per
  cambiare la durata, i cerchietti alle estremità su un'altra barra per creare un collegamento
  (fine→inizio = FS, inizio→inizio = SS, fine→fine = FF, inizio→fine = SF).
- Clic su una freccia per selezionare il collegamento (Canc per eliminarlo), doppio clic per tipo e ritardo.
- Trascinare il codice WBS di una riga su un'altra per spostarla nella gerarchia (bordo superiore/inferiore
  = stesso livello, centro = sottoattività).
- Ogni modifica è salvata subito nel database; le attività ricalcolate vengono segnalate.
- **Percorso critico**: pulsante nella barra strumenti (barre e frecce rosse, nomi in rosso); filtro «Critiche»;
  colonne «Margine tot.», «Inizio/Fine più tardi» dal menu colonne.
- **Vincoli**: nei dettagli dell'attività (8 tipi, come MS Project). Durate e ritardi trascorsi (weekend compresi)
  si scrivono con `gt`/`ht`, es. stagionatura `3gt`, predecessore `4FS+2gt`.
- **Pianificazione a ritroso**: scheda progetto → «Pianifica da: data di consegna» (richiede la fine prevista).
- **Baseline**: pulsante a forma di livelli accanto al selettore «Baseline» per salvare/sovrascrivere/eliminare;
  scegliendo una baseline compaiono le barre grigie sotto quelle correnti, lo slittamento della consegna in testata
  e le colonne «Inizio/Fine baseline», «Var. inizio/fine».
- **Esportazione**: pulsanti **PDF** ed **Excel** nella barra del Gantt. PDF: pagine orizzontali A4/A3 con tabella e
  diagramma (tutta la durata nella larghezza del foglio, righe su più pagine). Excel: foglio «Gantt» con tabella e barre
  colorate nelle celle (una colonna per giorno/settimana/mese, pronto per la stampa) e foglio «Dati» filtrabile.
  Opzioni: percorso critico, confronto con la baseline selezionata, solo righe visibili (filtri e livelli compressi).
  Il file finisce nella cartella Download.
- **Risorse**: sezione «Risorse e capacità» (anagrafica, carico per giorno/settimana/mese, livellamento).
  Assegnazione dalla scheda «Risorse» dei dettagli attività o con doppio clic sulla colonna «Risorse».
  L'icona rossa con le persone nella colonna indicatori segnala una risorsa sovraccarica.
# Gantt
