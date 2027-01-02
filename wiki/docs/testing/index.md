# Collaudi

**[GROW-PHY-01 · E256-M16 installata e consolidata nella candidata](grow-threshold-01.md#grow-phy-01)** · Misure fisiche H3, confronto con G512 e limiti del simulatore.

[GROW-THRESHOLD-01 · Confronto delle soglie, READ-04B e doppia Gigabit](grow-threshold-01.md)

**[GROW-FINAL-02 · Serve ancora il credito da 16 MiB?](grow-final-02.md)** · Controprove senza credito, costo delle anteprime e scelta per la 1.91.

**[GROW-FINAL-01 · Conviene rinnovare a metà finestra?](grow-final-01.md)** · Confronto delle quattro build H3, stabilità del credito e criterio di qualifica.

**[ALIGN-01B · Perché GROW può restare a zero?](align-01b.md)** · Ordine delle READ, credito per apertura, cache condivisa e rinnovo.

**[ALIGN-01 · Quale configurazione conviene per la 1.91?](align-01.md)** · Frontiere a domanda fissa, p99 fisico e simulato, regressioni ARM e scheda per A e B.

**[PIPELINE-01 · Dove si perde la sovrapposizione fra disco e rete?](pipeline-01.md)** · GROW512, cache parziale, NFS, SMB e consegna su due porte.

**[RAID1-READ-04 · Quando serve il secondo disco?](raid1-read-04.md)** · Primo MiB, credito della page cache, testine e domanda simultanea. [04B](raid1-read-04.md#04b-conviene-modificare-md) approfondisce il ritiro del credito e il recupero su errore.

**[RAID1-READ-03B · Quanto costa anticipare il marcatore?](raid1-read-03b.md)** · NATIVE512, BOUNDED e previsione della continuità.

**[RAID1-READ-03 · Quanto dura la crescita?](raid1-read-03.md)** · GROW512 e ADAPTIVE fra letture lunghe, tagli e servizi.

**[OPT-04 · Quanto costa Health?](opt-04.md)** · Lettura degli intervalli S7.

**[SIM-09 · Quali prove fare su DIAG v3?](sim09.md)** · [CPU H3 RC2](sim09.md#h3-rc2) e selezione delle prove TX, RA e RX.

**[TCP-CREDIT-01 · Credito RX e pacing TX](tcp-credit-01.md)** · Verifica ARM, NFS persistente e selezione delle politiche.

**[TCP-CREDIT-03 · Si può intervenire prima del lavoro costoso?](tcp-credit-03.md)** · Servizi, ritardo del lettore, credito e ammissione.

**[TCP-CREDIT-02B · Quando il credito protegge dal sovraccarico?](tcp-credit-02b.md)** · Scarti, recupero e tempi del mittente.

**[TCP-CREDIT-02 · Conviene anticipare la decisione?](tcp-credit-02.md)** · Timer, domanda applicativa e riuso della cache.

**[Kirkwood 1.91 · Tempi H3](h3-timing.md)** · Ethernet, CPU a riposo e letture RAID1.

**[DIAG v3 · Quale immagine sottoporre ad A e B?](diag-v3.md)** Guard, anticipo selettivo e recupero RAID1. [Parallelismo nativo e blocchi residui](diag-v3-storage.md).

**[TX-RECLAIM-01 · Quando recuperare i descrittori TX?](tx-reclaim-01.md)** Patch ARM, credito TCP, TLP e prove per il Feroceon.

**[RAID1-READ-02 · Come limitare l’anticipo durante la lettura?](raid1-read-02.md)** Confronti NFS, riduzioni dopo errore e pressione della memoria.

**[RAID1-READ-01 · Quando aiuta leggere da due dischi?](raid1-read-01.md)** Anticipo sul volume e per file, modello HDD, modulo sperimentale e controlli sul secondo lettore.

**[ASYM-01 · Selezione Ethernet e RX-PAGE](asym01-selezione.md)** · Riserva statica, tmpfs, ext4 modulare e ripristino su errore nel guest.

**[ASYM-01 · Limite RX e riserva](asym01-rx.md)** · Verifica del ricevitore 84a e confronto RX128/160/256 per B.

**[ASYM-01 · Crediti NAPI](asym01-crediti.md)** · TX, refill e costi identificabili.

**[ASYM-01 · Quanto costa ricevere un ACK?](asym01.md)** · DMA, RX, due flussi e cadenza al MAC.

**[OPT-02-PHY · Dove conviene anticipare?](opt02phy.md)** · Letture lunghe, cancellazioni, concorrenza NFS e stato del banco.

**[OPT-02 · Quale limite conviene cambiare?](opt02.md)** · NFSD, anticipo di md0, Lighttpd e sensibilità TX.

**[SCHED-00 · Quando avanza il check?](sched00.md)** · Misure isolate, carico tardivo e limiti del confronto.

**[SIM-08 · Ritmo del check RAID](sim08.md)** · Riscontro nel guest ARM926, decisioni MD e verifiche da distinguere sulla 96. [Credito, barriere e domanda CPU](sim08.md#come-distribuire-il-check-a-100-hz).

**[PHY-01 · Riscontro fisico](phy01.md)** · Secondo turno chiuso. [Check RAID1 della candidata 96](phy01.md#quanto-avanza-la-96-senza-client) · [Misure per una sessione diagnostica separata](phy01-sonde.md) · [Trasferimento dei modelli sulla 96](phy01.md#quali-componenti-del-simulatore-vanno-rivisti).

**[Replay TCP · Dove cade la pausa?](tcp-replay.md)** · Classificazione delle ritrasmissioni e previsione della prima scrittura.

**[MEM-04C · Geometria delle letture](mem04c.md)** · [Confronto fisico in RAM](mem04c-ram1.md) · [Decisioni e qualifiche](mem04c-decisioni.md). · [PCIe e costo CPU](mem04c-pcie.md)

**[MEM-04B · Memoria TCP e servizi concorrenti](mem04b.md)** · Samba, HTTP e rilascio del credito durante la scrittura.

**[MEM-04 · RAM e lavoro utile](mem04.md)** · [Ammissione TCP e Samba](mem04-tcp.md) · [Precedenti e alternative](mem04-fonti.md).

**[SIM-07C · Origine delle ritrasmissioni](sim07c.md)** · Dal mittente al lettore attraverso la coda Ethernet. [Raffiche, timer e riscontri](sim07c-meccanismi.md).

**[Origine delle ritrasmissioni](ritrasmissioni.md)** · Confronto fra i due estremi TCP, geometria SMB e pause di servizio.

**[SIM-07 · Concorrenza su un core](sim07.md)** · Tempo fra consegne SMB e avanzamento degli altri servizi durante la verifica RAID. [SIM-07B](sim07.md#sim-07b-quali-attese-riusciamo-a-spiegare) approfondisce le pause TCP e i segnali di saturazione.

**[HW-TX-01](hw-tx-01.md)** · Clock fisico, raffiche e limiti del 6282. [HW-TX-02](hw-tx-01.md#hw-tx-02) verifica la lettura del risultato del probe in RAM.

**ETH-06 F6** · [Quali modifiche meritano la qualifica?](eth06-f6.md) Lotti S1 Direct, pause, duplicati TCP e costo delle due porte.

**Turno 85** · [Confronto F2 e F5 con le previsioni congelate](eth06.md#che-cosa-cambia-per-f6-dopo-eth-t0). GE0, 14 finestre valide su 17. Due confronti OFF/ON/OFF completi a memoria costante. Nessuna ricalibrazione o promozione.

**ETH-T0** · [Avvio fisico con RAID1](eth06.md#che-cosa-e-stato-verificato-sul-nas-nel-turno-85) · [Recupero, stessa USB e ciclo delle sonde](eth06.md#quale-rischio-comporta-il-passaggio-a-qts) · [Bilancio dei 38 obiettivi](eth06-coverage.md#punto-di-controllo-sui-38-obiettivi)

**Doppia Ethernet su H3** · [Misure TCP e CSV](eth06.md#misure-tcp-per-porta-e-direzione) · [Una o due porte a pari offerta](eth06.md#quanto-costa-distribuire-la-stessa-offerta-su-due-porte) · [Stato F0–F6](eth06-coverage.md#riesame-dei-35-obiettivi-prima-di-f6)

**SMB e servizi** · [Copia fisica interrotta a 3.520 MiB](eth06.md#copia-lunga-dal-raid-fisico-al-client-linux) · [Letture simultanee nel guest](eth06.md#cosa-cambia-con-piu-read-in-volo) · [Concorrenza con il controllo RAID1](eth06.md#quanto-incide-un-controllo-raid-durante-il-get) · [Riproduzione DLNA](eth06.md#si-interrompe-il-video-mentre-continua-laudio)

**ETH-06** · [Ritmo delle READ su Linux](eth06.md#una-o-due-read-in-volo-cambiano-il-ritmo-delle-consegne) · [SMB oltre 4 GiB e video durante il completamento aMule](eth06.md#trasferimenti-lunghi-e-riproduzione-concorrente) · [P4 su H3, riposo e risveglio](eth06.md#p4-derivata-e-condizioni-del-confronto) · [Riconnessione automatica su F1 e F4](eth06-coverage.md#riconnessione-automatica) · [Osservatori di sistema su F5 e F6](eth06-coverage.md#osservatori-di-sistema)

**S1 su H3.** [Direct e CPU del worker, sei coppie](eth06.md#sei-coppie-stock-e-direct-su-h3) · [Cinque GET consecutivi](eth06.md#cinque-get-consecutivi-su-h3) · [Stock-03 e Direct-03 verificati sul piano funzionale](eth06.md#s1-stock-su-h3-e-confronto-del-worker) · [Costo dei socket AF_ALG](eth06.md#quanto-vale-il-riuso-dei-socket-af_alg) · [Stato e ordine delle verifiche](eth06-coverage.md#prossime-decisioni) · [SATA-02 e riscontro SMART](eth06.md#risveglio-attraverso-uno-stato-ata-incerto) · [Guardiano e censimenti di Samba](eth06.md#guardiano-c-su-h3-e-finestra-sotto-carico).

Il [laboratorio Kirkwood](kirkwood-sim.md) riproduce offline la contesa fra Ethernet, SATA e lavoro applicativo sulla r4.

Le [prove isolate sulle identità](identity.md) distinguono i permessi della singola condivisione dall'identità usata sui file.

La [quiete r5 in QEMU](eth06.md#quiete-dei-servizi-r5-in-qemu) separa il lavoro periodico dei servizi da quello degli strumenti del banco. Il [registro di copertura ETH-06](eth06-coverage.md) raccoglie i verdetti per obiettivo e le prove mancanti. Il [dossier ETH-06](eth06.md) distingue la variabilità di Samba, il riferimento TCP fra PC e il costo della segmentazione nella Gigabit del NAS.

Il [dossier MEM-03](mem03-close.md) confronta il lavoro del lettore durante la parità e riporta il controllo Samba, la decisione per la 1.91 e il confronto fra XOR nativo e DMA QD1.

Il [ponte QK-01](qk01.md) verifica quali richieste raggiungono ogni membro del RAID in QEMU e ne riproduce il lavoro sul controller simulato. Il [profilo di rete](qk01.md#come-cambia-la-prova-con-nfs-sullhost) confronta NFS locale e NFS via scheda virtuale, anche con SMB e recheck.

Il [collaudo della 1.90](v1.90.md) documenta l’aggiornamento firmato RC25 → 1.90 sul TS-419P+ fisico e le prove sulle immagini esatte in emulazione.

La qualifica di Revival OS distingue il collaudo sul QNAP TS-419P+, le prove ARM926 in QEMU, il test degli asset in Firefox e le fixture locali. Per ogni risultato registra la versione o l'hash dell'artefatto, la configurazione provata e l'esito. Una stessa funzione può essere coperta in più ambienti, con prove diverse.

La [scheda prestazioni](performance.md) raccoglie le misure di rete, storage, applicazioni e diagnosi SMART con le condizioni dei rispettivi banchi.

Il [costo degli interrupt SATA sulla 96](phy01-sonde.md#quanto-si-puo-misurare-sul-7042) distingue il lavoro per ingresso, porta e risposta sul banco ARM simulato. La [ricerca sul SATA Marvell della r4](sata-mv.md) identifica il controller dei due membri RAID1 e confronta gli interrupt di storage e rete durante il check.

| Ambiente | Cosa verifica | Riferimento |
| --- | --- | --- |
| **TS-419P+ fisico** | Avvio e riavvio ordinato, recupero dei servizi, RAID1 con due dischi e misure dei percorsi CESA sul Kirkwood. | [Risultati della RC25](rc25.md) |
| **ARM926 in QEMU** | Avvio dell'immagine, aggiornamento e ritorno alla root precedente, account e servizi effettivi con dischi e rete del guest. | [Evidenze pubbliche della RC25](https://github.com/LoreXaI/Revival-OS/blob/main/docs/evidence/v1.0-rc25/README.md) |
| **Firefox** | Navigazione, stato dei controlli, moduli e messaggi usando risposte API di fixture. Il test sugli asset estratti verifica anche che l'immagine contenga la dashboard generata con le funzionalità previste. | [test-settings.py](https://github.com/LoreXaI/Revival-OS/blob/main/ui/phase4/test-settings.py) |
| **Host Linux** | Casi ripetibili con dati sintetici, errori controllati e processi sostitutivi per sensori, storage e servizi. | [Fixture automatizzate](#fixture-automatizzate) |

## Fixture automatizzate

| Area | Copertura | Fixture |
| --- | --- | --- |
| Aggiornamento di sistema | Avvio dal soccorso ARM926, convalida dell'immagine scritta, aggiornamento interrotto e rollback. Il percorso per le immagini esatte controlla anche p2 e GPT. | [test-usb-release-rescue-qemu.py](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/test-usb-release-rescue-qemu.py) |
| HTTPS e amministrazione | API installate in ARM926, origine, ruolo, isolamento fra utente e amministratore, gestione dei log e concorrenza durante lo svuotamento. Per le sessioni con cookie il caso dedicato si seleziona con `--history-actions`. | [test-image-qemu.py](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/package/revival-lan-observer/test-image-qemu.py) · [test-web-auth-qemu.py](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/package/revival-lan-observer/test-web-auth-qemu.py) |
| RAID e volumi | Dischi virtuali, modalità native MD, crescita, ricostruzione e operazioni selettive su volumi indipendenti. | [test-native-raid-modes-qemu.py](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/storage-layout/test-native-raid-modes-qemu.py) · [test-storage-volumes-qemu.py](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/storage-layout/test-storage-volumes-qemu.py) |
| SFTP dati | OpenSSH in ARM926, porte, gruppi, chroot, trasferimento, revoca e ritorno del volume. | [test-sftp-data-qemu.py](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/remote-access/test-sftp-data-qemu.py) |
| SMART, eventi e ventola | Stato e identità dei dischi, cache e protezione standby, retention e presa visione degli avvisi, isteresi e ritorno alla massima velocità quando un dato necessario non è valido. | [test-storage-health.py](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/test-storage-health.py) · [test-storage-events.py](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/storage-events/test-storage-events.py) · [test-adaptive-fan.py](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/thermal-autonomy/test-adaptive-fan.py) |
| Applicazioni | Confinamento del daemon aMule, streaming diretto con richieste HTTP Range e riuso dei dati rTorrent con controllo dell'integrità e della concorrenza. | [aMule in QEMU](https://github.com/LoreXaI/Revival-OS/blob/main/apps/amule/test-runtime-qemu.py) · [Revival Media in QEMU](https://github.com/LoreXaI/Revival-OS/blob/main/apps/media/test-media-qemu.py) · [verifica del riuso rTorrent](https://github.com/LoreXaI/Revival-OS/blob/main/apps/rtorrent/web/test-rtorrent-reuse.py) |

Dalla radice del repository si possono ripetere queste fixture locali con Python 3 e i programmi indicati nei relativi script.

```sh
python3 buildroot/full-system/storage-events/test-storage-events.py
python3 buildroot/full-system/test-storage-health.py
python3 buildroot/thermal-autonomy/test-adaptive-fan.py
```

Le prove Firefox richiedono anche `firefox` e `geckodriver`. Per il controllo di rilascio, passa `--public` con la directory degli asset web estratti dall'immagine finale. Per le fixture QEMU, consulta `--help` nella versione dello script che corrisponde al sorgente in prova. Usa immagini e dischi di laboratorio separati. [Test Firefox](https://github.com/LoreXaI/Revival-OS/blob/main/ui/phase4/test-settings.py) · [Profili di build](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/README.md)

Le verifiche dei sensori tramite fixture simulano gli ingressi. I tempi di standby ATA, la risposta del PIC e il comportamento termico dipendono anche dai dischi, dal controller e dallo chassis. La qualifica fisica documentata riguarda il TS-419P+ e il suo RAID1 a due membri. [Perimetro fisico della RC25](rc25.md#perimetro-della-qualifica)
