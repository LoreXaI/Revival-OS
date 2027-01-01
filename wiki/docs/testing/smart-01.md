# SMART-01 · Perché la ventola resta al massimo durante un autotest?

[SMART-FINAL-01 · Composizioni sperimentali e limiti della qualifica](smart-final-01.md)

**1.91 H3, p1 `bfbc1f3f`.** Un disco può essere impegnato nel test SMART esteso
con i contatori di I/O host fermi. La pubblicazione recente di Health può
contenere una temperatura scaduta. Il raffreddamento al massimo è in quel caso
il ripiego previsto. Lasciarlo intervenire e verificare separatamente il sensore,
l'età della misura per baia, l'esito del test e lo stato della ventola.

L'esperimento `experimental/smart-01` parte da `0e5b5064`.
Le modifiche sono offline, separate da [OPT-03](opt-03.md), dalla
sonda energetica OPT-04 e dalla [candidata](h3-191.md). Il riferimento
del metodo è [main](https://github.com/LoreXaI/Revival-OS/blob/cde24dfb2c6046bbd2210ba141eaf0aff283e4ce/wiki/docs/testing/metodo-laboratorio.md).

## Inventario delle tre composizioni

**Ricognizione prima della qualifica fisica.** La candidata di riferimento
è [1.91 H3](https://github.com/LoreXaI/Revival-OS/tree/0e5b5064e5a1bcd48c7fad2f4c060167e79d7d52),
p1 `bfbc1f3f`. I nomi SMART-CORE, SMART-ADMIN e OPT-04 indicano tre
consegne distinte. Nessuna delle tre è qui attestata come firmware completo.
Il kit SMART per la revisione in RAM contiene il solo smartctl BUILTIN
con custode. **Manca il kit BUILTIN + ADAPTIVE.**

### SMART-CORE

| Funzione | Stato verificato | Lavoro residuo |
|---|---|---|
| Tabella completa | La p1 usa la tabella esterna del pacchetto. [60b0e6ac](https://github.com/LoreXaI/Revival-OS/commit/60b0e6ac2111dfac1c3a54f4f5802aebee7199e2) cambia la ricetta Buildroot del profilo TS419. Smartctl e smartd compilati separatamente per ARM. | Ricomposizione pulita della p1, verifica degli altri consumatori e del ritorno. |
| Apprendimento | Solo il [banco dei profili](https://github.com/LoreXaI/Revival-OS/blob/bc8b4590b4db7b2bc69443591159dfb6918a039b/tools/smart-01/profiles.sh) richiede esplicitamente la prima ricerca canonica con `LAB_PROFILE=learn` e FD 3. | Collegare il riconoscimento del membro a una pubblicazione atomica e verificata in RAM. |
| Uso dei profili | `-B +cache` e l'indice diretto appartengono al laboratorio. Né il campionatore C né la shell di Health né il manutentore invocano il profilo. | Un percorso comune per le acquisizioni che cercano il modello. Tenere E5 fuori dal percorso dei profili. |
| Invalidazione | Nel guest, modello e firmware esatti, tabella e regole locali discriminano riuso o ricerca completa. Il banco comanda la rigenerazione. | Invalidazione automatica su sostituzione, cambio firmware, versione, digest e precedenza delle sorgenti. Trattare anche i modelli sconosciuti. |
| Campionamento e continuità | Patch sperimentali nei sorgenti installati di Health, compatibilità shell e manutenzione. A condivide la temperatura, B rinnova a 210 s e C riusa il solo stato in corso verificato. Il limite termico resta 300 s. | Verificare interferenza D0 e scadenze, ammissione, attestazione terminale, costi e ritorno sul sistema reale. Il decoder nativo D0 è solo sintetico. |
| Dashboard, storico e durata | Presenti nella candidata le viste SMART, gli andamenti da cache e l'avanzamento per membri. La durata nominale da D0 è stata letta solo dal prototipo con dati sintetici. | Pubblicare durata con provenienza e disponibilità, distinguere avanzamento, storico del test e dati storici degli attributi. Nessuna durata nominale attestata per i dischi fisici. |

Il profilo sperimentale `3e6042ea` è un eseguibile separato di laboratorio.
Il binario privato del kit `6609ffb4` coincide con la build incorporata,
con ritorno al riferimento `891514ae`. I [pin del custode](evidence/smart-01/unified-v1/ram.json)
e i [tre script in revisione](evidence/smart-01/unified-v1/pins.json)
riguardano due consegne diverse. La variante C non installa il decoder nativo.
Il nuovo codice delle viste non è compreso in questi commit.

### SMART-ADMIN

| Funzione | Stato verificato | Lavoro residuo |
|---|---|---|
| Aggiornamento manuale | Nessuna procedura dashboard per drivedb. L'opzione incorporata rimuove anche l'aggiornatore del pacchetto. | Download ufficiale su richiesta, verifica della firma e della compatibilità prima di attivare, generazioni su USB, ritorno all'ultima valida e disponibilità del riferimento incorporato. |
| Tabella completa su p2 | Possibilità verificata solo per la generazione offline di una regola da tabella separata. Il test usa un file sintetico, senza installazione su USB. | Archivio fuori dai percorsi letti automaticamente. Leggere la tabella per identificazione, assenza del profilo o cambio di generazione. Verificare anche DEFAULT, regole locali e ripiego sulla generazione corrente. |
| Sospensione e persistenza | Esistono pianificazione, giornale su p2, recupero dei tentativi e conservazione di un membro completato fra due test. `stop_scheduler` e `park_smart` hanno funzioni specifiche. | Sospensione amministrativa persistente, ripresa controllata e riconciliazione dopo riavvio. Distinguere il rinvio di nuovi avvii dal trattamento di un autotest già attivo nel disco. |

Collocare la tabella in `/etc/smart_drivedb.h` o fornirla a ogni comando
con `-B` ripeterebbe il parsing. Il solo commento con l'impronta dentro al
profilo non viene validato da smartctl. La versione attiva deve rimanere
conosciuta anche in assenza della USB o durante una sostituzione interrotta.
Una copia vecchia non deve precedere una nuova regola locale. Conservare
l'autonomia del monitoraggio termico durante le operazioni amministrative.

### OPT-04

Il [ramo Thermal/Storage](https://github.com/LoreXaI/Revival-OS/blob/57502cc2a34a9f1dad0ee3502554d20d5699aa83/wiki/docs/testing/opt-04.md)
parte dalla stessa base. I due rami modificano `storage-health-native/generate.py`.
Prima di combinarli occorre riallineare il generatore con la sorgente shell,
rigenerare la compatibilità e ripetere il confronto sui consumatori.

| Intervento | Stato verificato |
|---|---|
| Policy storage e timer | Percorso nativo nel ramo OPT-04, variante ARM `ac7760bb` con custode dedicato. |
| Energia | Primitiva condivisa per le baie e variante con worker SAT16 attivata tramite `HEALTH_PASSIVE`. Il kit `b3cc6ff2` include anche le policy. Nessuna sostituzione automatica del percorso shell durante la manutenzione. |
| Temperature, identificativi e parsing | Modifiche alle letture dei sensori nel ramo. Nettle opzionale e confronti PIC, parser energetico e letture di stato separati dai due ELF. La lettura SMART DATA nativa rimane una prova a parte. |
| Simulatore | [Tempi S7 e attività autonoma](https://github.com/LoreXaI/Revival-OS/blob/3a420b57305b421966016526fad8809edcd888ee/wiki/docs/testing/opt-04.md) descrivono il carico. Nessuna funzione del simulatore installata nel firmware. |

### Controllo indipendente della composizione

Al commit `f2ee3abe`, in una radice temporanea, i due installatori hanno
prodotto cinque eseguibili ARM. Le impronte dei tre script coincidono con
la prova C. Il campionatore C resta `bf751109`. Questa verifica riguarda
gli installatori storage. Il pacchetto smartmontools è costruito da Buildroot
in un altro passaggio. Per replicare dalla radice di questo ramo con il
compilatore ARM e le librerie Jansson della candidata.

```sh
stage=$(mktemp -d)
mkdir -p "$stage/etc/cron/crontabs"
: >"$stage/etc/cron/crontabs/root"
export REVIVAL_CONFIG_JANSSON
sh buildroot/full-system/install-storage-health.sh "$stage" "$CC"
sh buildroot/full-system/install-storage-automation.sh "$stage" "$CC"
(cd "$stage" && find . -type f | LC_ALL=C sort | xargs sha256sum)
```

[Contenuto e impronte](evidence/smart-01/inventory-v1/stage.txt) ·
[Manifesto della ricognizione](evidence/smart-01/inventory-v1/manifest.json) ·
[Verifica del deposito](evidence/smart-01/inventory-v1/SHA256SUMS.txt)

Per la revisione incrociata servono anche gli oggetti Git dei rami
`experimental/opt-04` e `experimental/kirkwood-sim`. I tre rami sono separati
da `candidate/1.91`. Il deposito pubblico esclude p1, eseguibili e registri
privati. La decisione sulla composizione resta aperta alla revisione di A e B.
La sintesi per main spetta al coordinamento di release dopo la selezione.

## Dove conviene intervenire per prima cosa?

**Proporre ad A la sola opzione Buildroot** `60b0e6ac`. La tabella incorporata
elimina il parsing ripetuto nella sonda energetica di Health, anche quando il
campionatore C passa alla compatibilità shell durante la manutenzione.
La modifica è autonoma. Lascia aperto il problema della scadenza termica.
Le altre varianti restano offline, compresa la cache adattiva.

Il riferimento fisico H3 conserva la p1 `bfbc1f3f`. Nei primi undici
campioni di B, dieci intervalli coprono 3.076 s fra pubblicazioni Health.
Si contano 190 sonde, 3.602 tick a 100 Hz, 189,58 ms CPU per sonda
(1,17% del core), zero acquisizioni Health e zero risvegli contabilizzati.
Il manutentore ha contabilità separata. Il successivo intervallo di 309,12 s
è una transizione, esclusa dalla media. Il ruolo 0 passa a superato,
1/2, in attesa di stabilizzazione. I contatori a blocchi restano uguali.
Una lettura Health costa 55 tick aggregati. Il dato passa da 33 °C vecchio
di 7.610 s a 30 °C vecchio di 260 s alla pubblicazione, con quiete concessa
fino a 133299 s di uptime. Il secondo disco resta in standby ai bordi.
Il comando passa da massimo a medio con PIC normale. Mancano RPM e una
traccia continua per attribuire la transizione a una causa esclusiva.
Vedi [confine fra test e rientro](evidence/smart-01/unified-v1/settling.json).

### Database e percorsi condivisi

La p1 ha `/usr/share/smartmontools/drivedb.h` identico all'ingresso di
smartmontools 7.4, 242.321 byte. Nessuna aggiunta locale osservata.
Le build gemelle ARM con e senza `--without-drivedbdir` conservano
smartctl di 764.148 byte e smartd di 509.892. La seconda elimina la tabella
esterna e l'aggiornatore, 271.930 byte nei file considerati. La p1 attuale
ha invece smartctl di 870.548 byte con flag diversi. Nessuna stima della
compressione o del margine finale da questa differenza. L'opzione entra nel
profilo servizi TS419 con telemetria, assente nella configurazione QEMU
esaminata. Occorre ricomporre da zero per escludere residui di installazioni
precedenti. Verificare anche smartd, i chiamanti a freddo di `-i` e la
politica di aggiornamento. Restano le aggiunte locali in
`/etc/smart_drivedb.h` e le opzioni esplicite `-B`.

Misure su ARM926 emulato, tick di 10 ms inclusi i figli attesi, ordini opposti.
Le risposte SAT sono sintetiche su file regolari. I costi comprendono la
fixture, escludono l'attesa fisica. Il conteggio delle regex avviene a parte.
Una creazione include il lancio del programma. Dettagli nei
[tempi e comandi](evidence/smart-01/unified-v1/report.json).

| Caso | CPU media ms | Tempo ms | Creazioni | CDB / D0 |
|---|---:|---:|---:|---:|
| REF energia | 173,75 | 170 | 1 | 1 / 0 |
| Gemella esterna energia | 183,75 | 185 | 1 | 1 / 0 |
| Incorporata energia | 26,25 | 25 | 1 | 1 / 0 |
| REF shell, attivo / standby | 198,75 / 201,25 | 205 / 202,5 | 6 | 1 / 0 |
| Incorporata shell, attivo / standby | 52,5 / 56,25 | 56,25 / 56,25 | 6 | 1 / 0 |
| REF completa | 268,75 | 270 | 1 | 7 / 1 |
| Gemella esterna completa | 282,5 | 281,25 | 1 | 7 / 1 |
| Incorporata completa | 123,75 | 125 | 1 | 7 / 1 |
| Incorporata con preset ignorati | 27,5 | 30 | 1 | 7 / 1 |
| POWER-NATIVE con worker simulato | 15 | 15 | 2 | 1 / 0 |
| D0 ridotta, solo decodifica e guardia E5 | 14,17 | 12,5 | 1 | 2 / 1 |

Il controllo separato `--version` costa 19,17 ms, il solo DEFAULT con E5
23,33 ms. Sono controlli di percorso, senza attribuzione alle singole librerie.
Su 21 casi, REF e le due gemelle concordano su uscita, comandi e testo
tolta l'ora locale. La lista dei preset coincide tolto il conteggio dei file.
Le 804 compilazioni del parser esterno spariscono. Per il WD sintetico
restano 501 per la ricerca e una per la versione. Escludere `-P ignore` per
differenze su identificazione, Maxtor e Samsung. Con 0x40 smartctl può
proseguire sul comando completo mentre il controllo nativo restituisce
ignoto. Conservare il veto a monte. Lo stato SCSI isolato senza gli altri
segnali di errore nella fixture non garantisce un errore in smartctl.
Il checksum D0 alterato è accettato con avviso e rc 0 di default.
`2a27c5e3` impone `-b exit` alle acquisizioni condivise, rc 4 senza 194
anche nella controprova EIO. Nessun rinnovo da questi errori.

Ulteriori risparmi rilevati nella revisione dei consumatori, tutti isolati.

- `5fda5716` evita riletture di avvisi e parsing standby con esiti incompatibili.
  La verifica congiunta di quattro file privati sotto lock riduce il riuso
  da 13 a 4 creazioni, 125,83 → 60,83 ms nel guest.
- `fast.py` produce due delta separati. Sulle sole righe canoniche il parser
  energetico passa da 3 a 1 creazioni e da 18,33 a 7,08 ms. Per il PIC da
  3 a 0 e da 21,67 a 2,50 ms. Sono passati 528 e 162 confronti. Conservare
  il ripiego su output diversi. Nessuna installazione di questi delta.
- L'identità p2 richiede ancora rivalidazione a fronte di cambi di generazione.
  Evitare cache globali per eliminare i `require` residui. Separare le sonde
  di sola energia dall'identificazione fisica e dai comandi sui timer.

### Vale la pena conservare il profilo?

[Due prove ARM926](evidence/smart-01/unified-v1/profiles.json), otto esecuzioni
per valore in ciascuna, sintetiche. CPU media in ms per chiamata, una creazione.
La prima versione del banco misura i profili, la seconda aggiunge il caso
di aggiornamento separato. Entrambe apprendono alla prima ricerca canonica.

| Percorso | Energia, due prove | Completa, due prove | Regex completa WD |
|---|---:|---:|---:|
| REF | 183,75 / 171,25 | 290 / 263,75 | 1.306 |
| Incorporata | 28,75 / 22,50 | 133,75 / 122,50 | 502 |
| Apprendimento | — | 132,50 / 125 | 502 |
| Profilo RAM con `-B +FILE` | 25 / 27,50 | 31,25 / 31,25 | 7 |
| Indice diretto | 26,25 / 25 | 31,25 / 30 | 1 |

Entrambi i riusi risparmiano circa 91–103 ms per lettura completa nel guest.
La sola E5 non cerca il modello e il prefisso introduce quattro compilazioni.
L'apprendimento incrementale può ripagarsi già al primo riuso sulle risposte
provate, senza includere la custodia del record. La selezione diretta non
giustifica una seconda implementazione per 0–1,25 ms di differenza.
Con un rinnovo ogni 210 s e un solo disco, 100 ms equivarrebbero a circa
0,048 punti CPU a costo invariato. Questa sensibilità non predice la CPU H3.
In dieci intervalli fisici il potenziale specifico delle acquisizioni complete
di Health è nullo perché non ce ne sono state. Mantenere il profilo in riserva
per acquisizioni frequenti con costo residuo verificato sul silicio.

Il prototipo modifica solo un binario di laboratorio. Produce su FD privato
la prima corrispondenza canonica, con famiglia, avvertenze, preset e versione.
Limita la regola al modello e firmware esatti, rifiuta stringhe non rappresentate
e non memorizza assenze. Il record di prova WD occupa 260 byte. Nessuna marca
nel selettore. L'indice viene confrontato con la rappresentazione ricostruita
dalla tabella incorporata. Un record troncato, un'impronta diversa, una
sostituzione o un'aggiunta esterna ripristinano la ricerca completa.
Due controesempi impediscono una promozione indiscriminata.

1. Un profilo Samsung generico anticipato nasconde la regola specifica del
   firmware VF100-37 e il suo `-F samsung3`. La regola esatta preserva l'ordine.
2. Una nuova regola locale viene oscurata da un vecchio `-B +FILE` anche
   se il modello coincide. smartctl non controlla il commento con l'impronta.

La seconda prova cambia l'ordine inserendo una regola, a versione testuale
invariata. La rigenerazione per una sola identità mediante l'estensione
di laboratorio di `-P showall` richiede 20 tick, una creazione, zero CDB.
Confronto con la nuova tabella intera riuscito, 807 → 7 compilazioni,
profilo da 275 byte. Un DEFAULT diverso blocca la proiezione. In scala WD
il costo di rigenerazione equivale a circa tre riusi. Il costo della nuova
regola in testa non è quello della vecchia ricerca. Non usare questa scala
come soglia universale.

Per un futuro aggiornamento esterno servono origine verificata, invalidazione
atomica su versione, digest e ordine di **tutte** le sorgenti, profilo in RAM
privato e legato all'identità, e ricerca nella tabella aggiornata su ogni
assenza o cambio. Il banco passa il digest su input controllato. Non offre
un gestore di aggiornamento sul NAS. Con file mancante o illeggibile occorre
decidere prima del comando, senza ripetere una richiesta ATA già emessa.

### Continuità termica SMART-01C

`339b775c` permette a Health di rinnovare il dato e provare il solo stato
in corso. Il manutentore mantiene il proprio tick. Sono riusabili solo
campioni coerenti, diagnostica completa senza guasti, temperatura da 1 a
34 °C, progresso 242–249, corrispondenza di boot, lavoro, volume, generazione,
ruolo e membro, nessun cambio dei contatori di risveglio e timeout.
Il controllo finale impone età massima di 120 s e potenza entro 75 s, con PM
attivo. Restano indipendenti ammissione, avvio, anomalie, parte terminale,
conferma e riconciliazione dei log. La dashboard può leggere le pubblicazioni
già disponibili. Non introduce richieste né certifica l'esito.

[Simulazione delle scadenze](evidence/smart-01/unified-v1/windows.json),
1.800 s, passo 30 s, 30 fasi, test freddo, secondo membro in standby.
Lettura iniziale già valida. Inclusi 120 controlli passivi, esclusi avvio,
conferma e log. I costi CPU del singolo comando sono separati dal modello.

| Politica | CDB totali | D0 | Massima età in s |
|---|---:|---:|---:|
| Originale | 150 | 6 | 1.800 |
| A+B | 192 | 12 | 238 |
| C con riuso 120 s | 177 | 9 | 238 |
| C con riuso 60 s | 192 | 12 | 238 |
| C con riuso 210 s | 176 | 8 | 238 |

C evita tre poll fisici rispetto ad A+B, ma aumenta D0 rispetto all'originale.
A 30, 32 e 33 s un poll amministrativo perso porta A+B fino a 389, 415 e
395 s. C resta entro le scadenze nel modello anche perdendone tre. Tre
pubblicazioni Health mancate fanno intervenire la soglia dei 75 s, quattordici
superano anche i 300 s termici. Il controllo conserva il massimo per dati
insufficienti. La validità non viene estesa. I risultati simulano il caso
favorevole di acquisizioni valide e immediate. La fixture verifica separatamente
scadenze, timeout, PM e recupero dei produttori.

La decodifica nativa D0 è una prova separata su file sintetici.
La risposta di 512 byte ha attributo 194, 33 °C, stato 247, residuo di
sette decimi, byte 367 pari a 16 e durata nominale estesa di 361 minuti.
Nessuno di questi campi certifica le capacità dei dischi del banco.
Verificati checksum, troncamento, residuo, stato, formato e unicità.
Conservare smartctl per diagnosi, fallback prima dell'invio, log ed esito
terminale. Non replicare automaticamente un comando a esito incerto.
Il confronto tra HDIO e SG_IO in libata favorisce SG_IO per la visibilità
del residuo. Un timeout del produttore non annulla un comando già accettato.
Il decoder D0 non ha ancora l'isolamento e il controllo di identità del worker
energetico. Una lettura ridotta non rinnova lo stato SMART completo.

[ACS-3, bozza rev. 5, §7.48.6.11](https://people.freebsd.org/~imp/asiabsdcon2015/works/d2161r5-ATAATAPI_Command_Set_-_3.pdf#page=288)
raccomanda di attendere il tempo nominale prima di verificare il completamento.
Un'interrogazione anticipata può allungare o interrompere il lavoro secondo
modalità e capacità. Non assimilare le diverse operazioni offline.
Mancano la risposta di capacità per esemplare e la verifica dell'interferenza.
Nessun via per aumentare D0 sul secondo membro.

### Replica e condizioni di rientro

Oltre ai prerequisiti del guest BBL-02 usare compilatori C e C++ ARM
abbinati, `CC` col percorso del gcc e il tarball 7.4 verificato.
Nella radice del worktree, `LAB` è la radice privata out e `D` una directory
privata nuova. `BASE` è il guest di controllo del riuso a `339b775c`.
Per rigenerarlo in una copia privata esportare da quel commit solo
`buildroot/full-system`, conservare gli strumenti attuali, rimuovere
` -b exit` dalle due fixture `contract.sh` e `measure.sh` e invocare
`arm.py "$LAB" "$BASE"` senza altri argomenti. L'acquisizione storica
precede il parametro di checksum e l'iniezione EIO. La seconda versione
della prova adattiva è quella riproducibile con i sorgenti correnti.
I risultati grezzi delle due versioni sono conservati separatamente.

```sh
T=tools/smart-01
sh "$T/builtin.sh" "$TARBALL" "$D/build"
sh "$T/adaptive.sh" "$D/build" "$D/adapt"
python3 -B "$T/fast.py" "$D/parsers"
python3 -B "$T/arm.py" "$LAB" "$D/guest" "$D/build"
python3 -B "$T/arm.py" "$LAB" "$D/cache" "$D/build" "$D/adapt/adaptive"
python3 -B "$T/profiles.py" "$D/cache"
python3 -B "$T/unified.py" "$BASE" "$D/guest"
python3 -B "$T/unified.py"
python3 -B "$T/settling.py" "$LAB/lab-results/diag-v3-final/b/smart-monitor"
python3 -B "$T/stage.py" "$D/guest" "$D/review"
```

[Esiti delle regressioni e build](evidence/smart-01/unified-v1/checks.txt) ·
[Impronte del custode ELF](evidence/smart-01/unified-v1/ram.json) ·
[Script per la revisione](evidence/smart-01/unified-v1/pins.json) ·
[Manifesto](evidence/smart-01/unified-v1/manifest.json) ·
[Impronte degli allegati](evidence/smart-01/unified-v1/SHA256SUMS.txt)

Per B, solo dopo revisione indipendente e finestra presidiata senza test
attivi, confrontare originale, solo smartctl incorporato, ritorno. Nessuna
variazione di policy o frequenza. Usare campioni naturali, distinguere
attivo e standby, verificare CPU per sonda, tempi, processi, risvegli,
temperature, comandi ventola e continuità. Arrestare su qualunque divergenza
di protezioni, identità, timeout o risveglio. Il custode in RAM copre solo
l'ELF, con lock SAMPLE e RAID alle transizioni. Escludere altri consumatori
prima dei passaggi, compresi layout e BBL. Il guest esercita byte errati,
lock, arresto, ritiro, scadenza e perdita del proprietario. Verificare sempre
ripristino e assenza di processi residui. La p1 resta intatta. I tre script
di C hanno una verifica di identità distinta, senza autorizzazione al montaggio.

## Cosa spiega il comportamento sul primo disco?

Nelle sei ricevute di B il ruolo 0 è in rotazione durante il test, con
`refresh=maintenance`. Il ruolo 1 risulta in standby. Nessuna variazione
dei contatori di I/O a blocchi considerati. La manutenzione riserva il volume,
il campionatore C passa alla shell completa e il ramo ordinario rinvia la
lettura SMART se manca attività host. La riserva esclude la deroga per quiete.
Il consumatore richiede una consegna entro 75 s e sul disco in rotazione una
temperatura di età massima 300 s in assenza della deroga.

| Campione | Età alla pubblicazione termica | Età al controllo | PIC | Richiesta |
|---|---:|---:|---|---|
| 04 | 5.473 s | 5.482 s | Ignoto, ultimo normale | full submitted |
| 05 | 5.784 s | 5.787 s | Ignoto, ultimo normale | full submitted |
| 06 | 6.088 s | 6.097 s | Normale | full submitted |

I primi tre campioni non includevano il record termico per membro.
Negli ultimi tre mancano sia `quiet_until` sia richieste aggiuntive di
raffreddamento storage. Con la curva predefinita e PIC normale il replay
dei lettori termici restituisce `full` con i record scaduti e `medium`
ipotizzando una nuova misura a 33/27 °C e partenza da medium. Il ripiego
è dunque sufficiente a spiegare i campioni. Mancano velocità effettiva in
RPM e un tracciato completo delle decisioni. Il rientro reale ha isteresi.

I primi due intervalli contano 717 tick a 100 Hz per 38 sonde di Health
in 615 s fra le sue pubblicazioni, con 614,13 s fra le osservazioni di sistema.
Media 188,68 ms CPU, pari all'1,17% del core. Nei cinque intervalli risultano
1.777 tick per 94 sonde in 1.554 s Health, media 189,04 ms, 1,14% del core.
Le osservazioni di sistema coprono 1.537,59 s. Nessun risveglio aggiuntivo
registrato e nessuna acquisizione SMART di Health. Manutenzione separata.
Il simulatore Kirkwood, commit `3a420b57`, distingue attività interna,
manutenzione MD, I/O host, quiete, standby e incertezza.

## Quali modifiche confrontare?

- **SMART-01A**, `45d039fa`. Il manutentore pubblica un dato volatile dopo
  avvio confermato oppure dopo un controllo valido dello stato in corso.
  L'avvio da solo non produce alcuna temperatura. Il campione 194 richiede
  un formato riconosciuto e univoco. Health può restituire il codice di
  avanzamento a scopo informativo. Nessuna chiusura del test da cache.
  Il timestamp termico rimane separato da SMART completo, capacità e
  protezioni. Le verifiche comprendono boot, generazione, mount, risorse,
  ruolo, identificativo, sequenze e chiave del tentativo. I dati risiedono
  in RAM e passano fra produttori sotto il lock RAID.
- **SMART-01B**, `2cb8490c` e correzioni fino a `5363df02`. A 210 s il
  ramo termico rinnova con un'acquisizione completa protetta quando manca
  una temperatura recente utilizzabile. Restano le precedenze per caldo,
  timeout, ripresa e guasti. Si controllano potenza e runtime PM. Una
  diagnosi incompleta non può rinviare la lettura. I 375 s limitano la
  prova di attività del lavoro, mai la temperatura. Nessuna nuova sonda
  periodica dedicata. L'altro membro conserva le normali verifiche passive.
- **OPT-04** resta separata. Il costo della sonda è un margine lordo.
  Nessuna sostituzione di smartctl nelle acquisizioni SMART effettive.

### La condivisione basta?

Simulazione con prima lettura valida, test freddo, zero I/O host, 30
sfasamenti interi per ciascun ruolo, sei intervalli, esecuzione istantanea
e manutentore per primo nelle coincidenze. Conteggio a risoluzione di un
secondo. Si contano i CDB delle sole acquisizioni, esclusi avvio, conclusione
e controlli passivi ordinari.

| Politica | Fasi oltre 300 s per ruolo | Massima età osservabile | CDB in 1.800 s |
|---|---:|---:|---:|
| Riferimento | 30/30 | 1.800 s | 30 |
| A | 28/30 | 328 s | 30 |
| A+B | 0/30 | 238 s | 72 |

Aggiungere `-A` al controllo del manutentore e `-c` a quello di Health
conserva rispettivamente 5 e 7 CDB nel dispositivo sintetico. La continuità
richiede fino a sei letture Health aggiuntive in questa geometria.
Nessun dato `running` di Health aveva meno di 15 s al controllo successivo
del manutentore nelle fasi regolari. Si conserva quindi la conferma autonoma.
Con periodo 320 s la massima età simulata con A+B resta 238 s. Saltando il
controllo a 600 s si arriva a 389 s e si perde la continuità. Il controllo
deve mantenere il ripiego. Il modello non stima tempi CPU, RPM o probabilità
delle fasi. Le 540 combinazioni includono i controlli negativi.

## Come riprodurre le prove A+B?

Per questo blocco storico usare il commit `c9145000`. La replica C è descritta sopra.

Dalla radice del worktree, con BusyBox e toolchain del laboratorio,
a priorità 19 e senza accesso al NAS.

```sh
python3 -B tools/smart-01/deadlines.py
cd buildroot/full-system
python3 -B storage-health-native/test-thermal.py
python3 -B test-storage-health.py
python3 -B storage-maintenance/test-observation.py
python3 -B storage-maintenance/test-scheduler.py
cd ../thermal-autonomy
python3 -B test-fan-sensors.py --shell busybox sh
python3 -B test-fan-standby.py --shell busybox sh
python3 -B test-adaptive-fan.py
```

La fixture del campionatore esercita C host e shell BusyBox su entrambi i
ruoli, con timer ATA di 60 minuti simulato. Copre scadenza a 301 s, perdita
del produttore, identità, record malformati, accesso FIFO, caldo, errore,
diagnostica incompleta, cambio PM e mancato rinnovo. La prova supplementare
sul ruolo 1 verifica la perdita PM anche con offerta recente.
Il test di generazione di Storage Protection è passato su host e ARM user
con le librerie della p1 fornite a QEMU mediante `-L`.

Per le prove private usare in radice la directory `out` del laboratorio
come `LAB`, una destinazione nuova `TRIAL` e un'altra `REVIEW`. Servono
i prerequisiti del guest BBL-02, il compilatore ARM in `CC`, l'oggetto
Git `57502cc2` e le sei ricevute originali di B.

```sh
python3 -B tools/smart-01/evidence.py "$LAB/lab-results/diag-v3-final/b/smart-monitor"
python3 -B tools/smart-01/arm.py "$LAB" "$TRIAL"
python3 -B tools/smart-01/stage.py "$TRIAL" "$REVIEW"
```

Il guest ARM926 avvia la p1 di riferimento su VersatilePB e prova le funzioni
estratte, con smartctl della p1 e risposte SAT sintetiche su file regolari.
Sono verificati entrambi i ruoli, avanzamento, temperatura, mount cambiato,
scadenza e identità dei tre originali. Due prove iniziali prive dello script
della fixture si sono fermate prima dell'esecuzione. Il kit di prova ARM
contiene simulazioni e resta escluso dal banco.

## Quando proporre il secondo membro?

Prima revisione di A sugli script, poi B verifica il ripristino separatamente.
Il pacchetto di revisione contiene solo tre coppie di script. I 24 tagli
modellati verificano le identità in ordine inverso e la prova negativa
rifiuta il pacchetto precedente. Restano da qualificare la custodia reale
in RAM, i timeout e la rimozione in caso di interruzione. Nessuna scrittura
su p1. Nessuna attivazione durante un test già avviato.

Ai bordi occorre escludere job, sostituzioni di volume, shutdown e istanze
già aperte dei vecchi script. Verificare anche inode e argomenti, oltre ai
lock di manutenzione o Health e poi RAID. In caso di dubbio mantenere H3.
Misurare separatamente i due cron, la durata fra campioni, il tempo CPU
per ciclo e per turno, le transizioni energetiche e il rientro del ventilatore.
Confermare sul secondo ruolo l'integrità di log, protezioni e completamento.
Nessun riavvio a copertura parziale. Nessuna promozione da questo replay.

[Sei ricevute ridotte](evidence/smart-01/v1/evidence.json) ·
[Fasi e costi](evidence/smart-01/v1/deadlines.json) ·
[Controlli e digest del guest](evidence/smart-01/v1/checks.txt) ·
[Originali e varianti](evidence/smart-01/v1/pins.json) ·
[Manifesto](evidence/smart-01/v1/manifest.json) ·
[Impronte](evidence/smart-01/v1/SHA256SUMS.txt)
