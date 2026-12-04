# SPECIFICA DI PROGETTO — Project & Production Planner

## Istruzioni per Claude Code

Agisci come **software architect, senior full-stack developer e product engineer**. Devi progettare e sviluppare un'applicazione realmente funzionante, robusta e utilizzabile per la pianificazione e programmazione di progetti, commesse e attività produttive complesse.

Non realizzare una semplice demo o un mockup. Le funzionalità principali devono essere operative, i dati devono essere persistenti e le operazioni di pianificazione devono essere coerenti.

Prima di scrivere codice:
1. Analizza questa specifica.
2. Proponi un'architettura tecnica concreta e una roadmap per fasi.
3. Crea `PLAN.md` con attività, dipendenze e criteri di completamento.
4. Crea `README.md` con istruzioni di installazione, avvio, backup e ripristino.
5. Procedi con lo sviluppo per incrementi funzionanti, senza tentare di implementare tutto in un unico passaggio.
6. Dopo ogni fase esegui test automatici e correggi gli errori prima di proseguire.
7. Non lasciare pulsanti fittizi, dati dimostrativi permanenti o funzionalità dichiarate ma non implementate.
8. Se una decisione non è specificata, scegli la soluzione più semplice, affidabile e manutenibile e documentala. Non bloccare lo sviluppo per dettagli secondari.

---

# 1. Visione e obiettivo

Realizzare un'applicazione personale di **Project Management, Gantt e Production Planning**, ispirata a Microsoft Project, con funzionalità adatte alla gestione di:

- Progetti articolati in fasi, attività e sottoattività.
- Commesse industriali e ordini di produzione.
- Pianificazione temporale e riprogrammazione.
- Dipendenze tra attività e percorso critico.
- Risorse, persone, macchine e centri di lavoro.
- Materiali, distinta base, fabbisogni e approvvigionamenti.
- Capacità produttiva e carichi di lavoro.
- Avanzamento, ritardi, scostamenti e KPI.
- Pianificazione agile e gestione delle priorità.

L'applicazione sarà inizialmente utilizzata da una sola persona. **Non sviluppare funzionalità multiutente, ruoli complessi, SaaS, abbonamenti o distribuzione pubblica**, salvo che diventino indispensabili in futuro.

L'obiettivo è ottenere uno strumento professionale per gestire sia un progetto tradizionale sia una commessa produttiva, mantenendo un'unica base dati.

## Principi di prodotto

1. **Pianificazione integrata:** tempi, risorse e materiali devono essere collegati.
2. **Modifiche controllate:** cambiare una data o una durata deve aggiornare in modo coerente le attività dipendenti, senza sovrascrivere dati silenziosamente.
3. **Visibilità immediata:** ritardi, conflitti, materiali mancanti e sovraccarichi devono essere evidenti.
4. **Flessibilità:** possibilità di pianificare manualmente o con calcolo automatico.
5. **Tracciabilità:** conservare baseline e storico delle modifiche importanti.
6. **Usabilità:** interfaccia rapida, chiara, densa di informazioni ma non caotica.
7. **Offline-first:** l'applicazione deve funzionare localmente senza necessità di connessione Internet.

---

# 2. Architettura e tecnologie consigliate

Scegli una soluzione stabile, documentata e con licenze compatibili con l'uso personale.

### Stack proposto

- **Frontend:** React + TypeScript + Vite.
- **UI:** componenti moderni e accessibili, con layout responsive principalmente desktop.
- **Backend:** Python + FastAPI.
- **Database:** SQLite locale con SQLAlchemy e migrazioni Alembic.
- **Validazione:** Pydantic lato API e validazione coerente lato frontend.
- **Grafici:** libreria Gantt selezionata dopo aver verificato funzionalità, manutenzione e licenza. Se necessario, sviluppare una vista Gantt personalizzata.
- **Test backend:** pytest.
- **Test frontend:** Vitest e test dei componenti; Playwright per i flussi end-to-end principali.
- **Confezionamento iniziale:** avvio locale tramite script. Valutare Docker Compose solo se semplifica davvero l'installazione.

Non introdurre servizi cloud o dipendenze a pagamento. Non scegliere una libreria Gantt senza verificare prima che supporti le interazioni richieste e che la licenza sia adatta.

### Requisiti tecnici

- Separazione netta tra frontend, API, logica di pianificazione e accesso ai dati.
- API documentate automaticamente con OpenAPI/Swagger.
- Date e orari gestiti in modo coerente; distinguere date di calendario e durata lavorativa.
- Calcoli di pianificazione eseguiti nel backend, non duplicati in modo divergente nel frontend.
- Database versionato tramite migrazioni.
- Gestione degli errori chiara e log applicativi.
- Nessun dato di progetto deve andare perso in caso di chiusura improvvisa dell'app.
- Backup e ripristino del database semplici e verificabili.

---

# 3. Struttura generale dell'applicazione

L'interfaccia deve avere una sidebar di navigazione e un'area di lavoro principale.

## Sezioni principali

1. **Dashboard**
2. **Progetti e commesse**
3. **Gantt / Pianificazione**
4. **Attività e WBS**
5. **Risorse e capacità**
6. **Materiali e approvvigionamenti**
7. **Produzione / Centri di lavoro**
8. **Agile / Kanban**
9. **Report e KPI**
10. **Impostazioni e archivio**

La navigazione deve consentire di passare rapidamente da una commessa alla relativa pianificazione, materiali, risorse e avanzamento.

## Dashboard

Mostrare almeno:

- Progetti/commesse attivi.
- Attività in ritardo.
- Attività in scadenza nei prossimi 7 e 30 giorni.
- Milestone imminenti.
- Commesse a rischio.
- Materiali mancanti o in ritardo.
- Risorse sovraccariche.
- Avanzamento complessivo dei progetti.
- Carico di lavoro per settimana.
- Ultime modifiche.

I KPI devono essere cliccabili e portare alla lista filtrata che li genera.

---

# 4. Gestione progetti e commesse

Ogni progetto/commessa deve avere una scheda anagrafica.

## Campi principali

- Codice univoco.
- Nome progetto/commessa.
- Cliente (facoltativo).
- Descrizione.
- Responsabile (testo libero, dato che l'app è personale).
- Data inizio prevista.
- Data fine prevista.
- Data inizio effettiva.
- Data fine effettiva.
- Priorità: bassa, normale, alta, urgente.
- Stato: bozza, pianificato, in corso, sospeso, completato, annullato.
- Tipologia: progetto, commessa produttiva, manutenzione, altro.
- Budget/costo previsto (facoltativo).
- Note e allegati (se implementabili in modo semplice).
- Colore identificativo.

Funzionalità:
- Creazione, modifica, duplicazione e archiviazione.
- Ricerca per codice e nome.
- Filtri per stato, priorità, cliente e periodo.
- Possibilità di creare un progetto da un modello.
- Possibilità di collegare più ordini/commesse a un progetto principale, se utile.

Non cancellare definitivamente una commessa con un semplice clic: prevedere conferma e preferire l'archiviazione.

---

# 5. Struttura attività — WBS

Ogni progetto deve poter essere scomposto in una gerarchia di attività (Work Breakdown Structure).

Esempio:

- Commessa Alfa
  - 1. Ingegneria
    - 1.1 Analisi requisiti
    - 1.2 Progettazione
    - 1.3 Approvazione disegni
  - 2. Acquisti
    - 2.1 Richiesta offerte
    - 2.2 Emissione ordini
    - 2.3 Ricevimento materiali
  - 3. Produzione
    - 3.1 Preparazione
    - 3.2 Lavorazione
    - 3.3 Assemblaggio
  - 4. Collaudo
  - 5. Spedizione

## Campi attività

- ID univoco.
- Codice WBS generato automaticamente.
- Nome.
- Descrizione.
- Attività padre.
- Ordine di visualizzazione.
- Data inizio pianificata.
- Data fine pianificata.
- Durata.
- Durata residua.
- Avanzamento percentuale.
- Stato: non iniziata, in corso, bloccata, completata, annullata.
- Priorità.
- Tipo: attività, riepilogo, milestone.
- Modalità di pianificazione: manuale o automatica.
- Calendario applicato.
- Note.
- Responsabile/risorsa assegnata.
- Stima ore di lavoro.
- Data inizio effettiva e data fine effettiva.

Le attività riepilogative devono calcolare automaticamente inizio, fine e avanzamento a partire dalle sottoattività, salvo override esplicito e documentato.

Le milestone devono avere durata zero.

Consentire:
- Creazione e modifica inline.
- Duplicazione.
- Spostamento tramite drag and drop nella gerarchia.
- Rientro e rientro inverso.
- Ordinamento.
- Eliminazione con conferma.
- Copia/incolla di attività.
- Modifica multipla dei campi selezionati.
- Espansione e compressione dei livelli WBS.

---

# 6. Motore di pianificazione e dipendenze

Questa è una delle componenti più importanti: non deve essere un semplice calendario grafico.

## Tipi di dipendenza

Supportare i quattro tipi standard:

- **FS — Finish to Start:** l'attività B inizia dopo la fine di A.
- **SS — Start to Start:** B inizia quando inizia A, eventualmente con ritardo.
- **FF — Finish to Finish:** B termina quando termina A, eventualmente con ritardo.
- **SF — Start to Finish:** B termina in funzione dell'inizio di A.

Ogni dipendenza deve supportare un lag/lead (anticipo o ritardo), espresso in tempo lavorativo.

Mostrare graficamente i collegamenti nel Gantt.

## Regole di pianificazione

- Calcolo delle date in base a durata, calendario e dipendenze.
- Ricalcolo delle attività successive quando cambia un'attività predecessore.
- Possibilità di vincoli: il prima possibile, il più tardi possibile, non iniziare prima di, non finire dopo, data fissa.
- Rilevamento dei cicli nelle dipendenze e blocco delle relazioni non valide.
- Avvisi in caso di vincoli incompatibili.
- Supporto a pianificazione a ritroso partendo da una data di consegna.
- Supporto a pianificazione in avanti partendo da una data di inizio.
- Distinzione tra durata trascorsa e durata lavorativa.
- Weekend e festività esclusi secondo il calendario.
- Attività manuali non devono essere spostate automaticamente senza avviso.

## Percorso critico

Implementare il calcolo del Critical Path Method (CPM):

- Early Start / Early Finish.
- Late Start / Late Finish.
- Total Float.
- Evidenziazione del percorso critico nel Gantt.
- Aggiornamento dopo ogni modifica rilevante.

I risultati devono essere testati su casi con dipendenze multiple, lag, calendari e milestone.

## Baseline

Permettere di salvare una o più baseline di progetto:

- Date pianificate iniziali.
- Durate iniziali.
- Date di milestone.
- Eventuale carico risorse previsto.

Confrontare piano attuale e baseline mostrando:
- Scostamento in giorni lavorativi.
- Attività in ritardo rispetto al piano iniziale.
- Slittamento della consegna finale.
- Variazione dell'avanzamento.

Non sovrascrivere una baseline esistente senza conferma.

---

# 7. Vista Gantt — esperienza centrale

Il Gantt deve essere il cuore dell'applicazione e deve offrire un'esperienza vicina a Microsoft Project.

## Layout

- Tabella attività a sinistra.
- Timeline a destra.
- Intestazione temporale navigabile.
- Sincronizzazione verticale tra tabella e timeline.
- Zoom: ore/giorni, settimane, mesi, trimestri e anni, dove sensato.
- Scroll orizzontale e verticale.
- Linea verticale della data odierna.
- Evidenziazione weekend e giorni non lavorativi.
- Barre di attività con avanzamento interno.
- Milestone a forma di rombo.
- Attività riepilogative.
- Collegamenti tra predecessori e successori.
- Percorso critico evidenziato.
- Baseline visualizzabile sotto o accanto alla barra corrente.

## Interazioni

- Drag della barra per spostare un'attività.
- Drag dei bordi per modificare la durata.
- Drag per creare dipendenze tra attività.
- Modifica delle date direttamente dalla tabella.
- Selezione multipla.
- Tooltip con date, durata, avanzamento, risorse e stato.
- Menu contestuale per le operazioni frequenti.
- Filtri e ordinamento.
- Possibilità di nascondere colonne.
- Colonne configurabili e larghezza regolabile.
- Salvataggio delle preferenze di visualizzazione localmente.

Ogni interazione deve aggiornare i dati reali tramite API e gestire eventuali errori. Il drag and drop non deve modificare soltanto la rappresentazione grafica.

## Viste aggiuntive

- Gantt di singola commessa.
- Gantt generale con più commesse.
- Vista milestone.
- Vista calendario.
- Vista elenco attività.

Il Gantt generale deve consentire di individuare sovrapposizioni e conflitti tra commesse.

---

# 8. Calendari di lavoro

Implementare calendari configurabili.

## Calendario standard

Prevedere un calendario iniziale modificabile:
- Lunedì–venerdì lavorativi.
- Orario configurabile, ad esempio 08:00–12:00 e 13:00–17:00.
- Sabato e domenica non lavorativi.
- Festività configurabili.
- Chiusure aziendali configurabili.

Supportare:
- Calendario generale.
- Calendario specifico di una risorsa.
- Calendario specifico di un centro di lavoro.
- Eccezioni e turni speciali.

Il motore deve usare il calendario corretto nel calcolo delle date.

---

# 9. Risorse, persone e capacità

Le risorse possono essere persone, macchine, reparti, fornitori o centri di lavoro.

## Anagrafica risorse

Campi:
- Codice.
- Nome.
- Tipologia: persona, macchina, reparto, centro di lavoro, fornitore, altro.
- Descrizione.
- Capacità disponibile (ore/giorno o unità/giorno).
- Calendario associato.
- Costo orario (facoltativo).
- Efficienza/coefficiente di disponibilità (facoltativo).
- Stato attivo/non attivo.
- Note.

## Assegnazioni

Ogni attività può avere una o più risorse assegnate, con:
- Unità/percentuale di allocazione.
- Ore previste.
- Data inizio e fine assegnazione.
- Ruolo nella attività.

## Carico risorse

Creare una vista che mostri:
- Ore disponibili.
- Ore assegnate.
- Percentuale di saturazione.
- Sovraccarico.
- Periodi di inattività.
- Carico per giorno, settimana e mese.

Evidenziare i conflitti quando una risorsa supera la capacità disponibile.

## Livellamento risorse

Prevedere una prima versione controllata:
- Individuare sovraccarichi.
- Proporre attività spostabili.
- Mostrare l'impatto sulla data di consegna.
- Consentire all'utente di approvare o rifiutare ogni proposta.

Non spostare automaticamente attività critiche o vincolate senza consenso. Non implementare un algoritmo opaco: le regole devono essere leggibili e documentate.

---

# 10. Materiali, distinta base e approvvigionamenti

Questa sezione deve rendere l'applicazione adatta alla gestione delle commesse industriali.

## Anagrafica materiali

Campi:
- Codice articolo.
- Descrizione.
- Categoria.
- Unità di misura (pz, kg, m, m², l, ecc.).
- Fornitore preferenziale.
- Lead time di approvvigionamento in giorni lavorativi.
- Scorta disponibile.
- Scorta minima.
- Costo unitario.
- Note.
- Stato attivo/non attivo.

Gestire correttamente unità di misura e quantità decimali.

## Distinta base / fabbisogno

Consentire di associare a:
- Un progetto.
- Una commessa.
- Una specifica attività.
- Un ordine di produzione.

Ogni riga deve contenere:
- Materiale.
- Quantità richiesta.
- Unità di misura.
- Data in cui il materiale serve.
- Quantità già disponibile.
- Quantità da acquistare.
- Eventuale fornitore.
- Note.

Prevedere distinte base multilivello in una fase successiva, senza complicare inutilmente la prima versione.

## Approvvigionamenti

Gestire:
- Richiesta di acquisto.
- Ordine emesso.
- Fornitore.
- Data ordine.
- Data consegna prevista.
- Data consegna effettiva.
- Quantità ordinata.
- Quantità ricevuta.
- Stato: da richiedere, richiesto, ordinato, parzialmente ricevuto, ricevuto, annullato.
- Riferimento alla commessa e al materiale.

## Integrazione con la pianificazione

Funzionalità obbligatorie:
- Calcolo del fabbisogno netto = fabbisogno lordo meno disponibilità utilizzabile.
- Individuazione materiali mancanti.
- Calcolo della data ultima utile di ordine in base alla data di necessità e al lead time.
- Avviso se la data prevista di consegna materiale è successiva alla data di necessità.
- Evidenziazione nel Gantt delle attività bloccate da materiali mancanti.
- Possibilità di visualizzare la disponibilità materiale per commessa e per periodo.
- Distinzione tra materiale disponibile a magazzino, già impegnato e in arrivo.

Non considerare automaticamente tutta la giacenza disponibile se è già impegnata su altre commesse.

---

# 11. Produzione e cicli di lavorazione

Prevedere una struttura che consenta di descrivere il ciclo produttivo di un prodotto o di una commessa.

## Fasi e operazioni

Ogni ciclo può contenere:
- Sequenza.
- Operazione.
- Centro di lavoro.
- Tempo di attrezzaggio.
- Tempo unitario.
- Quantità da produrre.
- Tempo totale stimato.
- Tempo effettivo.
- Lotto.
- Eventuali operazioni precedenti.
- Materiali necessari.

Calcolo indicativo:
`Tempo totale = tempo di attrezzaggio + (tempo unitario × quantità)`

Supportare calendari e capacità dei centri di lavoro.

## Programmazione

- Visualizzazione delle operazioni sui centri di lavoro.
- Carico macchina per periodo.
- Individuazione dei colli di bottiglia.
- Evidenziazione di sovrapposizioni.
- Possibilità di riprogrammare un'operazione.
- Collegamento delle operazioni alle attività Gantt.
- Avanzamento quantità prodotta rispetto alla quantità pianificata.

La schedulazione automatica avanzata dei macchinari può essere una fase successiva: nella prima versione devono funzionare almeno assegnazione, capacità, conflitti e riprogrammazione manuale assistita.

---

# 12. Pianificazione agile e Kanban

L'app deve permettere anche una gestione agile, senza forzare ogni attività in una pianificazione rigida.

## Kanban

Colonne iniziali:
- Backlog.
- Da fare.
- In corso.
- In attesa / bloccata.
- Da verificare.
- Completata.

Consentire:
- Drag and drop delle card.
- Priorità.
- Scadenza.
- Stima.
- Responsabile/risorsa.
- Etichette.
- Note.
- Collegamento a progetto, commessa e attività Gantt.

## Sprint e pianificazione breve

Prevedere:
- Creazione sprint con data inizio e fine.
- Assegnazione attività allo sprint.
- Obiettivo sprint.
- Stima del carico.
- Avanzamento sprint.
- Attività non completate da ripianificare.

Un'attività collegata al Gantt deve mantenere un collegamento coerente con la card Kanban: evitare duplicazioni indipendenti dei dati.

---

# 13. Avanzamento e controllo

Ogni attività deve poter essere aggiornata con:
- Percentuale completamento.
- Ore effettive.
- Data effettiva di inizio.
- Data effettiva di fine.
- Quantità prodotta, se applicabile.
- Note di avanzamento.
- Motivo del ritardo/blocco.

Prevedere una vista di controllo che confronti:
- Pianificato vs effettivo.
- Avanzamento previsto vs reale.
- Durata prevista vs effettiva.
- Costo previsto vs effettivo, se valorizzato.
- Data consegna prevista vs data consegna aggiornata.

L'avanzamento delle attività riepilogative deve essere calcolato con un criterio dichiarato e coerente (preferibilmente ponderato per durata o lavoro previsto, non una semplice media delle percentuali).

---

# 14. Report e KPI

Creare report filtrabili per progetto, commessa e periodo.

KPI iniziali:
- Percentuale avanzamento.
- Attività completate / totali.
- Attività in ritardo.
- Giorni di ritardo.
- Slittamento previsto della consegna.
- Milestone rispettate.
- Saturazione risorse.
- Ore pianificate e consuntivate.
- Materiali mancanti.
- Valore degli acquisti previsti, se disponibile.
- Carico per centro di lavoro.

Prevedere esportazione:
- Excel (.xlsx) per attività, risorse, materiali e report.
- CSV per dati tabellari.
- PDF per report e stampa Gantt, se tecnicamente sostenibile.

Le esportazioni devono contenere dati reali e intestazioni comprensibili.

---

# 15. Importazione, esportazione e interoperabilità

Funzionalità importanti:
- Importazione attività da Excel/CSV tramite mappatura colonne.
- Esportazione attività e pianificazione.
- Esportazione/importazione di un formato progetto proprietario documentato (JSON).
- Backup completo del database.
- Ripristino da backup con conferma e verifica.

Valutare l'importazione/esportazione Microsoft Project tramite XML solo dopo che il modello dati e il motore di pianificazione sono stabili. Non dichiarare compatibilità con file `.mpp` se non è realmente implementata e testata.

---

# 16. Storico, audit e sicurezza locale

Anche se l'app è mono-utente, i dati devono essere protetti da errori operativi.

- Storico delle modifiche principali a date, durate, dipendenze, risorse e materiali.
- Registrazione di data/ora e descrizione della modifica.
- Possibilità di annullare le modifiche recenti dove sicuro.
- Conferma per eliminazioni e operazioni massive.
- Backup manuale e automatico configurabile.
- Verifica integrità del backup.
- Ripristino guidato.
- Nessuna trasmissione di dati a servizi esterni.
- Non inserire credenziali o segreti nel codice.
- Validazione lato backend di tutti i dati ricevuti.

---

# 17. UX e qualità dell'interfaccia

L'interfaccia deve avere un aspetto professionale, simile a un software gestionale desktop moderno.

Linee guida:
- Desktop-first, con supporto almeno per risoluzioni comuni da laptop.
- Sidebar compatta.
- Barra superiore con nome progetto/commessa, ricerca e azioni principali.
- Tabelle dense ma leggibili.
- Colonne ridimensionabili e ordinabili.
- Filtri persistenti.
- Modifica inline dove utile.
- Scorciatoie da tastiera per le operazioni frequenti, se sostenibili.
- Conferme per azioni distruttive.
- Stati vuoti con istruzioni utili.
- Messaggi di errore comprensibili.
- Nessun elemento puramente decorativo che sembri interattivo.

Usare formati italiani:
- Date `gg/mm/aaaa`.
- Numeri con convenzioni italiane.
- Valuta EUR, configurabile.
- Lingua iniziale italiana.

---

# 18. Modello dati — indicazione iniziale

Progettare un modello relazionale normalizzato, evitando una singola tabella enorme.

Entità indicative:
- `Project`
- `Task`
- `TaskDependency`
- `Calendar`
- `CalendarException`
- `Resource`
- `ResourceAssignment`
- `Baseline`
- `Material`
- `BillOfMaterialLine`
- `InventoryTransaction` o struttura equivalente per disponibilità e impegni
- `PurchaseOrder`
- `PurchaseOrderLine`
- `WorkCenter`
- `Routing`
- `RoutingOperation`
- `Sprint`
- `Label`
- `TaskLabel`
- `ProgressLog`
- `ChangeLog`
- `Attachment` (facoltativo)

Definire chiavi, relazioni, indici, vincoli e regole di cancellazione. Usare transazioni database nelle operazioni che aggiornano più entità correlate.

Non implementare tutte le entità al primo giorno: introdurle quando richieste dalla roadmap.

---

# 19. Regole di correttezza e casi limite

Il sistema deve gestire esplicitamente:
- Attività senza predecessori.
- Più predecessori e successori.
- Dipendenze cicliche.
- Milestone.
- Attività riepilogative.
- Attività manuali e automatiche.
- Giorni festivi e calendari diversi.
- Durate inferiori a una giornata.
- Lag e lead.
- Risorse con disponibilità parziale.
- Materiali impegnati su più commesse.
- Consegne parziali.
- Modifiche a una commessa già avviata.
- Attività completate che non devono essere spostate automaticamente.
- Date effettive diverse da quelle pianificate.
- Quantità e unità di misura decimali.

Definire chiaramente cosa succede quando l'utente modifica durata, data inizio, data fine o predecessore. Evitare risultati sorprendenti.

---

# 20. Roadmap di sviluppo

Sviluppare per fasi. Ogni fase deve lasciare un'applicazione avviabile e verificabile.

## Fase 0 — Fondamenta
- Struttura repository.
- Backend FastAPI.
- Frontend React/TypeScript.
- Database SQLite e migrazioni.
- Layout base e navigazione.
- Script di avvio.
- README.
- Test iniziali.

**Criterio di completamento:** app avviabile localmente, database persistente, API documentate.

## Fase 1 — Progetti, attività e Gantt MVP
- CRUD progetti.
- Gerarchia WBS.
- Attività e milestone.
- Calendario standard.
- Dipendenze FS, SS, FF, SF con lag/lead.
- Gantt interattivo.
- Ricalcolo date.
- Validazione cicli.
- Filtri e ricerca.

**Criterio di completamento:** creare una commessa articolata, pianificarla, collegare attività e riprogrammare il piano dal Gantt.

## Fase 2 — Motore avanzato
- CPM e percorso critico.
- Vincoli.
- Pianificazione in avanti e a ritroso.
- Baseline.
- Scostamenti.
- Calendari multipli.

**Criterio di completamento:** calcoli verificati con test automatici e confronto tra baseline e piano corrente.

## Fase 3 — Risorse e capacità
- Anagrafica risorse.
- Assegnazioni.
- Carico risorse.
- Sovraccarichi.
- Livellamento assistito.

**Criterio di completamento:** individuare e gestire conflitti di capacità.

## Fase 4 — Materiali e acquisti
- Anagrafica materiali.
- Fabbisogni.
- Giacenze e impegni.
- Ordini di acquisto.
- Lead time.
- Materiali mancanti collegati al Gantt.

**Criterio di completamento:** individuare quali attività sono a rischio per indisponibilità dei materiali e quando ordinare.

## Fase 5 — Produzione e agile
- Centri di lavoro.
- Cicli/operazioni.
- Tempi di lavorazione.
- Kanban.
- Sprint.
- Collegamenti tra Kanban, Gantt e produzione.

## Fase 6 — Reporting e robustezza
- Dashboard KPI.
- Report.
- Import/export Excel e CSV.
- Backup e ripristino.
- Storico modifiche.
- Test end-to-end.
- Ottimizzazione UX e prestazioni.

Non iniziare le fasi successive se la fase corrente presenta bug bloccanti o dati incoerenti.

---

# 21. Criteri di accettazione complessivi

L'applicazione è considerata utilizzabile quando posso:

1. Creare una commessa e dividerla in decine o centinaia di attività gerarchiche.
2. Visualizzare e modificare tutte le attività in un Gantt interattivo.
3. Definire dipendenze tra attività e ottenere date coerenti.
4. Identificare percorso critico e slittamento della consegna.
5. Salvare una baseline e confrontarla con il piano aggiornato.
6. Assegnare persone, macchine o centri di lavoro.
7. Visualizzare carichi e sovraccarichi.
8. Inserire materiali, fabbisogni, giacenze e ordini.
9. Individuare materiali che impediscono l'avvio di un'attività.
10. Collegare approvvigionamenti e tempi di produzione alla pianificazione.
11. Gestire attività in modalità Kanban e sprint.
12. Consultare dashboard e report.
13. Chiudere e riaprire l'app senza perdere dati.
14. Fare un backup e ripristinare correttamente il progetto.
15. Usare l'app senza connessione Internet.

---

# 22. Prima attività richiesta a Claude Code

Non partire generando immediatamente tutte le funzionalità.

Per prima cosa:
1. Analizza la specifica e segnala eventuali contraddizioni tecniche.
2. Proponi la struttura delle cartelle.
3. Definisci il modello dati iniziale per Fase 0 e Fase 1.
4. Spiega come verranno gestiti dipendenze, calendari e ricalcolo date.
5. Seleziona la libreria Gantt e verifica la licenza.
6. Crea `PLAN.md` e `README.md`.
7. Avvia la Fase 0 e porta il progetto a uno stato funzionante.

Al termine di ogni fase:
- Esegui i test.
- Riporta cosa funziona.
- Riporta cosa manca.
- Elenca eventuali limitazioni.
- Aggiorna `PLAN.md`.
- Non dichiarare completato ciò che non è stato verificato.

**Priorità assoluta:** prima un motore di pianificazione affidabile e un Gantt realmente utilizzabile; poi risorse, materiali, acquisti e produzione. È preferibile avere poche funzionalità solide piuttosto che un gestionale enorme ma inaffidabile.
