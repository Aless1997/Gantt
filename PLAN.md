# PLAN — Project & Production Planner

Piano di sviluppo per fasi (dalla specifica `.claude/Specifica_Project_Production_Planner_Claude_Code.md`, §20).
Ogni fase lascia l'applicazione avviabile; una fase si chiude solo con test automatici verdi e verifica
manuale delle interazioni principali. Legenda: ✅ completato e verificato · 🔶 parziale · ⬜ da fare.

Ultimo aggiornamento: 03/12/2026 — Fasi 0-3 completate. Prossima: Fase 4 (materiali e acquisti).

---

## Fase 0 — Fondamenta ✅

| Attività | Stato | Verifica |
|---|---|---|
| Struttura repository (backend, frontend, scripts, docs) | ✅ | — |
| Backend FastAPI, configurazione, log su file con rotazione | ✅ | `GET /api/health` |
| SQLite (WAL, FULL sync, FK) + SQLAlchemy 2 + migrazioni Alembic automatiche all'avvio | ✅ | test `test_health_and_openapi`, `test_persistence_across_restart` |
| Frontend React/TypeScript/Vite, layout con sidebar, navigazione | ✅ | build + verifica nel browser |
| Script: setup, start, dev, test, backup, restore | ✅ | start/backup provati |
| Backup verificato (API backup SQLite + integrity_check) e ripristino con copia di sicurezza (CLI) | ✅ | test `test_backup_and_verify` |
| README, PLAN, docs/ARCHITECTURE, docs/SCHEDULING | ✅ | — |
| Test iniziali (pytest, vitest, tsc) | ✅ | 62 test backend + 13 frontend verdi |

**Criterio:** app avviabile localmente, database persistente, API documentate (`/docs`) → **soddisfatto**.

## Fase 1 — Progetti, attività e Gantt MVP ✅

| Attività | Stato | Note |
|---|---|---|
| CRUD progetti/commesse con tutti i campi della specifica §4 | ✅ | codice univoco (senza distinzione maiuscole), validazioni date, colore, budget in formato italiano |
| Duplicazione, salva come modello, crea da modello | ✅ | date assolute traslate; avanzamenti non copiati |
| Archiviazione / ripristino; eliminazione definitiva solo da archivio con digitazione del codice | ✅ | |
| Collegamento a progetto principale (commesse figlie) | ✅ | controllo cicli |
| Ricerca e filtri (stato, priorità, tipologia, cliente, periodo), ordinamento colonne, filtri persistenti | ✅ | |
| Gerarchia WBS con codici automatici, rientro/rientro inverso, spostamento drag&drop, compressione livelli | ✅ | |
| Attività, milestone (durata 0), riepiloghi calcolati (avanzamento ponderato sulla durata) | ✅ | |
| Inserimento, modifica inline, dettagli, duplica, copia/incolla, modifica multipla (API), eliminazione con conferma | ✅ | modifica multipla esposta via API e per azioni di gruppo (rientro, collega, elimina); dialogo dedicato in Fase 6 |
| Calendario standard modificabile, festività italiane, eccezioni e turni speciali, calendari multipli assegnabili | ✅ | |
| Dipendenze FS/SS/FF/SF con lag/lead in tempo lavorativo | ✅ | |
| Motore: ricalcolo in avanti, attività manuali non spostate (avviso), completate/iniziate bloccate, vincolo SNET | ✅ | |
| Validazione cicli (anche tramite gerarchia) con annullamento della transazione | ✅ | |
| Gantt interattivo: tabella + timeline sincronizzate, zoom ore→anni, oggi, festivi, scadenza progetto | ✅ | |
| Gantt: drag sposta, drag bordo durata, drag crea collegamenti, selezione multipla, tooltip, menu contestuale | ✅ | verificati nel browser con salvataggio nel DB |
| Colonne configurabili/ridimensionabili, preferenze salvate localmente, filtri e ricerca attività | ✅ | |
| Avvisi di pianificazione (collegamenti non rispettati, consegna superata) | ✅ | |

**Criterio:** creare una commessa articolata, pianificarla, collegare attività e riprogrammare dal Gantt →
**soddisfatto** (verificato: commessa a 3 livelli con 15 attività, collegamenti misti FS/SS+lag, drag di barra
con ricalcolo di 4 successori persistito su SQLite, collegamento creato col mouse, modifica inline durata,
inserimento + rientro da tastiera, dialogo dettagli).

### Limitazioni note della Fase 1
- Le attività riepilogative non hanno override manuale delle date.
- Trascinamento del bordo sinistro della barra non implementato (si modifica l'inizio con il drag della barra).
- Nessun annulla/ripeti (Fase 6, storico modifiche).
- Dipendenze solo all'interno dello stesso progetto.
- Test end-to-end Playwright non ancora configurati (Fase 6); interazioni verificate manualmente nel browser.

---

## Fase 2 — Motore avanzato ✅

| Attività | Stato | Verifica |
|---|---|---|
| Passata all'indietro: Late Start/Finish, margine totale (anche negativo) persistiti per attività | ✅ | `test_cpm.py`: reti con predecessori multipli, SS/FF con lag, milestone, riepiloghi, calendario con festività |
| Percorso critico: barre, frecce e nomi in rosso, filtro «Critiche», colonne margine/date al più tardi | ✅ | verificato nel browser; aggiornato a ogni modifica |
| Vincoli ALAP, SNLT, FNET, FNLT, MSO, MFO (oltre ad ASAP, SNET) + avvisi di conflitto | ✅ | un test per vincolo + conflitti (margine negativo); ALAP su catene e senza successori |
| Pianificazione a ritroso dalla data di consegna | ✅ | test dedicati (anche con attività fissate e consegna irraggiungibile); verificata da scheda progetto |
| Durata e ritardo in tempo trascorso (`gt`/`ht`) | ✅ | test motore + API (stagionatura su weekend, lag trascorso via colonna predecessori) |
| Baseline 0-10: salvataggio, conferma obbligatoria per sovrascrivere, eliminazione | ✅ | test API (409 senza conferma) + verifica nel browser |
| Confronto piano/baseline: scostamenti inizio/fine/durata in giorni lavorativi, slittamento consegna, attività in ritardo, avanzamento atteso vs reale | ✅ | test con valori calcolati a mano; barre baseline sotto le barre correnti |
| Calendari multipli (progetto e singola attività) | ✅ | già dalla Fase 1, inclusi nei calcoli CPM |
| Migrazione 0002 sicura (FK disattivate durante la ricostruzione delle tabelle, controllo finale) | ✅ | `test_migrations.py`: dati, vincoli CHECK e cascate preservati; downgrade/upgrade |

**Criterio:** calcoli verificati con test automatici e confronto tra baseline e piano corrente → **soddisfatto**.
Verifica manuale: commessa con 16 attività. Margini ricontrollati a mano (es. «Richiesta offerte» 5 g,
«Documentazione» 22 g). Un ritardo del fornitore di 3 g produce uno slittamento della consegna di 1 solo
giorno, perché la stagionatura in tempo trascorso assorbe un weekend: valore confermato dal calcolo manuale.
Poi passaggio ad ALAP, passaggio a ritroso e sovrascrittura della baseline con conferma.

Difetti trovati e corretti durante la verifica: margine delle ALAP misurato dall'inizio al più presto (ora dalla
data pianificata); milestone agganciate alle 08:00 nella passata all'indietro; percorso critico assente a ritroso
in presenza di attività già completate; nuove colonne visibili per chi aveva preferenze salvate; menu colonne che
si chiudeva al passaggio del mouse; intestazione tabella non allineata nello scorrimento orizzontale; marcature
temporali in UTC invece che in ora locale; slittamento in testata non aggiornato dopo modifica della scheda.

### Limitazioni note della Fase 2
- SNLT/FNLT: i collegamenti prevalgono sul vincolo (avviso + margine negativo); per fissare una data usare MSO/MFO.
- Collegamenti in uscita da un riepilogo: nella passata all'indietro valgono per ogni sua foglia (scelta prudente).
- Date dei riepiloghi sempre calcolate (override manuale non implementato; rinviato, non richiesto dai criteri).
- Margine libero non esposto come colonna; data di stato = oggi (configurabile solo via API).

## Fase 3 — Risorse e capacità ✅

| Attività | Stato | Verifica |
|---|---|---|
| Anagrafica risorse (persone, macchine, reparti, centri di lavoro, fornitori) con capacità, efficienza, calendario, costo, stato | ✅ | test API + interfaccia |
| Assegnazioni multiple per attività con unità %, ore, ruolo, costo; unità fisse e ricalcolo ore | ✅ | test (unità ↔ ore, allungamento attività) + dialogo nel browser |
| Carico per giorno/settimana/mese: disponibile, assegnato, saturazione, sovraccarico, inattività, su tutte le commesse | ✅ | test con valori calcolati a mano (32 h disponibili, 40 assegnate, 16 di sovraccarico) |
| Sovraccarichi evidenziati nel Gantt e nel dettaglio giornaliero | ✅ | test anche tra commesse diverse e con commessa archiviata |
| Livellamento assistito: proposte leggibili, effetto sulla consegna, approva/rifiuta singolarmente | ✅ | test su scenari (priorità al non critico, più risorse, attività non spostabili, sovraccarico strutturale) + verifica nel browser |
| Baseline con carico risorse previsto | ✅ | test |
| Migrazione 0003 (solo tabelle nuove) | ✅ | test migrazioni |

**Criterio:** individuare e gestire conflitti di capacità → **soddisfatto**.

Verifica manuale su 2 commesse e 4 risorse, con conflitti incrociati tra le commesse:
- la mappa del carico mostra i sovraccarichi;
- il dettaglio giornaliero elenca le attività di entrambe le commesse;
- l'approvazione di una proposta ha risolto due episodi insieme (Laura e pressa sulla stessa attività), senza
  effetto sulla consegna;
- il sovraccarico strutturale del reparto è spiegato.

Prestazioni con 420 attività, 12 risorse e 3 commesse: lettura del piano 0,08 s, modifica con ricalcolo 0,13 s,
carico di 7 mesi 0,09 s, proposte di livellamento 3,5 s.

Difetti trovati e corretti in verifica:
- con il filtro per risorsa, la verifica di capacità ignorava le altre risorse della stessa attività;
- gli episodi di sovraccarico venivano spezzati dalle festività;
- il messaggio non spiegava il sovraccarico strutturale;
- le note lunghe allargavano la pagina.

### Limitazioni note della Fase 3
- Le date di pianificazione non dipendono dal calendario della risorsa (che determina solo la disponibilità).
- Il livellamento non divide attività, non modifica unità, non anticipa; esclude i progetti a ritroso.
- Le date dell'assegnazione coincidono con quelle dell'attività (nessuna assegnazione parziale nel tempo).
- Colonna «Risorse» del Gantt in sola lettura (modifica dal dialogo).

## Distribuzione portabile ✅ (fuori roadmap, su richiesta)

Requisito: usare l'app su qualsiasi PC Windows senza installare Python o Node.js.

| Attività | Stato | Verifica |
|---|---|---|
| Eseguibile `Planner.exe` (PyInstaller, modalità cartella) con interfaccia, migrazioni e Python inclusi | ✅ | zip di 20,6 MB |
| Dati in `data\` accanto all'exe (cartella spostabile con i dati) | ✅ | verificato |
| Avvio: rileva istanza già attiva, apre il browser quando il server è pronto, messaggi d'errore leggibili | ✅ | `test_launcher.py` |
| Comandi backup/ripristino nell'exe | ✅ | backup verificato dall'exe |
| Script di build con prova automatica dell'exe prima dello zip | ✅ | build eseguita |

Verifica su copia estratta fuori dal progetto, con PATH ridotto a Windows (senza Python e Node): avvio,
migrazioni, interfaccia (Progetti e Gantt senza errori in console), creazione progetto e attività con date
calcolate, persistenza dopo riavvio, backup.

Limiti: solo Windows 10/11 a 64 bit; eseguibile non firmato (avviso SmartScreen al primo avvio); non provato su
un secondo PC fisico.

## Esportazione Gantt PDF ed Excel ✅ (anticipata dalla Fase 6, su richiesta)

| Attività | Stato | Verifica |
|---|---|---|
| PDF A4/A3 orizzontale: tabella + diagramma vettoriale, intestazioni ripetute, legenda, numeri di pagina | ✅ | test (paginazione 3 pagine A4 / 2 A3) + controllo visivo dei PDF generati |
| Excel: foglio «Gantt» con barre nelle celle (giorno/settimana/mese), riquadri bloccati, stampa orizzontale; foglio «Dati» con tabella filtrabile e date vere | ✅ | test sulle celle (colori, festivi, avanzamento, milestone) + griglia ricostruita e confrontata con il piano |
| Opzioni: percorso critico, baseline, solo righe visibili | ✅ | test |
| Incluso nella versione portabile | ✅ | esportazioni provate dall'exe senza Python |

Difetti trovati e corretti in verifica: parte completata calcolata sul tempo di calendario invece che lavorativo;
ultimo giorno di un'attività al 100% non colorato come completato; voce «Oggi» in legenda anche fuori periodo.
Limiti: nel PDF i collegamenti tra attività su pagine diverse non sono disegnati; l'Excel rappresenta il tempo a
celle intere (giorno/settimana/mese) e la baseline come bordo inferiore della cella.

## Fase 4 — Materiali e acquisti ⬜ (prossima)
Anagrafica materiali (UM, decimali), fabbisogni per progetto/attività/ordine, giacenze-impegni-arrivi
(transazioni di magazzino), ordini di acquisto con consegne parziali, lead time, data ultima utile d'ordine,
fabbisogno netto, attività bloccate da materiali evidenziate nel Gantt.
**Criterio:** individuare le attività a rischio per indisponibilità materiali e quando ordinare.

## Fase 5 — Produzione e agile ⬜
Centri di lavoro, cicli/operazioni (attrezzaggio + tempo unitario × quantità), carico macchina, colli di
bottiglia, riprogrammazione assistita, collegamento operazioni ↔ attività Gantt; Kanban con drag&drop
collegato alle stesse attività (nessuna duplicazione), sprint con obiettivo, carico e avanzamento.

## Fase 6 — Reporting e robustezza ⬜
Dashboard KPI cliccabili, report filtrabili, esportazioni Excel/CSV/PDF, importazione Excel/CSV con mappatura
colonne, formato progetto JSON documentato, backup automatico configurabile e ripristino guidato da UI,
storico modifiche e annulla, Gantt multi-progetto, vista milestone/calendario/elenco, test end-to-end
Playwright, ottimizzazioni UX e prestazioni, dialogo di modifica multipla, concorrenza ottimistica.
Valutazione import/export MS Project XML (nessuna compatibilità `.mpp` dichiarata).

---

## Registro verifiche

| Data | Fase | Esito |
|---|---|---|
| 02/12/2026 | 0-1 | pytest 62/62 ✅ · vitest 13/13 ✅ · tsc ✅ · build ✅ · verifica manuale nel browser ✅ (DB di verifica separato, poi rimosso) |
| 02/12/2026 | 2 | pytest 94/94 ✅ · vitest 15/15 ✅ · tsc ✅ · build ✅ · verifica manuale nel browser ✅ · migrazione 0002 applicata al DB reale (1 progetto, 5 attività: integrità OK, valori CPM calcolati) |
| 03/12/2026 | 3 | pytest 105/105 ✅ · vitest 18/18 ✅ · tsc ✅ · build ✅ · verifica manuale nel browser ✅ · DB reale: backup `planner_20261203_185527.db`, migrazione 0003 applicata (integrità OK) |
| 05/12/2026 | Portabile | pytest 107/107 ✅ · build portabile ✅ · exe provato in ambiente senza Python/Node ✅ |
| 05/12/2026 | Esportazioni | pytest 111/111 ✅ · vitest 18/18 ✅ · build ✅ · PDF/Excel verificati visivamente e dall'exe portabile ✅ |
