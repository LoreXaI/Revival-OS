# Che cosa trasferire dai sistemi a tempo vincolato?

**SCHED-R7 · Ricognizione per Revival OS e Revival Cluster.** Tre idee si prestano a un confronto economico sul TS-419P+. Limitare il lavoro di una ripresa, separare il rilascio dal completamento e rendere visibili i rinvii. Sono ipotesi da confrontare col comportamento nativo. I precedenti spaziali non qualificano il NAS per requisiti real-time.

[Quaderno SCHED-01](sched01.md) · [Ritmo e costo](sched01-ritmo.md) · [Avanzamento minimo](sched01-servizi.md#politica)

## Cosa succede dopo un ciclo in ritardo?

| Precedente documentato | Trasferimento ipotizzato | Come scartarlo |
|---|---|---|
| [Regulator Manager di RTEMS](https://docs.rtems.org/doxygen/main/group__RegulatorAPI.html) separa buffer disponibili, periodo e massimo di messaggi consegnati per periodo | Su un backlog di richieste variabili affiancare al credito in settori un tetto alle operazioni per ripresa. Misurare anche il costo fisso di ogni richiesta | A pari settore e fase, il doppio tetto può sottoutilizzare il dispositivo con richieste piccole. Escluderlo se crescono risvegli e arretrati senza un vantaggio di coda |
| [NASA F´, Rate Groups](https://fprime.jpl.nasa.gov/latest/docs/user-manual/design-patterns/rate-group/) deriva frequenze diverse da una sorgente e riconosce lo slittamento del gruppo quando il ciclo precedente non è concluso | Contare le occasioni mancate e l'età del lavoro ancora utile. Per una fotografia facoltativa identica può bastare la più recente. Una scrittura o un obbligo di copertura conservano identità e stato | Se il lavoro è asincrono, un gruppo puntuale può lasciare una coda crescente. Misurare l'ultima consegna e lo svuotamento |
| [NASA cFS SCH](https://github.com/nasa/SCH) dispone messaggi del bus software in slot temporali | Sfasare attività periodiche già esistenti, tenendo costanti numero di attivazioni, scadenze e dose | Se la fase deriva col carico o cambia solo la posizione del picco, lo schema fisso non dà una garanzia. Verificare anche partenze simultanee dopo una pausa |
| [Sistemi a criticità mista e cambi di modo](https://www.cs.york.ac.uk/rts/publications/Burns2014c.html) | In sovraccarico ridurre nuove ammissioni differibili, preservare protezioni, completamenti e recupero. Definire rientro e debito espliciti | Escludere oscillazione fra stati, dipendenza da telemetria scaduta, perdita di copertura o starvation. P0–P5 non costituiscono una prova formale di schedulabilità |

**Esempio aritmetico, senza misura nuova.** Con 32 MiB/s nominali e 100 Hz, 25 tick maturano 8 MiB prima di applicare i tetti. Se il produttore resta fermo per 250 ms, il credito illimitato potrebbe autorizzarli tutti alla ripresa. Con tetto di credito il riporto recuperabile è limitato. Con un massimo di operazioni occorre conoscere anche la dimensione delle richieste. Otto operazioni da 4 KiB e otto da 64 KiB differiscono di sedici volte per volume. Confrontare credito solo, tetto solo ed entrambi sullo stesso ritardo. Separare le richieste già impegnate, il credito scaduto e il lavoro ancora dovuto. Un limite all'anticipo non cancella il lavoro.

## Quali risorse possono essere indipendenti?

I riferimenti ESA per [LEON e processori spaziali](https://www.esa.int/articles/microprocessors) vanno letti insieme alle configurazioni effettive. [GR712RC](https://www.gaisler.com/products/gr712rc) ha due LEON3FT e [GR740](https://www.gaisler.com/products/gr740) quattro LEON4FT. Questi esempi SPARC V8 differiscono dal Kirkwood a core singolo. Prima di attribuire lavoro a un esecutore separato distinguere disponibilità di core, bus, memoria e periferiche condivise.

La [capacità eterogenea in Linux](https://docs.kernel.org/scheduler/sched-capacity.html) riguarda CPU con capacità differenti. Per Revival è utile chiedersi quale unità di lavoro normalizzare. CESA, XOR e DMA hanno tempi di attesa, preparazione e completamento sul core. Una coda motore vuota con CPU satura può dipendere dal costo di preparazione. Una CPU meno occupata con motore sempre pieno può semplicemente spostare l'attesa. Confrontare CPU per MiB, occupazione del motore, tempo prima del callback, memoria trattenuta e servizio concorrente.

## Cosa conservare per Revival Cluster?

[SpaceFibre](https://www.star-dundee.com/spacefibre/getting-started/spacefibre-quality-of-service/) combina canali virtuali, priorità, assegnazione di banda e temporizzazione. L'analogia utile è isolare le code prima della risorsa condivisa. Su Ethernet ordinaria il NAS controlla i propri produttori, senza garanzia sulle code dello switch o del client. Confrontare congestione su uscita comune e uscite distinte prima di proporre budget per flusso.

[dmClock](https://www.usenix.org/legacy/event/osdi10/tech/full_papers/Gulati.pdf) affronta l'allocazione distribuita. Per un eventuale cluster distinguere la prenotazione globale dalla capacità effettivamente ottenuta presso ogni nodo. Conservare identità del lavoro, origine, periodo di validità, credito già assegnato, completamento e unità. Tre controlli sono decisivi.

- Un messaggio ripetuto o giunto fuori ordine non deve assegnare due volte lo stesso credito.
- Un nodo lento o isolato non deve bloccare il rilascio di risorse locali. Con un coordinatore assente resta valido il comportamento locale sicuro.
- Un confronto tra nodi deve riportare l'incertezza degli orologi. Se supera il ritardo studiato, usare dipendenze fra eventi e durate locali.

Il confronto è concettuale. Mancano misure di sincronizzazione, costo del coordinamento e affidabilità tra nodi. Non si introduce alcuna dipendenza di rete per il funzionamento del NAS.
