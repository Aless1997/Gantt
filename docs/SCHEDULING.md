# Regole di pianificazione

Implementazione: `backend/app/scheduling/` (motore puro) e `backend/app/services/tasks.py`
(semantica delle modifiche). I calcoli avvengono **solo nel backend**; il frontend visualizza.
Test: `backend/tests/test_calendar_engine.py`, `test_scheduler.py`, `test_cpm.py`, `test_api*.py`.

## Tempo e durate

- Le date sono datetime locali senza fuso orario, risoluzione al minuto.
- Durata **lavorativa** (predefinita): minuti di lavoro secondo il calendario dell'attività (o del progetto).
  In interfaccia 1 g = «ore per giorno» del calendario del progetto (default 8 h = 480 min).
- Durata **trascorsa** (`gt`, «giorni trascorsi»): 24 ore su 24, 7 giorni su 7, ignora calendario, festività
  e orari. Utile per stagionature, essiccazioni, trasporti. 1 gt = 24 h. Si digita `3gt` o `12ht`.
  Passando da lavorativa a trascorsa (e viceversa) si conserva il numero di giorni (2 g ↔ 2 gt).
- Un'attività di 1 giorno che inizia lunedì 08:00 finisce lunedì **17:00** (non martedì 08:00).
- Durate inferiori al giorno sono supportate (es. 4 h da 10:00 → 15:00 con pausa 12-13).

## Calendari

- Settimana tipo: per ogni giorno una lista di intervalli (default lun-ven 08:00-12:00, 13:00-17:00).
- Eccezioni per intervallo di date: senza orari = giorni non lavorativi (festività, chiusure); con orari =
  turno speciale che sostituisce la settimana tipo (es. sabato lavorativo). Opzione «ogni anno».
- Calendari multipli: un calendario per progetto e, se serve, uno diverso per singola attività.
- Le festività nazionali italiane (Pasquetta calcolata) si aggiungono per anno dalla pagina Calendari.
- Ogni modifica a un calendario ripianifica i progetti che lo usano.

## Collegamenti

| Tipo | Regola | Inizio minimo del successore |
|---|---|---|
| FS | inizio ≥ fine P + lag | `P.fine + lag` |
| SS | inizio ≥ inizio P + lag | `P.inizio + lag` |
| FF | fine ≥ fine P + lag | `(P.fine + lag) − D` |
| SF | fine ≥ inizio P + lag | `(P.inizio + lag) − D` |

P = predecessore, D = durata del successore. Il lag è in tempo lavorativo del calendario del successore,
oppure in tempo trascorso se indicato con `gt`/`ht` (es. `3FS+2gt`). Lag negativo = anticipo.
Più predecessori: vale il vincolo più restrittivo.

Collegamenti **verso** un riepilogo: solo FS e SS, valgono per tutte le sue foglie. Collegamenti **da** un
riepilogo: nella passata in avanti usano le sue date calcolate; nella passata all'indietro il vincolo viene
applicato a ciascuna foglia del riepilogo (scelta prudente: una foglia non può «nascondersi» dietro le altre).
Non si può collegare un riepilogo alle proprie sottoattività. I cicli (anche tramite gerarchia) sono rifiutati
e nulla viene salvato.

## Attività fissate

Non vengono spostate dal calcolo; le loro date propagano comunque i vincoli ai successori e predecessori.

| Caso | Date usate |
|---|---|
| Modalità **manuale** | quelle inserite dall'utente |
| **Completata** (stato completata o 100%) | effettive se presenti, altrimenti quelle pianificate |
| **Iniziata** (data inizio effettiva) | inizio effettivo; fine = inizio + durata (o fine effettiva) |
| Vincolo **Deve iniziare il** (MSO) | inizio = data del vincolo |
| Vincolo **Deve finire il** (MFO) | fine = data del vincolo |

Se un'attività fissata non rispetta un collegamento: avviso `LINK_VIOLATED` (il piano non viene forzato).

## Vincoli

| Vincolo | In avanti | A ritroso | Conflitto |
|---|---|---|---|
| Il prima possibile (ASAP) | default | trattato come ALAP | — |
| Il più tardi possibile (ALAP) | spostata al più tardi **senza ritardare i successori** né la fine del progetto (margine libero) | default | — |
| Non iniziare prima di (SNET) | limite inferiore dell'inizio | solo controllo | avviso se a ritroso non è rispettato |
| Non finire prima di (FNET) | limite inferiore della fine | solo controllo | idem |
| Non iniziare dopo (SNLT) | limite superiore per le date al più tardi | limite superiore dell'inizio | i collegamenti prevalgono: avviso `CONSTRAINT_CONFLICT` e margine negativo |
| Non finire dopo (FNLT) | limite superiore per le date al più tardi | limite superiore della fine | idem |
| Deve iniziare il / Deve finire il (MSO/MFO) | data fissa | data fissa | i collegamenti non rispettati generano avviso |

Scelta di progetto: per SNLT/FNLT i **collegamenti prevalgono** sul vincolo (la logica del piano resta
coerente); il conflitto è segnalato con un avviso e con un **margine totale negativo**, che indica di quanto
si è in ritardo. Per «fissare» un'attività a una data si usano MSO/MFO.

## Algoritmo

1. Ordinamento topologico del grafo «collegamenti + gerarchia» (figlio → padre).
2. **Passata in avanti** → date al più presto (ES/EF) da `inizio progetto`, collegamenti e vincoli.
3. **Pianificazione in avanti** (default): date pianificate = ES/EF; poi le attività ALAP vengono spostate al
   più tardi in ordine topologico inverso, entro il margine libero.
4. **Passata all'indietro** → date al più tardi (LS/LF) ancorate alla fine del progetto, con i vincoli FNLT/SNLT;
   ai predecessori si propagano le date al più tardi dei successori, o le date reali se il successore è fissato.
5. **Margine totale** = tempo lavorativo (calendario dell'attività) tra l'inizio pianificato e LS. Per le ALAP già
   spostate è quindi il margine residuo. **Critica** = margine ≤ 0 e attività non completata/annullata.
6. Riepiloghi: inizio/fine = min/max dei figli; margine = minimo dei figli; critico se lo è un figlio;
   avanzamento **ponderato sulla durata** delle foglie (annullate escluse); stato derivato.

### Pianificazione a ritroso (dalla data di consegna)

Scheda progetto → «Pianifica da: data di consegna». Richiede la **fine prevista**.
1. Passata all'indietro dalla consegna (fine prevista alle ore 23:59, agganciata all'ultimo istante lavorativo):
   tutte le attività automatiche terminano il più tardi possibile.
2. L'inizio del progetto risulta calcolato (= inizio più precoce del lavoro non fissato). Se precede la data di
   inizio prevista: avviso `START_BEFORE_PROJECT`.
3. Passata in avanti da quell'inizio per ricavare ES/EF e quindi margini e percorso critico.

## Cosa succede quando l'utente modifica…

| Modifica | Attività automatica | Attività manuale |
|---|---|---|
| **Durata** | Cambia la fine; i successori si ricalcolano | Cambia la fine, inizio fermo |
| **Inizio** (tabella, dialogo, trascinamento) | Vincolo **SNET** (in avanti) o **SNLT** (a ritroso) alla nuova data; con MSO/MFO viene aggiornata la data del vincolo | Sposta l'attività mantenendo la durata |
| **Fine** (tabella, dialogo, bordo destro) | Ricalcola la durata mantenendo l'inizio | Idem |
| **Tipo di vincolo** | Se il tipo richiede una data e non è indicata: inizio (SNET/SNLT/MSO) o fine (FNET/FNLT/MFO) attuali | — |
| **Predecessore** | Ricalcolo; cicli rifiutati | Nessuno spostamento; eventuale avviso |
| **Inizio/fine progetto, direzione, calendario** | Ricalcolo di tutto il progetto | Nessuno spostamento |
| % completamento = 100 o fine effettiva | Stato «completata»; non viene più spostata | Idem |

Dopo ogni modifica la risposta API contiene il piano aggiornato (date, ES/EF, LS/LF, margini, criticità),
l'elenco delle attività con date cambiate («N attività ricalcolate») e gli avvisi.

## Baseline

- Fino a 11 baseline per progetto (0-10). Ognuna salva per ogni attività: inizio, fine, durata, milestone,
  avanzamento e ore stimate (base per il carico risorse della Fase 3), più inizio/fine del progetto.
- Sovrascrivere una baseline esistente richiede conferma esplicita (API: `overwrite=true`, altrimenti 409).
- Confronto (`GET /api/projects/{id}/baselines/{n}/comparison`), scostamenti in **minuti lavorativi del
  calendario di progetto** (positivo = in ritardo):
  - scostamento inizio, fine, durata per attività;
  - attività in ritardo (foglie con fine successiva alla baseline);
  - slittamento della consegna = fine progetto corrente − fine progetto in baseline;
  - avanzamento atteso alla data di stato (oggi) = quota di durata lavorativa della baseline già trascorsa;
    variazione = avanzamento reale − atteso (per attività e, ponderato, per progetto);
  - attività aggiunte dopo la baseline (conteggio).
- Le attività eliminate escono anche dalle baseline; quelle nuove non hanno valori di baseline.

## Avvisi

| Codice | Significato |
|---|---|
| `LINK_VIOLATED` | Attività fissata (manuale/completata/iniziata/MSO/MFO) che non rispetta un collegamento |
| `CONSTRAINT_CONFLICT` | Vincolo SNLT/FNLT (o SNET/FNET a ritroso) non rispettabile per i collegamenti |
| `LINK_IGNORED` | Collegamento FF/SF verso un riepilogo (ad es. dopo un cambio di gerarchia): ignorato |
| `DEADLINE_EXCEEDED` | In avanti: la fine calcolata supera la «fine prevista» del progetto |
| `START_BEFORE_PROJECT` | A ritroso: per rispettare la consegna si dovrebbe iniziare prima dell'inizio previsto |
| `NO_FINISH_DATE` | A ritroso senza fine prevista: si usa la pianificazione in avanti |

## Limiti attuali

- Le dipendenze sono interne al singolo progetto.
- Le date dei riepiloghi sono sempre calcolate (nessun override manuale).
- Margine libero non esposto come campo (usato internamente per ALAP).
- Data di stato per l'avanzamento atteso = oggi (parametro `status_date` disponibile nell'API).
