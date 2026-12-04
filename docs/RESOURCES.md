# Risorse, carico e livellamento

Implementazione: `backend/app/services/assignments.py`, `resource_load.py`, `leveling.py`.
Test: `backend/tests/test_resources.py`.

## Risorse

Tipologie: persona, macchina, reparto, centro di lavoro, fornitore, altro.

| Campo | Significato |
|---|---|
| Capacità (unità) | 100% = una unità a tempo pieno; un reparto di 3 persone = 300% |
| Efficienza | coefficiente di disponibilità (90% = 10% del tempo non produttivo) |
| Calendario | calendario della risorsa (predefinito se vuoto): orari, festività, chiusure, turni |
| Costo orario | facoltativo; costo assegnazione = ore × costo orario |
| Attiva | le risorse non attive non sono assegnabili a nuove attività e non compaiono nel carico (salvo filtro) |

**Ore disponibili in un giorno = ore lavorative del calendario della risorsa × capacità × efficienza.**

Una risorsa assegnata ad attività non si elimina: si disattiva (eliminazione bloccata, nessun dato perso).

## Assegnazioni

- Si assegnano risorse solo alle attività di dettaglio (non ai riepiloghi), dalla scheda «Risorse» dei dettagli
  attività o con doppio clic sulla colonna «Risorse» del Gantt.
- **Unità fisse** (comportamento predefinito di MS Project): `ore = durata lavorativa dell'attività × unità`.
  Se si inseriscono le ore, l'unità viene ricavata (`unità = ore / durata`). Allungando l'attività le ore
  crescono; le unità restano invariate. Le ore sono ricalcolate a ogni ripianificazione.
- Attività in tempo trascorso (`gt`): le ore sono quelle lavorative del calendario della risorsa nell'arco
  dell'attività × unità.
- Le date dell'assegnazione coincidono con quelle dell'attività.
- La pianificazione delle date usa il calendario dell'attività/progetto; il calendario della risorsa determina
  la sua disponibilità (un'attività che lavora in un giorno non lavorativo della risorsa genera sovraccarico).
- Duplicazione, copia/incolla e creazione da modello copiano anche le assegnazioni. Le baseline salvano il
  carico previsto (ore e unità per attività e risorsa).

## Carico

- Ore assegnate in un giorno = unità × minuti lavorativi dell'attività in quel giorno / 60.
- Si considerano le attività non annullate di **tutte** le commesse non archiviate e non modelli: i conflitti
  tra commesse diverse sono visibili.
- **Sovraccarico** in un giorno: assegnate > disponibili (tolleranza 0,01 h). Per settimana/mese si mostrano
  totale disponibile, totale assegnato, saturazione media, ore e giorni di sovraccarico: una cella è rossa se
  contiene anche un solo giorno sovraccarico, anche quando la media è bassa.
- **Inattività**: periodi con disponibilità ma nessuna ora assegnata (colore azzurro chiaro).
- Nel Gantt le attività che lavorano in giorni di sovraccarico di una loro risorsa hanno l'icona rossa con le
  persone nella colonna indicatori; il dettaglio è nel tooltip.
- Il dettaglio giornaliero (clic su una cella) elenca le attività che generano il carico, con collegamento al
  Gantt della commessa.

## Livellamento assistito

Nulla viene spostato senza approvazione. Ogni proposta mostra: attività, inizio attuale e proposto, ritardo,
margine totale, se è critica o già vincolata, effetto sulla fine del progetto.

1. **Episodi**: giorni di sovraccarico di una risorsa, da una data di stato (oggi) a un orizzonte; due giorni
   sono nello stesso episodio se tra loro ci sono solo giorni non lavorativi per la risorsa.
2. **Attività spostabili**: automatiche, non iniziate (0%, senza inizio effettivo), non completate/annullate,
   senza vincolo a data fissa (MSO/MFO), di progetti pianificati in avanti. Le altre sono elencate come motivo
   quando nessuna proposta è possibile.
3. **Data proposta**: il primo inizio successivo all'attuale (a passi di un giorno lavorativo, fino a 365 giorni)
   in cui *tutte* le risorse dell'attività hanno capacità sufficiente per l'intera durata, tenendo fermo il
   resto del carico.
4. **Effetto sulla consegna**: ricalcolo «what-if» del progetto con il vincolo alla data proposta; se i
   predecessori spingono oltre, la proposta riporta la data effettiva con una nota.
5. **Ordinamento** dei candidati: prima con data utile, poi non critici, minor slittamento della consegna,
   maggior margine, priorità più bassa, minor ritardo. Si mostrano i primi 3 per episodio.
6. **Approvazione**: imposta il vincolo «Non iniziare prima di» alla data proposta e ripianifica. Le proposte
   vengono ricalcolate, perché ognuna è calcolata sul piano attuale e lo spostamento può far slittare successori
   che usano altre risorse.
7. **Sovraccarico strutturale**: se un'attività da sola chiede più unità di quelle disponibili (capacità ×
   efficienza), nessuno spostamento basta: la proposta lo dice esplicitamente e suggerisce di ridurre le unità o
   aumentare la capacità.

Limiti: il livellamento non divide le attività, non riduce le unità e non anticipa attività; non considera i
progetti pianificati a ritroso.
