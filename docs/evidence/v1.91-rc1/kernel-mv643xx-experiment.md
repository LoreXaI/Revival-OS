# Prima serie sperimentale mv643xx_eth su Revival r4

Il ramo `experimental/mv643xx-eth` parte dal tag `v1.91-rc1-r4`, commit `8e196b6`. Importa separatamente i due commit della ricerca `e0b1b7d` e `ce2a555`. Le patch del MAC risiedono nella [serie sperimentale](../../../kernel/patches/6.12/ethernet/series). La serie ordinaria di Buildroot e del kit continua a descrivere la r4.

Le prove successive di C0, C1, C2 e dei parametri di coalescenza sul TS-419P+ sono nel [rapporto della serie C](kernel-mv643xx-c-series-results.md). La [matrice delle taglie READ](smb-arm926-read.md) riporta i risultati funzionali in ARM926.

## Modifiche

| Patch | Intervento | Confronto |
| --- | --- | --- |
| ETH-00 | Statistiche del poll per porta, via `ethtool -S`, abilitate a compilazione. Distinguono descrittori TX, RX consumati e consegnati a GRO, refill, maschere pendenti e richieste di ripoll. | Driver r4 con contatori. |
| ETH-01 | Credito di 64 descrittori TX per callback, a turni di 16 e con rotazione delle code. Una coda RX può avanzare nella stessa callback. RX e refill condividono ancora il proprio budget. | Isola la separazione TX. |
| ETH-02 | Credito separato di 64 slot di refill, anch’esso a turni di 16. Rifornisce buchi precedenti e fra i gruppi RX. Differisce l’allocazione fallita e il mapping RX fallito tramite il timer della porta. | Isola la separazione del refill e la relativa gestione degli errori. |
| ETH-03 | Riorganizza la selezione delle code e il completamento NAPI. | Tracce host coincidenti con ETH-02. |
| ETH-04 | Aggiunge un turno limitato per recuperare buchi già presenti e differisce le sole code fallite. | Misura il recupero del ring e il costo aggiuntivo per poll. |

Freebox aveva proposto di addebitare al budget NAPI il solo RX. Revival conserva limiti espliciti ai lavori ausiliari sul single-core ed esercita le transizioni introdotte fra le tre patch. Le 64 unità per credito sono valori di laboratorio. Il conteggio TX è per descrittore, quindi uno skb segmentato può usare più turni. Il reclaim forzato su discesa del link usa il percorso esistente. [Proposta Freebox](https://lists.openwall.net/linux-kernel/2015/03/04/1218)

In ETH-01 il poll positivo conferma e trasferisce le cause hardware alle maschere di lavoro. IRQ e timer programmano il poll con gli interrupt mascherati. L’IRQ è riabilitato dopo un completamento NAPI riuscito. L’arresto della porta coordina rilascio, riarmo e lifetime dei ring. A budget zero si recuperano solo completamenti TX e il timer RX conserva il proprio stato. ETH-02 conta nel budget RX i soli descrittori RX consumati, inclusi gli scarti. Un ritorno pari al budget può anche richiedere un altro poll per lavoro ausiliario. I contatori conservano separatamente RX effettivo e valore restituito. [Contratto Linux NAPI](https://docs.kernel.org/6.12/networking/napi.html) · [Contatori e interpretazione](kernel-mv643xx-counters.md)

Se un’allocazione o mapping RX fallisce, il ring mantiene il buco senza cederlo alla DMA. Il timer ritenta dopo circa 100 ms e la porta può servire gli slot già disponibili. Un fallimento può rinviare il refill anche sulle altre code della stessa porta. Con 64 RX in ogni poll per un intervallo sostenuto, il credito 64 può mantenere un deficit precedente. Il teardown rilascia le mappature RX rimaste dopo l’arresto della porta. Questi limiti e l’effetto dell’aggiornamento delle cause sulla frequenza IRQ richiedono riscontro sul MAC.

## Recupero del refill con RX sostenuto

ETH-03 separa le responsabilità del poll preservando le decisioni osservate nelle fixture. Le tracce delle fixture coincidono con ETH-02, sia a contatori accesi sia a contatori spenti. ETH-04 limita a 16 slot il recupero aggiuntivo per poll in presenza di buchi residui. In una fixture con 64 RX in ogni callback, il debito di 64 slot resta costante con ETH-02 e ETH-03. Con ETH-04 scende a 48, 32, 16 e infine zero. La fixture usa callback, ring e fallimenti sintetici. Il beneficio su softirq, scarti e CPU disponibile per Samba resta da misurare sul MAC. [Contratto Linux NAPI](https://docs.kernel.org/6.12/networking/napi.html)

## Riscontro sulla r4 di partenza

Una prova fisica di 25 s con RAID inattivo ha riutilizzato la Samba 3.1.1 cifrata del NAS in un’istanza temporanea a sola lettura, limitata al client del banco. I due file sintetici da 96 MiB erano residenti ai due estremi della prova. Durante la finestra l’array ha comunque registrato 1.464 settori letti. File, condivisione temporanea e credenziali effimere sono stati rimossi e il listener Samba ordinario è rimasto operativo.

Il client ha ricevuto 16 MiB SMB verificati nella finestra, pari a 0,64 MiB/s, e 1.050 MiB NFS, pari a 42,0 MiB/s. Nei primi 12,000 s osservati dal client SMB il file locale era fermo. In quell’intervallo NFS ha completato 488 MiB. Le letture dello stesso socket TCP hanno misurato un incremento di 46.336 byte ricevuti al client e altrettanti confermati al NAS. Nei 27 campioni sul NAS il massimo della coda TCP di invio era zero, con zero ritrasmissioni campionate sulla connessione. I campioni hanno cadenza nominale di 400 ms e la fascia di allineamento degli orologi è circa 200 ms. [Dati del pilota r4](smb-server-data/r4-ethernet-tcp-pilot.json) · [Campioni anonimi](smb-server-data/r4-ethernet-tcp-samples.json) · [Campionatore TCP_INFO](tools/ethernet/tcp-diag.c) · [Riduzione delle ricevute](tools/ethernet/reduce-tcp-pilot.py)

Questo episodio sposta l’attenzione sul tratto precedente all’accodamento della risposta dati. I campioni a coda vuota lasciano aperti intervalli più brevi fra letture e attese nel processo Samba, nello scheduler o nella preparazione del messaggio. La misura riguarda l’avvio di un trasferimento e una sola finestra fisica. Resta distinto il vuoto interno osservato nel [pilota storico](kernel-preliminary.md).

Il costo dei buffer Samba/GnuTLS rimane un filone applicativo autonomo. Una misura dall’esito di READ alla trasformazione e all’invio, insieme alla memoria per risposta, può attribuire meglio la pausa. Il limite SMB READ e l’autenticazione dei messaggi seguono la r4. [Percorsi applicativi](kernel-services.md)

## Compilazione e verifiche funzionali

La serie si applica senza fuzz al Linux 6.12.119 verificato e alle patch r4. `checkpatch.pl --no-signoff` ha registrato zero errori e zero avvisi sulle tre patch. Il driver è stato compilato anche con NETPOLL nelle prove di sviluppo. Le due build complete LCD Lab ARM hanno prodotto `zImage` da 1.653.176 e 1.654.312 byte. Le loro configurazioni differiscono per il solo interruttore dei contatori. Nessun avviso `mv643xx_eth.c` registrato nel log Kbuild con `W=1`. [Impronte delle build](smb-server-data/mv643xx-arm-builds.tsv)

- ETH-00 ha superato i casi di contabilizzazione, retry e budget zero. Le istruzioni del poll con i contatori disattivati coincidono nel confronto ARM normalizzato con la r4. La build con contatori attivi introduce letture del clock, campioni di ownership e una breve sezione critica.
- Per ETH-01 ed ETH-02, con contatori attivi e disattivati, sono passate 9.504 combinazioni di carico e 2.295 combinazioni di selezione delle code per configurazione. I casi mirati includono completamento NAPI rifiutato, mascheramento IRQ, RX durante backlog TX e fermata prima del riarmo.
- Il refill ETH-02 ha superato 33.927 casi indirizzati su allocazione, errore di mapping, wrap, avvio parziale e rilascio. Le fixture usano ASan/UBSan e parti del sorgente reale con stub per ring, DMA, timer e interrupt.

Il TS‑419P+ del pilota eseguiva la r4. Le nuove immagini ARM rappresentano una verifica di compilazione. Le fixture host non misurano il comportamento reale di IRQ, registri o DMA sul Kirkwood. Con `MV643XX_ETH=y` il driver richiede un avvio di laboratorio con il kernel corrispondente. [Supporto schede ARM in QEMU](https://www.qemu.org/docs/master/system/target-arm.html)

## Ripetere la preparazione e le fixture

Dalla radice del ramo sperimentale, con archivio Linux e configurazione LCD Lab già disponibili.

```sh
kernel/scripts/prepare-mv643xx-lab.sh "$LINUX_ARCHIVE" "$LAB_SOURCE" eth02
mkdir "$LAB_BUILD"
cp "$LCD_LAB_CONFIG" "$LAB_BUILD/.config"
make -C "$LAB_SOURCE" O="$LAB_BUILD" ARCH=arm CROSS_COMPILE="$CROSS_COMPILE" olddefconfig
make -C "$LAB_SOURCE" O="$LAB_BUILD" ARCH=arm CROSS_COMPILE="$CROSS_COMPILE" W=1 -j2 zImage
driver="$LAB_SOURCE/drivers/net/ethernet/marvell/mv643xx_eth.c"
tests=docs/evidence/v1.91-rc1/tools/ethernet
DIAG=0 bash "$tests/poll/host.sh" "$driver"
DIAG=1 bash "$tests/poll/host.sh" "$driver"
python3 "$tests/refill/check.py" "$driver"
```

Per ripetere ETH-00 prepara lo stadio `eth00` in una directory nuova ed esegui `python3 "$tests/test-eth00.py" "$driver"` sul file di quello stadio. Per la build con diagnostica abilita `CONFIG_MV643XX_ETH_POLL_STATS` con `scripts/config`, poi riesegui `olddefconfig` e la compilazione. Usa `stock`, `eth00`, `eth01` ed `eth02` per confronti incrementali.

Il confronto fisico del candidato parte da SMB e NFS isolati, poi li combina con NFS limitato e libero, e include un controllo con check MD. I criteri sono integrità, avanzamento applicativo, CPU/MiB, andamento delle code e contatori del MAC, con repliche isolate per versione. Equità più aggressiva, riciclo buffer, BQL, coalescenza e sincronizzazione cache restano candidati di ricerca.

La matrice di undici kernel LCD Lab, le due review e la sequenza di confronto sono nella [preparazione del banco fisico](kernel-mv643xx-physical.md).
