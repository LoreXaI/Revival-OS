# Collaudi

[SMART-FINAL-01 · RC2, termica e turno SMART completato](smart-final-01.md)

[SMART-01 · Inventario SMART-CORE, SMART-ADMIN e OPT-04](smart-01.md) · Analisi precedente alla RC2

[1.91 · H3 installata e ripresa delle prove](h3-191.md) · [LCD-EVENT sul Feroceon](h3-191.md#lcd-event) · [Qualifica eSATA](sata-01-r.md#scheda)

[RAID1-BBL-01 · Integrità residua dopo il recupero](raid1-bbl-01.md) · [RAID1-BBL-02 · Ispezione e attivazione assistita](raid1-bbl-02.md)

[E256-M16 · Decisione e misure fisiche](grow-phy-01.md) · [GROW512 · Qualifica integrata](grow512-191.md) · [RAID1-READ-03 · RC2 e anticipo selettivo](raid1-read-03.md) · [RAID1-READ · Distribuzione delle letture](raid1-read-phy.md) · [OPT-03 · Monitor LCD e supervisione](opt-03.md) · [HR-SOFTIRQ-01 · Periodicità RX e DIAG v2](hr-softirq-01.md) · [ASYM-01-PHY · Ricezione e copie](asym-01-phy.md) · [OPT-02-PHY · NFS e lettura anticipata](opt-02-phy.md) · [SCHED-00 e carico durante il check](sched-00.md) · [SATA-01-R e porte del 7042](sata-01-r.md) · [OPT-01 · Samba CTR e MC-14](opt-01.md) · [RAID1 LDMIA-U nella 1.91](raid1-191.md) · [Modifiche rispetto alla 1.90](../changelog.md)

[Dashboard 1.91 · integrazione e limiti delle prove LED](console-191.md)

[Candidata sperimentale 96](p4.md#cosa-cambia-nella-composizione-96) · [Avvio fisico e recupero](p4.md#quale-versione-e-avviata-sul-nas) · [Rami e tag](evidence/p4/installazione-96-v1/rami.csv) · [ETH-06 e P4](p4.md#quali-risultati-di-eth-06-cambiano-p4) · [38 obiettivi e limiti delle prove](evidence/p4/consolidamento-96-v1/obiettivi.csv)

[P4 nella candidata 1.91](p4.md) riunisce inventario, prove ARM926 e confronto a riposo sul NAS. Vedi anche il [changelog](../changelog.md).

[Annullare un download](rtorrent.md#annullare-un-download) documenta la pulizia selettiva e la prova con 581 file. [BEP 9 nella candidata 1.91](rtorrent.md#richieste-dei-magnet-nella-candidata-191) riporta i tempi delle richieste in chiaro e la correzione MSE con bitfield frammentato. Il [collaudo della candidata sul NAS](rtorrent.md#collaudo-funzionale-della-candidata-sul-nas) attesta il pulsante, l’acquisizione dei metadati e l’avvio del download sul TS-419P+ con `596a925`.

[Origini dell'avvio e programmazione NOR](boot-nor.md) raccoglie la prima prova fisica, il replay delle interruzioni e la verifica dei margini del kernel per la 1.91.

[BAY-01 · Avvio dei dischi](bay-01.md) confronta la sequenza software QNAP e Revival OS e indica quali misure servono per ricostruire l'alimentazione delle baie.

[Primo volume e frontale della dashboard](../domains/dashboard.md#primo-volume-dati-e-frontale) raccoglie la prova ARM926 di creazione del volume, accesso SMB3 e verifica in Firefox. [Dischi e volumi](../domains/dashboard.md#dischi-e-volumi) documenta anche le porte SATA e la selezione in Esplora file. La [verifica fisica](../domains/dashboard.md#verifica-sul-ts-419p) riguarda le due porte occupate.

**SYS-01 · Protezione storage.** [Consegna dei campioni, contesa e ripresa](sys-01-functional.md) documenta la correzione integrata nella candidata 1.91, le prove di guasto in laboratorio e la verifica sul NAS. La politica termica resta invariata.

Il collaudo della candidata [Concessioni Samba per account](accounts.md) verifica la coerenza tra regola della condivisione principale e riepilogo nella dashboard.
Vai alla [gestione dei posti dopo la cancellazione](accounts.md#posti-disponibili-dopo-la-cancellazione-di-un-utente) e alle [prove ARM926 di UID-191](evidence/accounts/uid-191-c-v1/checks.json).

[Aree private sul RAID esistente](private-areas.md) raccoglie la matrice SMB sul TS-419P+, i controlli in QEMU e le verifiche ancora necessarie prima della stabile.

[Samba S1 nella candidata 1.91](samba-s1.md) documenta la [scelta all’avvio e il ritorno a S0](samba-s1.md#costruzione-e-selezione), [la prova di avvio su H3](samba-s1.md#avvio-automatico-verificato-su-h3), le prove fisiche isolate e le [letture autenticate sul servizio ordinario](samba-s1.md#lettura-autenticata-sul-servizio-ordinario). La sezione [Gruppi nativi](samba-s1.md#gruppi-nativi-nella-r5-corretta) documenta anche il passaggio fra le due root r5 e la conservazione dei permessi.

Il [collaudo della 1.90](v1.90.md) documenta l’aggiornamento firmato RC25 → 1.90 sul TS-419P+ fisico e le prove sulle immagini esatte in emulazione.

La qualifica di Revival OS distingue il collaudo sul QNAP TS-419P+, le prove ARM926 in QEMU, il test degli asset in Firefox e le fixture locali. Per ogni risultato registra la versione o l'hash dell'artefatto, la configurazione provata e l'esito. Una stessa funzione può essere coperta in più ambienti, con prove diverse.

La [scheda prestazioni](performance.md) raccoglie le misure di rete, storage, applicazioni e diagnosi SMART con le condizioni dei rispettivi banchi.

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

## Revisione visiva della dashboard

Per ogni vista registrare compito, ruolo, tema, larghezza utile, stato iniziale e risultato atteso. Eseguire il percorso con dati sintetici distinguibili e ripeterlo in uno stato critico. In Esplora file, per esempio, provare a scegliere il file corretto fra nomi simili e verificare quale nome apre il comando **Rinomina**. Una schermata già selezionata non dimostra che la scelta fosse comprensibile.

Seguire la [procedura di confronto](../domains/dashboard.md#come-valutare-una-nuova-interfaccia). Riportare separatamente il giudizio visivo, le azioni provate e i limiti di accessibilità e prestazioni. Per tornare alla versione precedente della procedura consultare il piano e il design al commit `6da3ef8`. Questa modifica documentale lascia invariati firmware e dashboard installati.
