# OPT-04 · Quanto costa la supervisione termica dei dischi?

**1.91 sperimentale, H3, p1 `bfbc1f3f`.** Proporre ad A e B la sola
lettura nativa delle impostazioni come prima prova reversibile in RAM.
L'energia resta una seconda prova condizionata. Durante un test SMART
esteso mantenere la composizione ordinaria. Il caso con un disco in
scansione interna e l'altro fermo mette alla prova le protezioni, ma il
marcatore di manutenzione fa delegare il campionamento alla shell anche
nelle varianti ottimizzate.

Il riferimento è la candidata `0e5b5064` con [BBL-02](raid1-bbl-02.md).
Il lavoro è separato dalla NOR, da DIAG e dalla versione distribuita.
Metodo 1.1 su main `cde24dfb`. Il [piano nel ramo](https://github.com/LoreXaI/Revival-OS/blob/experimental/opt-04/tools/opt-04/PLAN.md)
conserva i criteri iniziali.

## Che cosa cambia nel ciclo ordinario?

Il [campione di OPT-03](opt-03.md) contiene 79 nascite. La ricostruzione
S7 del simulatore, codice `a227419e`, distingue 46 nascite compatibili con
la lettura delle impostazioni, di cui 30 per la doppia verifica di p2.
Il residuo medio della famiglia è 293,737 ms. Nei due processi principali
compatibili con le sonde, 169–170 ms precedono la prima sospensione in
stato 2. S7 non identifica exec, syscall o latenza ATA. Le attese del
watchdog e dei genitori si sovrappongono. I dati storici DIAG v2 sono
distinti dal 5,745% globale di H3 a dashboard chiusa.

Il percorso C convalida i 16 campi e il timer usando la stessa istanza
di p2, verificando appartenenza a p1, mount, UUID, diskseq, attributi e
identità dei file. Conserva un blkid sulla partizione di stato per la
conferma e delega i casi non ammessi alla shell canonica. Non introduce
cache tra cicli, nuovi demoni o notifiche da riconciliare. Le cadenze di
5, 15 e 30 s restano distinte. SMART completo resta affidato a smartctl.

| Braccio nel guest ARM926 | CPU mediana ms, inclusi figli attesi | Durata mediana ms | Massimo durata ms |
|---|---:|---:|---:|
| Impostazioni REF | 425,116 | 430,160 | 437,391 |
| Impostazioni native | 16,841 | 17,018 | 17,803 |
| Sonda REF con risposta simulata | 173,626 | 175,286 | 221,913 |
| Worker SAT16 con risposta simulata | 2,657 | 2,778 | 4,163 |

[Dettaglio ARM926 e impronte](evidence/opt-04/v1/arm926.json).
Venti coppie per la parità delle impostazioni, sei ordinarie in ordini
opposti per i tempi. Nascite di sistema da 46 a 1 e massimo RSS del
chiamante da 1428 a 1436 KiB. Otto coppie per le sonde. VersatilePB
6.12.119-opt01 avviata senza rete, servizi esclusi, p2 sintetica.
I due adattatori ATA simulati hanno costo differente. Restano da misurare
l'accesso al 7042, la continuità con servizi attivi e l'eventuale risveglio.
Nessuna proiezione di punti CPU sul Feroceon.

## Che cosa si può condividere tra i consumatori?

La primitiva comune riconosce 00 e 01 per standby, 40 e 41 per i due
stati NV, 80–83 per idle e ff per attivo o idle. Tutti gli altri valori
sono sconosciuti. Il [confronto dei 256 codici](evidence/opt-04/v1/tests.txt)
usa l'ELF ARM della p1, due configurazioni del database e risposte simulate.
Health mantiene 40, errori e SLEEP inferito tra i casi incerti. Per le
baie il percorso HDIO resta più restrittivo, senza nuovi permessi di
lettura identificativa. Dashboard e standby devono continuare a consumare
lo stato validato. L'attività interna richiede anche lo stato del manutentore.

Il worker isolato esegue un invio SAT16 senza exec, rifiuta transizioni
PM e cambi di dispositivo, chiude i descrittori ereditati e ha un lock
proprio. Il limite applicativo 4 + 1 s protegge il chiamante. Il kernel
può trattenere una richiesta oltre tale limite. Con un figlio bloccato
vietare altri invii, interrompere la prova e riconciliare il ritorno.
Il [costo di avvio in qemu-arm](evidence/opt-04/v1/startup.json)
comprende 115,806 ms mediani di caricamento del database originario.
La variante DEFAULT prepara la sonda in 35,672 ms anziché 147,340.
La misura termina all'apertura del bersaglio. Non sostituire il database
delle acquisizioni SMART.

La [lettura della cache termica](evidence/opt-04/v1/sensors2.json)
passa da dieci a quattro nascite nella BusyBox ARM. Le coppie non valide
vengono scartate prima degli helper. Restano i controlli di ruolo e
generazione. Il servizio carica lo script all'avvio, quindi questa modifica
rimane separata dall'installazione in RAM. Anche [Nettle](evidence/opt-04/v1/hash.json)
rimane fuori dal kit. Le 16 coppie di identificativi coincidono, ma il
caricamento pesa anche sui comandi BBL che non calcolano hash.
La variante in tools/opt-04/refine evita letture ridondanti dei messaggi
e richiederebbe una nuova verifica del kit.

## Cosa succede con SMART esteso e un solo disco in rotazione?

Il manutentore mantiene il turno e il ruolo. La sua interrogazione
protetta `-H -c` riconosce il test interno. Lo stato energetico spinning
non permette da solo di identificarlo. La coda del kernel può restare
vuota durante l'intera scansione. Per SCHED-01 mantenere tre dati con
freschezza indipendente, cioè attività del manutentore per ruolo, stato
energetico e domanda dell'host. Usare il turno per evitare nuova
contesa sul disco occupato e non dedurre dall'inattività del block layer
che si possa risvegliare il secondo disco. Stato scaduto, errore e fine
confermata del test sono tre esiti diversi.

### Controprova senza ATA reale

Nel replay della coppia mista, in entrambi gli ordini di ruolo, 11 cicli
ogni 30 s producono 22 controlli energetici simulati. Durante la riserva
sul volume primario, senza I/O host, l'acquisizione ordinaria SMART viene
rinviata. Per il disco a 31 °C la funzione della curva predefinita con
SoC a 36 °C, PIC normale e livello medio conserva il livello medio
all'età di 300 s. Alla valutazione a 301 s scarta la coppia e chiede
full. Il servizio rilegge la coppia ogni 5 s, quindi questo è il limite
della funzione, non una scadenza osservata sul motore. Dopo il rilascio
si aggiorna solo il disco in rotazione. La risposta a un nuovo timeout
è verificata separatamente. La politica esistente conferma anche un
disco già caldo. Una temperatura vecchia non permette di seguire il
riscaldamento successivo del disco.

### Una temperatura a parità di richieste?

[Ventiquattro confronti ARM con risposte sintetiche](evidence/opt-04/v1/smart.json)
sullo stesso smartctl 7.4. Aggiungendo `-A` al controllo protetto
`-H -c`, sul disco attivo si ottiene l'attributo 194 con gli stessi
cinque comandi SAT16, stesse lunghezze e timeout. CHECK POWER MODE,
IDENTIFY, SMART READ DATA, READ THRESHOLDS e RETURN STATUS sono già
richiesti. Nel verso inverso l'aggiunta di `-c` all'acquisizione completa
di Health lascia sette comandi inclusi i due log standard e il medesimo
risultato del decodificatore, rendendo visibile lo stato interno. Questa
seconda possibilità non copre gli intervalli senza acquisizioni di Health.
Su 00, 01 e 02 rimane il solo controllo energetico con veto.
Il dato di avanzamento 247 è sintetico. La sequenza non riguarda la
sonda passiva di Health, che non deve mai eseguire IDENTIFY.

L'opportunità è recuperare un attributo già trasferito durante un
controllo dovuto. Prima di usarlo occorre validare la decodifica per
modello, ruoli e generazioni, gestire gli errori e preservare la durata
delle informazioni complete di SMART. Un intervallo di cinque minuti
può superare la scadenza della temperatura già per il solo disallineamento
temporale. Nessuna estensione di validità, nuovo polling o abbassamento
della ventilazione sulla base di questa prova.

### Cosa si osserva sulla H3 in uso?

[Tre campioni passivi di B](evidence/opt-04/v1/long.json) del 1 gennaio 2027,
turno SMART esteso sul ruolo 0, ruolo 1 in standby. Alle tre osservazioni il
manutentore indica in corso e il segnale di carico è quiet. Le prime due finestre
workload di 301 e 300 s hanno occupazione e coda dei membri a zero.
Fra le prime due acquisizioni trascorrono 307,4 s, zero settori letti e scritti,
zero flush e discard sui due dischi e 3997 nascite globali compresa la
raccolta. Le nascite non identificano la composizione del ciclo S7.

Tra le pubblicazioni Health trascorrono **323 s**. Dieci sonde per membro,
zero risvegli osservati, 378 tick aggregati sulle venti sonde, quindi
189 ms CPU medi per sonda a 100 Hz. Altri 752 tick sono attribuiti dal
produttore al resto del campionamento. Non sono il costo delle sole policy.
Zero tentativi e zero tick di acquisizione SMART di Health, costo unitario
non determinabile. Il controllo del manutentore è esterno a quei contatori.
L'assenza di risvegli registrati non esclude transizioni tra due campioni.

I 33 e 27 °C memorizzati risalgono a 4534 e poi 4857 s prima delle
pubblicazioni. La prima telemetria termica è al secondo bordo. SoC 34,495 °C,
livello full, richiesta submitted e stato PIC normal. Mancano RPM e
temperatura corrente del disco. Il comportamento è compatibile con il
ripiego osservato in replay sia sulla base originaria sia sulla variante.
Non dimostra da solo la causa del comando, la curva durante il test o
l'esito finale della scansione.

**Controprova sul terzo bordo.** In altri 306,73 s ancora zero I/O
di blocco e zero risvegli osservati. Nella finestra Health di 292 s,
nove sonde per membro e 339 tick complessivi, 188,33 ms CPU per sonda.
Nessun tentativo SMART di Health. Ancora full e submitted, SoC
33,761 °C. Il riscontro istantaneo della ventola è unknown, l'ultimo
stato noto normal. Non convertire il secondo valore in una conferma
corrente. Su 38 sonde la media ponderata è 188,68 ms CPU. La vicinanza
dei due valori non consente di separare i costi per membro.

## Riproduzione e rientro

Nella radice di experimental/opt-04 seguire tools/opt-04/README.md
e HANDOFF.md. La cartella privata opt-04/c custodisce g3 e r3.
Il replay di long_test.py usa diag-v3-final/b/smart-monitor/sample-01,
sample-02 e sample-03. Verifica gli originali tramite ricevute e restituisce
l'estratto senza identità dei dischi. La versione di riferimento di
fan-sensors.sh, fan-policy.sh e thermal-checkpoint.sh è identica alla
p1. I guasti del custode e l'uscita a scadenza sono prove sintetiche.

[Controllo della generazione](evidence/opt-04/v1/generation.json)
con host e qemu-arm sull'eseguibile di protezione della p1. Il test di
ricompilazione host a -O2 con avvisi fatali si ferma su format-truncation
in storage-protection.c, riga 687, invariato. Usato -O1 per il controllo
host. G13, BBL, protezioni, cambio di generazione e ventilazione sono
regressioni separate dal guest di misura.

Prima del banco attendere fine della manutenzione e Panoramica 120 s
sulla p1 intatta. A verifica il kit. B custodisce l'eventuale singolo
mount RAM sul binario Health. Escludere attività concorrenti anche BBL,
che precede i lock del campionatore. Prima policy, poi eventualmente
energia, ordini opposti con riferimento tra i bracci. Superare sia due
tick sia la dispersione A/A senza regressioni. Alla prima anomalia
interrompere. Mantenere aperta la pipe dopo Q fino a RESTORED e uscita
regolare. Il TTL non comprende la coda di riconciliazione. Niente
smontaggi forzati. Richiedere assenza di processi e mount residui,
impronta originale e nuove pubblicazioni valide prima di chiudere.

[Manifesto](evidence/opt-04/v1/manifest.json) ·
[Impronte](evidence/opt-04/v1/SHA256SUMS.txt) · [Indice](index.md)
