# Collaudi e qualifiche

[1.91 · GROW-PHY-01, scelta E256-M16 e allegati](laboratorio.md#grow-phy-01)

| Ambito | Dove trovare le prove |
| --- | --- |
| Stabile 1.90 | [Aggiornamento dalla RC25 sul TS-419P+ e prove in QEMU](v1.90.md) |
| Anteprima sorgente 1.91-rc1 r4 | [Qualifica storage del tag pubblicato](https://github.com/LoreXaI/Revival-OS/blob/v1.91-rc1-r4/docs/evidence/v1.91-rc1/storage-r4.md) |
| Laboratori e archivi | [Consolidamento 02 e replay R-ML-03](consolidamento-02.md) |
| Candidata 1.91 RC2 | [SMART, termica, archivio e READ-03](laboratorio.md#rc2) · [H3 installata, LCD-EVENT ed eSATA](laboratorio.md#h3-191) · [NFS e interrupt del 7042](laboratorio.md#opt-02-phy) · [CTR, MC-14 e SATA](laboratorio.md#opt-01) · [Check e servizi](laboratorio.md#sched-00) · [RAID1 LDMIA-U e installazione](laboratorio.md#raid1-191) · [Changelog rispetto alla 1.90](https://github.com/LoreXaI/Revival-OS/blob/candidate/1.91/wiki/docs/changelog.md) |
| Base sperimentale 96 | [Composizione 96 e avvio fisico](laboratorio.md#candidata-191-composizione-96) · [Rami attivi e archivio](laboratorio.md#dove-prosegue-il-lavoro) |
| Base storica 1.91 r5 | [Componenti integrati, verifiche e limiti della r5](laboratorio.md#candidata-191-r5) · [Storage e prove Samba su H3](laboratorio.md#sincronizzazione-storage-e-prove-samba-su-h3) · [F1111, riposo e servizi](laboratorio.md#f1111-riposo-e-servizi-della-candidata) |
| Codice macchina della 96 | [Costi ARMv5 e verifiche sugli ELF](costi-armv5.md) |
| Quale intervento provare | [Opportunità di ottimizzazione](opportunita.md) e prove che potrebbero escluderle |
| Ricerca sperimentale | [Registro delle campagne](laboratorio.md), inclusi i risultati negativi e i criteri per riaprire una ricerca |
| Prime qualifiche | [XOR/DMA, Linux MD, contesa CESA, cache e regressioni hardware](archivio-hw1.md) |
| Archivio RC25 | [Qualifica e identità delle immagini storiche](rc25.md) |

Per confrontare le [prestazioni misurate](performance.md) verifica versione, carico e banco di prova. Per scegliere quanto verificare in base al rischio usa il [Metodo Revival 1.1](metodo-laboratorio.md#quanto-metodo-serve). Per le campagne segui le [regole di deposito degli allegati](metodo-laboratorio.md#dove-depositare-le-prove).

## Copertura per ambiente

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
