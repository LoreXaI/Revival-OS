# LED verdi del TS-419P+ · guida per il responsabile B

**Preparazione offline, candidata 96.** La domanda è quale indicatore verde del
frontale reagisca all'attività di ciascuna porta 1 e 2 del 7042 su questo
esemplare. L'operatore annota i numeri serigrafati, con una foto di riferimento
o uno schizzo orientato se occorre. Restano aperti baia fisica del disco,
porte 3 e 4, revisione del backplane, LED rossi di errore e prese eSATA.
Un riscontro visivo isolato non abilita identificazioni automatiche o scelte
di membri. Vedi [mappa logica e limiti](../../../wiki/docs/testing/console-191.md).

## Cosa si riusa

Il [protocollo SATA-02](https://github.com/LoreXaI/Revival-OS/blob/83771aa/tools/kirkwood-sim/qk01/eth06/observer/sata/wake-protocol.md)
separava MD, partizioni e dischi interi durante una lettura dei metadati.
Qui si riprendono i cinque insiemi di contatori e gli intervalli su uptime di
[wake.py](https://github.com/LoreXaI/Revival-OS/blob/83771aa/tools/kirkwood-sim/qk01/eth06/observer/sata/wake.py).
Il nuovo profilo impone quantità e cadenza. La prova storica sul ferro
non dimostra la visibilità di questo ritmo. Il nuovo controllo PC rifiuta
anche settori in eccesso e contatori mancanti. Nessuna sonda permanente.

## Prima della finestra

1. B registra mandato monouso, operatore presente, guardiano indipendente,
   scadenza, build effettivamente avviata e identificativo del turno.
   Il guardiano deve poter interrompere il turno e impedire l'impulso
   successivo anche alla perdita del collegamento. Se manca questo presidio
   il turno resta chiuso. L'esempio PC non invia comandi.
2. Escludere altri operatori, client e automount del PC, trasferimenti,
   indicizzazione, manutenzioni, aggiornamenti, diagnostica e attività
   concorrenti. Conservare sorveglianza termica e protezioni ordinarie.
   Nessun cambio a metadati, array, configurazione, NOR, GPIO o dischi.
   Conservare la procedura di rientro per eventuali sospensioni lato PC.
3. Verificare RAID1 a due membri in sync, entrambi presenti, zero degradazione,
   nessun recupero, verifica, scrittura pendente o errore nuovo. Confermare
   UUID array, ruoli, partizioni attese, mount ext4 sano, servizi previsti,
   valutazione corrente e coerente di protezione normale, termica e ventola
   regolari. Conservare le ricevute private. Replicare i controlli ai bordi
   mediante il guardiano. Una generazione avanzata richiede la ricevuta
   corrispondente. Una misura mancante chiude il turno.
4. Associare ogni ruolo tramite sysfs alla partizione, al disco padre, alla
   sua sequenza di connessione, identità WWID univoca come in
   [storage-layout.c](../../../buildroot/full-system/storage-layout/storage-layout.c),
   ataN, port_no e funzione PCI 11ab:7042. Vincolare le impronte al boot.
   Usare solo dati già disponibili e due conferme native di rotazione recenti.
   Stato standby, incerto, troppo vecchio o identità mancante comportano rinvio.
   Non sollecitare SMART o risvegliare il disco per completare il controllo.
5. Separare le conferme dell'operatore dalla sequenza temporizzata.
   Eseguire prima la prova PC sotto riportata. Ammettere soltanto un lettore
   già verificato per la build, limitato alla partizione membro corretta,
   con apertura esclusivamente O_RDONLY e O_DIRECT, controllo del descrittore
   e scadenza. In assenza di tali garanzie fermarsi. Mai ripiegare su
   accessi bufferizzati o scrivere i byte letti su file.

## Sequenza per B

L'operatore guarda entrambi i LED verdi per tutto il turno senza conoscere
la porta richiesta. Registra separatamente la posizione per ogni gruppo
e qualsiasi lampo nei silenzi. Il guardiano registra su uptime del NAS i
bordi, gli esiti e gli istanti delle letture. Ogni intervallo comincia a
fine acquisizione del bordo precedente e termina all'inizio del successivo.

| Bordo finale | Azione nel tratto | Durata nominale |
| --- | --- | --- |
| start | Acquisizione iniziale | — |
| 1 | Quiete | 2 s |
| 2 | Impulso 1 sulla porta 1 | circa 0,8 s |
| 3 | Quiete lunga | 4 s |
| 4 | Impulso 2 sulla porta 2 | circa 0,8 s |
| 5 | Quiete | 2 s |
| 6 | Impulso 3 sulla porta 2 | circa 0,8 s |
| 7 | Quiete e controllo finale | 2 s |

Un impulso comprende otto letture dirette da 4 KiB, una ogni 100 ms.
Si leggono al massimo 96 KiB totali, con un solo membro attivo per volta.
Il disco può avere una cache propria. I contatori dimostrano richieste a
blocchi, senza attestare movimenti della testina o visibilità del LED.

**Arresto immediato.** Prima di proseguire B e il guardiano devono controllare
il tratto appena concluso. Durante un impulso sono ammesse esattamente otto
letture e 64 settori da 512 B sia sulla partizione sia sul padre. I due
numeri descrivono lo stesso lavoro. Tutti gli altri delta devono essere zero,
anche durante le pause. In caso di errore, ritardo, cambio identità, attività
estranea, perdita del guardiano, allarme o dubbio visivo, vietare altri
impulsi. Un timeout non prova che una richiesta già entrata nel kernel sia
terminata. Attendere la conferma di quiete con il guardiano, ricontrollare
RAID, filesystem, protezioni, servizi e termica anche dopo interruzione.
Ripristinare le sole condizioni temporanee del PC quando sicuro. Conservare
l'esito parziale e il motivo dello stop. Nessun nuovo tentativo automatico.

## Controllo PC senza rete

Da questa directory, con Python 3 e sola libreria standard, si può generare
il contratto di otto righe JSON sintetiche e provare la riduzione.

```sh
python3 -B -m unittest -v test_led
python3 -B test_led.py | python3 -B led.py
```

Per una futura acquisizione già anonimizzata usare
`python3 -B led.py < acquisizione.jsonl`. Il programma legge solo stdin.
La validazione è retrospettiva. Il guardiano opera separatamente e B resta
responsabile della provenienza, dell'esclusione di accessi esterni e della
corrispondenza tra ogni ricevuta e il turno. Mancando una sorgente, lasciare
la prova incompleta. Non usare la fixture per riempire campi sconosciuti.

- `run`, `boot`, `build`, `raid` sono impronte SHA-256 esadecimali del turno,
  avvio, composizione e identità stabile dell'array con i due ruoli.
  `generation` identifica la valutazione di protezione. Le voci di `checks`
  sono attestazioni del guardiano vincolate al tratto.
- `members` è ordinato per ruolo MD 0 e 1. `probe_cs` è il tempo della conferma
  energetica nativa, mai quello di rilettura della cache. Età ammessa sotto
  15 s a fine bordo, criterio conservativo di questo profilo. Se il ciclo
  ordinario non lo consente, rinviare la prova.
- `uptime_cs` contiene inizio e fine bordo in centesimi di secondo da boot.
  Ogni bordo dura al massimo 25 cs. Tolleranze sperimentali per le pause
  da −20 a +50 cs. `reads_cs` contiene gli otto tempi di inizio su quel clock,
  distanziati di 8–13 cs con margini di massimo 20 cs alle estremità.
  `direct_ro` attesta letture dirette complete e riuscite.
- `stat` riporta per ogni dispositivo i campi Linux 1, 3, 5, 7, 9, 12, 14,
  16 per letture, settori letti, scritture, settori scritti, richieste
  in corso, scarti, settori scartati e flush. Conservare privatamente le
  righe originarie complete con unità e tempi. Il riduttore richiede code
  vuote ai bordi. Contatori mancanti o azzerati invalidano la prova.
- `green` vale 0 per silenzio, da 1 a 4 per un unico LED inequivocabile
  nell'impulso. Un valore nullo rappresenta dubbio o attività multipla e
  invalida l'esito. Una coppia coerente diversa da 1 e 2 in ordine produce
  `nominal_order=false` e richiede revisione. L'uscita 0 indica una sequenza
  coerente secondo questi controlli, 2 indica stop. I dati sintetici
  esercitano anche ruoli invertiti e interferenze su tutti e cinque i livelli.

**Risultato privato.** `pulses_cs` contiene le tre coppie [primo, ultimo]
degli inizi di lettura su uptime, nell'ordine porte 1, 2, 2. Gli estremi
non misurano il tempo di illuminazione. `identities` usa il numero di porta
come chiave e lo stesso SHA-256 esadecimale minuscolo di `smart_identity`
e `storage_health.disks[].identity`. Calcolare sui byte del WWID sysfs
senza il solo LF terminale, preservando spazi e prefisso. Il riduttore
controlla forma, unicità e continuità, mentre l'origine dell'impronta resta
in carico al guardiano. Mantenere il risultato reale esclusivamente sul PC,
fuori da Git, esportazioni, log pubblici e rete. Nel browser confrontare le
due identità e le porte con l'inventario attuale prima della riproduzione.

## Generatore riservato al banco

La compilazione del firmware non include `pulse.c`. Il programma genera
un solo gruppo dopo la concessione esplicita di B descritta in testata.
Usa un lock non bloccante sulla directory sysfs MD, comune a entrambi i
membri. Serializza soltanto le copie del generatore. La compatibilità di
questo lock e dei percorsi sysfs va verificata sul profilo prima del turno.
La scadenza è in centesimi su CLOCK_BOOTTIME, entro tre secondi. Il programma
rifiuta dispositivi fuori profilo, ruoli diversi e stati incerti. I dati
letti rimangono nel buffer azzerato dopo ogni lettura. Non sostituisce il
guardiano esterno. Il controllo della cache energetica non garantisce
che il firmware non entri nel frattempo in standby. Se è richiesto un
vincolo assoluto di zero risvegli il turno di lettura non va aperto.

Verifiche PC senza dispositivo, con gcc e nm installati

```sh
python3 -B test-pulse.py
python3 -B -m unittest test_led
```

La prima prova compila esclusivamente la versione con chiamate di sistema
simulate. Per il controllo visivo successivo usare Verifica baie nella
dashboard e aprire il JSON ridotto, senza consegnare al browser i grezzi.
L'animazione ricostruisce i tre gruppi di letture sui LED osservati. Non
è una misura della luce emessa e non pilota il NAS.
