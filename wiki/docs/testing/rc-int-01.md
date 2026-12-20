# Integrazione sperimentale 1.91

**Perimetro del ramo.** Qui S0 è il riferimento dell’integrazione iniziale. La [candidata successiva](https://github.com/LoreXaI/Revival-OS/blob/d6d3286878136ba77f5cbbb78daa9b6342ef4c23/wiki/docs/testing/samba-s1.md) documenta separatamente i GET autenticati e l’avvio automatico di S1 sulla root aggiornata.

**r5 sperimentale · TS-419P+ · 20 dicembre 2026.** Il NAS ha avviato H3 con la root r5 e Samba S0. S1 con CESA incrementale ha superato le tre prove funzionali su un servizio isolato. Restano aperti la verifica del servizio gestito e il carico durante il check RAID1. S0 rimane il profilo di avvio.

## Prove fisiche r5

Il banco ha verificato l'avvio, i servizi e la ricezione su H3. I trasferimenti da 64, 128 e 2 MiB sono integri. Il terzo ha prodotto solo il 47,307% dei frame nelle prime due classi MAC. Questa prova non dimostra il comportamento con una maggioranza di pacchetti piccoli.

**Quale percorso usa Samba?** Con sonde attive, ciascun profilo ha trasferito 49 MiB integri in sei letture da 8 MiB e una da 1 MiB. Per i sette messaggi dati di ciascun profilo le sonde hanno identificato Nettle su S0 e Marvell su S1. Nelle finestre senza sonde il provider per operazione rimane sconosciuto.

| Prova funzionale di S1 | Evidenza sul servizio isolato | Limite |
|---|---|---|
| Annullamento e riconnessione | Il client interrotto aveva ricevuto 16 MiB. L'altro ha completato 48 MiB, di cui 40 dopo l'uscita del primo. Una nuova connessione ha ricevuto 49 MiB integri. | La lettura pendente è osservata sul client. Nei tre campioni a riposo tornano 68 descrittori e 22.960 KiB di RSS complessivo, che include pagine condivise. |
| Percorso software | Con il selettore software, il processo S1 ha restituito 49 MiB integri con firma e cifratura attive. | Nessun guasto CESA indotto sul NAS. I due errori di apertura sono prove host. |
| Convivenza con NFS | A RAID1 inattivo, 304 MiB SMB e 472 MiB NFS integri. I registri mostrano avanzamento contemporaneo e 20 risposte della dashboard. | Offerta NFS di 8 MiB/s. La prova copre l'avanzamento dei due servizi, senza confronto di velocità. |

**Tentativi conservati.** Nel primo annullamento il censimento remoto ha superato 10 s prima del segnale. La replica ha identificato i processi prima del trasferimento e verificato la continuità delle connessioni dal client. Due variabili mancanti nel calcolo dell'esito hanno richiesto una nuova lettura dei dati sigillati. Nessun ulteriore carico fisico per questa correzione.

**Decisione.** Le 12 finestre di controllo S0 sono integre. In due coppie la differenza tra i minimi di memoria disponibile ai due estremi ha raggiunto 26.600 e 26.044 KiB, oltre il limite di 16.384 KiB. Il confronto prestazionale resta inconcludente. La verifica funzionale procede separatamente. Per chiudere il servizio gestito occorrono accesso SMB valido già su S0, lettura con S1 e ripristino verificato di S0. Il check RAID1 richiede un turno dedicato.

Consultare [risultati e unità](evidence/rc-int-01/r5-h3-f3-01/results.json), [provenienza e limiti](evidence/rc-int-01/r5-h3-f3-01/manifest.json) e [impronte degli allegati](evidence/rc-int-01/r5-h3-f3-01/SHA256SUMS.txt). La ripetizione del calcolo richiede le ricevute private. Nessun dato di questa serie alimenta la taratura.

## Che cosa contiene la r5

Il [rapporto della build](evidence/rc-int-01/r5-offline/report.json) identifica la p1 con il pacchetto S1 (`6312a8a4`), la root di controllo senza pacchetto (`f3560248`) e il kernel H3 (`.notes` `9ce679ae`). Ricostruzioni identiche delle due root, controllo di 63 file dei moduli LCD, cinque alterazioni di avvio respinte. Il kernel conserva Linux 6.12.119, configurazione, esportazioni, RAID, DTB e RootFS1. Il margine nel prefisso NOR è 169.692 byte.

| Componente | Evidenza e limite |
|---|---|
| C2 con guardie H1, H2, H3 | Crediti 64/64/64. H1 conserva il retry dopo esaurimento memoria. H2 controlla il mapping prima della pubblicazione e rilascia quelli residui. H3 scarta lunghezze non valide. La [prova host](evidence/rc-int-01/r5-offline/h3.json) misura 649 mapping e 649 rilasci, 15 scatti del timer e sei lunghezze respinte. Concorrenza IRQ e arresto DMA reali da verificare. H4, R1 e Page Pool restano fuori. |
| Cron, manutenzione, Media | L'audit controlla anche gli avvii obbligatori. S58 può riprendere Media al passaggio successivo con lock condiviso e serializzazione per volume. La contesa non consuma il budget dei tentativi. I test host separano proprietà del volume, guardie termiche, riavvio NFS, arresto e manutenzione. |
| Samba S1 | READ 8 MiB con blocchi interni fino a 120 KiB. Se fallisce la prima apertura prima di inviare dati, il percorso ordinario riceve la richiesta intatta. Dopo un tentativo di invio si scarta la risposta. Vedere [i due errori iniettati](evidence/rc-int-01/r5-offline/accept-errors.csv). Verificate tutte le otto voci del manifesto e 13 risultati di replay identici fra A e B. |
| ARM926 e ripristino | Quattro avvii con verifica di crond e stato persistente. Le dodici geometrie hanno superato 11 check, 63 controlli SHA, quattro sostituzioni di membri e 12 verifiche ext4. Con chiavi del guest la sequenza rev2 → r5 → rev2 conserva p2 e GPT. Il ritorno USB lascia il kernel NOR invariato. |
| QK e servizi | Due repliche RAID1 complete, 4.172 e 4.195 richieste simulate concluse. Sei carichi per replica verificati, zero mismatch. Client NFS sintetico con timeo=50. Nessuna taratura né attribuzione di prestazioni al NAS. |

### Due arresti degli strumenti di prova

Il runner ARM926 creava il programma di prova con i permessi privati del compilatore. L'utente di servizio non poteva eseguirlo. Il programma temporaneo ora ha modo 0755 e le priorità osservate sono 0/5/11/0. In Firefox un clic su Rileggi poteva arrivare prima del completamento della seconda risposta di configurazione. Il test sincronizzato supera le due suite anche con 500 ms di ritardo introdotti nella fixture. Le 44 risorse della dashboard coincidono con la rev2. Il primo tentativo e il tentativo invariato restano separati.

La [ricetta di laboratorio](https://github.com/LoreXaI/Revival-OS/blob/experimental/1.91-integration/tools/rc-int-01/r5.md), il [manifesto](evidence/rc-int-01/r5-offline/manifest.json) e le [impronte](evidence/rc-int-01/r5-offline/SHA256SUMS.txt) documentano la ripetizione. I log completi, le immagini e le identità della macchina rimangono privati.

## Esito fisico precedente e decisione G4

I [dati del TS-419P+ sulla rev2](evidence/rc-int-01/r5-offline/rev2-physical.tsv) e il [dossier di B](https://github.com/LoreXaI/Revival-OS/blob/90b7e118f7d057eeb2844481364ae862befefc56/docs/evidence/v1.91-rc1/rc-int-01-f0.md) coprono R0 → ETH-H → R1 → ETH-H → R0. Integrità confermata in 15 prove funzionali RX e 15 download. La deriva dei controlli impedisce di scegliere ETH-H o R1 per prestazioni. La r5 verifica separatamente il sottoinsieme funzionale H3.

Sul primo R0, S1 raggiungeva 6,40–7,20 MiB/s contro 2,40–2,67 con S0 in isolamento. La variazione della pausa massima del controllo era 2,50 s contro un margine ammesso di 2,00 s. Il risultato F2 resta inconcludente. Il provider delle finestre senza sonde rimane ignoto. Per confrontare i costi servono un controllo software ripetibile e intervalli CPU comparabili. I lotti interrotti o sospesi restano esclusi.

## Archivio G2 della rev2

La [distinta storica](https://github.com/LoreXaI/Revival-OS/tree/a6937950e0dbd5725e508827a3f38e0b5bc1a4c1/tools/rc-int-01) parte da `71e1978`. La tabella riporta lo stato prima delle prove fisiche.

| Elemento | Evidenza locale | Decisione al passaggio G2 |
|---|---|---|
| R0, ETH-H, R1 | [Build e abbinamenti](evidence/rc-int-01/rev2/kernel.json) e [prove software Ethernet](evidence/rc-int-01/rev2/ethernet.json) | R0 controlla C2 64/64/64 a RX/TX 250/0 µs senza sonde. ETH-H isola le guardie. R1 cambia l'allocazione nel contesto NAPI. Richiede conferma RX e confronto in ritorno. |
| S0 e S1 | [Qualifica ARM926 e servizi](evidence/rc-int-01/rev2/arm926.json) | Una sola p1 S1 rev2, S0 al boot. S1 si abilita a servizio fermo. READ rimane 8 MiB con porzioni TX interne da 120 KiB. Provider e vantaggio da verificare sul pacchetto reale. |
| X0 e X1 | [Replay XOR ed errori](evidence/rc-int-01/rev2/xor.json) | Due build complete offline con moduli propri. Dopo avere risolto le dipendenze MD in X0, X1 varia solo CONFIG_ASYNC_TX_DMA. Nessun cambio XOR nel banco congiunto. |

Le due compilazioni hanno restituito 385 file identici su 385. Otto abbinamenti kernel e p1 hanno superato la verifica statica. Quattro scambi di moduli e cinque alterazioni di avvio sono stati respinti. Gli avvii ARM926 usano kernel guest dedicati. Il MAC, la NOR e i canali DMA del Kirkwood richiedono la macchina reale.

### Difetto trovato nella root iniziale

La root r4 conservava il solo campionamento salute nel crontab di sistema. La prima costruzione è stata esclusa dal controllo di avvio. La rev2 ripristina la tabella completa già verificata in r3 con eventi, salute, Media e manutenzione. Periodi e algoritmo di scheduling restano invariati. Il passaggio dal sistema di servizio a R0 comprende anche queste differenze. Non isola il costo di C0.

### Volumi, aggiornamento e ritorno

Le 12 geometrie per ciascuna delle tre configurazioni guest S1, X0 e X1 hanno superato 36 prove con 33 check, 189 verifiche SHA-256, 12 sostituzioni di membri e 36 controlli ext4. Gli otto avvii USB essenziali controllano persistenza e cron. Le quattro prove di soccorso usano firme di laboratorio e verificano l'intero disco dopo il rollback. Le coppie sono r4 con S0 o S1 e S0 con X0 o X1.

Per il banco i due pacchetti privati sono verificati separatamente. Prima del caricamento B controlla anche la p1 viva, la geometria GPT e almeno 163 618 KiB disponibili su p2. Consultare [aggiornamento e recupero](../flows/update-recovery.md) e [guida QNAP di main](https://github.com/LoreXaI/Revival-OS/blob/8791b53a3867d55b9c648b61bcb85d4208e19049/wiki/docs/flows/qnap-recovery.md). Il recupero del firmware non protegge i dati dei dischi.

## QK-01 e anomalia NFS

Il [registro dei sei tentativi](evidence/rc-int-01/rev2/qk-attempts.json) comprende i primi arresti. In q0 fallisce la verifica del job NFS. In q2 e nella seconda replica q3 il guest segnala un errore di I/O NFS durante il carico misto limitato. Le prime tre coppie usavano root superate. Da q3 la root è S1 rev2 con servizio S0.

| Coppia su rev2 | Timeout iniziale del client NFS locale | Richieste per replica | Esito |
|---|---:|---|---|
| [q4](evidence/rc-int-01/rev2/qk-results.json) | 5 s | 4 174 e 4 141 | Entrambe complete |
| [q5](evidence/rc-int-01/rev2/qk-control.json) | 0,5 s | 4 136 e 4 084 | Entrambe complete |

Il replay per membro completa tutte le richieste di ciascuna acquisizione, senza perdite né residui. Ciascuna replica supera le sei verifiche di servizio. Il ritorno al timeout breve riesce anch'esso. La causa dell'errore intermittente rimane aperta. I tempi virtuali hanno coefficienti sintetici, senza taratura o impiego delle riserve. Nessun cambio del timeout sul NAS.

## Piano originario del banco rev2

La [review del piano](evidence/rc-int-01/rev2/method.json) copre controlli sintetici e finestre temporali. B misura la ripetibilità su R0/S0 prima delle alternative. Segue il confronto R0 → ETH-H → R1 → ETH-H → R0. Sul primo R0 si confrontano anche S0 e S1, poi si ripristina S0. Si ripete il confronto Samba sul driver scelto se diverso da R0. Le 289 o 339 posizioni previste includono la verifica finale di resilienza. Servono integrità, stabilità e misure appaiate. Dove manca una sonda il provider resta ignoto.

Per XOR il guest verifica il ripiego software e conserva due casi sintetici di mancato avanzamento. I cinque kernel target hanno il supporto loop disattivato. La [futura prova RAID5](https://github.com/LoreXaI/Revival-OS/blob/a6937950e0dbd5725e508827a3f38e0b5bc1a4c1/tools/rc-int-01/xor-loop.md) richiede due varianti dedicate, supporti di prova e conferma delle operazioni effettivamente completate dal motore Marvell.

## Verificare le prove

Il [manifesto](evidence/rc-int-01/rev2/manifest.json) identifica la sorgente Git di ogni allegato. Le [impronte SHA-256](evidence/rc-int-01/rev2/SHA256SUMS.txt) includono il manifesto. Gli estratti sono copie dei JSON di laboratorio pubblicabili. La ripetizione integrale richiede immagini e log privati. Dal checkout del ramo si possono verificare gli estratti senza accedere al NAS.

~~~bash
python3 -B tools/rc-int-01/wiki.py
d=wiki/docs/testing/evidence/rc-int-01/rev2
(cd "$d" && sha256sum -c SHA256SUMS.txt)
python3 -B tools/rc-int-01/qualification/public/check.py "$d/arm926.json"
~~~

Il trasferimento dei risultati consolidati nell'indice Collaudi della wiki principale spetta ai responsabili dell'integrazione autorizzata.

## Review indipendente successiva a G2

**Sperimentale, solo host.** Per riprodurre la revisione congelata usare `8749da7`. Le immagini e i risultati G2 sopra restano associati a quel commit. Le [prove della review](evidence/rc-int-01/review-01/host.json) e il [digest](evidence/rc-int-01/review-01/SHA256SUMS.txt) riguardano il solo ramo di revisione.

- Un cron completo poteva convivere con un servizio SysV assente. Ora l'audit dei profili richiesti controlla anche S43, S44, S46 e S54. Media rimane opzionale nei profili privi del pacchetto.
- Il selettore S1 controllava i digest elencati ma accettava anche un sottoinsieme corretto. Ora richiede tutte le otto voci distinte. La verifica di completezza integra quella del contenuto. Verificare anche la selezione S0/S1 e il ritorno con i file reali prima di adottarla.
- Il rientro tardivo dei servizi conservava un lock esclusivo incompatibile con il lock condiviso chiesto da Media. Ora S58 riprende la lista nella fase clienti, con protezione condivisa e serializzazione per volume. Una sonda fallita consuma un tentativo. Un lock di gestione Media occupato conserva il lavoro senza consumare un tentativo. Il nuovo comando e il chiamante devono essere distribuiti insieme. Verificare su guest più servizi, proprietà del volume, spegnimento e ripristino prima di una prova fisica.
- Il prototipo MISSED resta fuori dalla serie kernel. In due giri con una sola accettazione NAPI, il riarmo subordinato al completamento passa da due scritture a una. Restano da verificare IRQ reali, arresto, NETPOLL e ripresa sotto pressione. Nessuna inferenza sulle prestazioni del silicio.

Dalla radice del ramo, con sorgenti Buildroot e Linux già disponibili e gli oggetti Git Ethernet storici

```sh
python3 -B buildroot/full-system/workload/test-launch.py "$BUILDROOT"
python3 -B buildroot/full-system/samba-s1/test-manifest.py
python3 -B buildroot/full-system/storage-layout/test-raid-media.py
python3 -B tools/rc-int-01/ethernet/review/missed.py "$LINUX" --repo "$PWD"
```

Per il rientro usare la serie e le immagini originali G2. Conservare separatamente i nuovi artefatti. La procedura di rollback alla root r4 ripristina anche la sua tabella cron ridotta.
