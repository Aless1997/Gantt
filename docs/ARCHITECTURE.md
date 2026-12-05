# Architettura tecnica

## Panoramica

```
Browser (React SPA)  ──HTTP JSON /api──►  FastAPI (uvicorn, 127.0.0.1)  ──SQLAlchemy──►  SQLite (data/planner.db)
                                              │
                                              └─ motore di pianificazione puro (app/scheduling)
```

Un solo processo locale: in produzione FastAPI serve anche il frontend compilato (`frontend/dist`).
Nessun servizio esterno, nessuna telemetria, nessuna autenticazione (applicazione mono-utente su localhost).

### Distribuzione

- **Sviluppo**: Python + Node installati, `scripts\start.ps1` o `Avvia Planner.bat`.
- **Portabile**: `scriptsuild-portable.ps1` crea con PyInstaller (modalità cartella, meno falsi positivi degli
  antivirus rispetto al file unico) `dist\Planner\Planner.exe` con interprete Python, librerie, migrazioni
  Alembic e frontend compilato. Punto di ingresso `backend/app/launcher.py`. Nell'eseguibile i file del
  programma sono letti dalla cartella del pacchetto (`sys._MEIPASS`), i dati scritti in `data\` accanto
  all'exe (`app/config.py`). Lo script verifica l'exe avviandolo prima di creare lo zip.

## Livelli backend

| Livello | Cartella | Responsabilità |
|---|---|---|
| API | `app/api` | Validazione input (Pydantic), mappatura errori → HTTP, commit della transazione |
| Servizi | `app/services` | Regole applicative, coerenza dati, semantica delle modifiche |
| Motore | `app/scheduling` | Calendario lavorativo e pianificazione: funzioni pure, nessun accesso al DB |
| Dati | `app/models`, `alembic/` | Modelli ORM, vincoli, migrazioni versionate |

Ogni richiesta che modifica dati segue: validazione → modifica → `replan()` (WBS + pianificazione + scrittura
date) → commit. Se una qualsiasi fase fallisce (ciclo, vincolo violato) la transazione viene annullata.

## Decisioni

| Tema | Scelta | Motivazione |
|---|---|---|
| Stack | React 18 + TypeScript + Vite; FastAPI + SQLAlchemy 2 + Alembic + SQLite | Come da specifica; stabile, documentato, offline |
| Libreria Gantt | **Componente proprietario** (React + SVG) | Vedi sotto |
| Stato client | TanStack Query; ogni mutazione restituisce il piano completo | Una sola fonte di verità (il backend), nessuna logica di calcolo duplicata |
| Durate | minuti lavorativi interi | Nessun errore di arrotondamento; supporto a durate < 1 giorno |
| Date | datetime locali naive | App mono-utente locale; evita conversioni di fuso. Mezzanotte/ora legale gestite dal calendario |
| Durabilità | WAL + `synchronous=FULL`, FK attive | Nessuna perdita di dati confermati in caso di chiusura improvvisa |
| Eliminazione progetti | prima archiviazione, poi eliminazione definitiva con digitazione del codice | Protezione da errori operativi |
| Preferenze UI | localStorage (zoom, colonne, larghezze, filtri, compressioni WBS) | Non sono dati di progetto |

### Scelta della libreria Gantt (verifica dicembre 2026)

| Libreria | Licenza | Esito |
|---|---|---|
| dhtmlx-gantt (Standard) | MIT | Percorso critico, baseline, auto-scheduling e risorse solo nell'edizione PRO commerciale |
| @svar-ui/react-gantt | MIT (core) | Percorso critico, baseline, calendari e auto-scheduling nella versione PRO commerciale |
| wx-react-gantt | GPLv3 | Sostituita da SVAR; licenza copyleft |
| frappe-gantt | MIT | Niente gerarchie complete, niente creazione collegamenti FF/SS/SF, poca personalizzazione |
| gantt-task-react | MIT | Non mantenuta (ultimo rilascio 2022) |
| Bryntum Gantt | Commerciale | A pagamento |

Le funzioni richieste come centrali (percorso critico, baseline, collegamenti dei 4 tipi creati col mouse,
calendari) nelle librerie gratuite sono a pagamento oppure assenti, e tutte includono un proprio motore di
pianificazione lato client che diverrebbe un secondo calcolo divergente da quello del backend.
Si è quindi realizzato un Gantt in React + SVG (`frontend/src/features/gantt`) che **visualizza** le date
calcolate dal backend e invia ogni interazione all'API. Vantaggi: licenza propria, nessun calcolo duplicato,
pieno controllo su baseline e percorso critico (Fase 2). Costo: sviluppo e manutenzione interni.

Dettagli del componente:
- righe a altezza fissa (28 px) con **virtualizzazione** verticale (solo le righe visibili sono nel DOM)
  e finestra orizzontale per intestazioni e sfondi → adatto a centinaia/migliaia di attività;
- mappatura data → x: un giorno = `pxPerDay` pixel; dentro il giorno la posizione è proporzionale alla
  finestra lavorativa (08:00 = inizio colonna, 17:00 = fine colonna);
- trascinamenti arrotondati al giorno (al passo di 30 minuti nello zoom «Ore"); il backend aggancia poi
  agli istanti lavorativi effettivi.

## Modello dati (Fasi 0-3, revisione schema 0003)

| Tabella | Contenuto | Vincoli principali |
|---|---|---|
| `calendar` | nome, predefinito, ore/giorno | nome univoco; ore 0-24 |
| `calendar_working_time` | weekday, inizio, fine (minuti) | FK CASCADE; intervallo valido |
| `calendar_exception` | date, nome, ricorrenza annuale, intervalli JSON | FK CASCADE; date ordinate |
| `project` | anagrafica, date previste/effettive, stato, priorità, tipologia, budget, colore, calendario, progetto principale, modello, archiviazione, direzione di pianificazione (`schedule_from`) | codice univoco; CHECK su enumerazioni e date; calendario RESTRICT |
| `task` | gerarchia (parent_id, sort_order, wbs), tipo, modalità, date, durata (lavorativa o trascorsa), avanzamento, stato, priorità, vincolo (8 tipi), calendario, responsabile, ore stimate, date effettive; risultati CPM: ES/EF, LS/LF, margine totale, critica | FK progetto CASCADE, padre CASCADE; CHECK su enumerazioni, 0-100%, fine ≥ inizio |
| `task_dependency` | predecessore, successore, tipo, lag (lavorativo o trascorso) | coppia univoca; no auto-collegamento; FK CASCADE |
| `baseline` | progetto, numero 0-10, nome, inizio/fine progetto | (progetto, numero) univoco; FK CASCADE |
| `baseline_task` | baseline, attività, inizio, fine, durata, avanzamento, milestone, ore | (baseline, attività) univoca; FK CASCADE |
| `resource` | codice, nome, tipologia, capacità (unità), efficienza, calendario, costo orario, attiva | codice univoco; CHECK su tipologia, capacità, efficienza, costo; calendario SET NULL |
| `resource_assignment` | attività, risorsa, unità, ore di lavoro, ruolo | (attività, risorsa) univoca; attività CASCADE; risorsa RESTRICT (si disattiva invece di eliminare) |
| `baseline_assignment` | baseline, attività, risorsa, unità, ore | FK CASCADE |
| `alembic_version` | revisione schema | |

Entità delle fasi successive ( materiali, acquisti, centri di lavoro, cicli, sprint,
etichette, storico) verranno introdotte con nuove migrazioni quando richieste dalla roadmap.

## Rischi tecnici e mitigazioni

| Rischio | Mitigazione |
|---|---|
| Correttezza del motore su casi limite | Motore puro con test unitari (festività, lag/lead, milestone, riepiloghi, cicli, catene di 600 attività) + test di integrazione API |
| Prestazioni Gantt con molte attività | Virtualizzazione righe; calcolo backend O(n + collegamenti × giorni di lag) con cache dei calendari |
| Manutenzione del Gantt proprietario | Componenti separati (scala temporale testata, modello righe, tabella, timeline) |
| Corruzione/perdita dati | WAL+FULL sync, transazioni per richiesta, backup verificato con integrity_check, copia di sicurezza prima del ripristino |
| Modifiche schema future | Alembic con naming convention e batch mode SQLite; migrazioni automatiche all'avvio. Le migrazioni girano con `foreign_keys=OFF` (la ricostruzione di una tabella su SQLite propagherebbe altrimenti le cancellazioni in cascata) e terminano con `PRAGMA foreign_key_check`: in caso di violazioni la migrazione è annullata. Test dedicato con dati reali alla revisione precedente (`tests/test_migrations.py`) |
| Due schede del browser aperte sullo stesso progetto | L'ultima modifica prevale; ogni risposta aggiorna il piano. Controllo di concorrenza ottimistica previsto in Fase 6 |
| Fusi orari / ora legale | Date naive locali e aritmetica per giorno di calendario (`differenceInCalendarDays`). Le marcature `created_at`/`updated_at` sono generate in ora locale dall'applicazione (il `CURRENT_TIMESTAMP` di SQLite è UTC) |
