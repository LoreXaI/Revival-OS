# Quali porte SATA riconosce la 1.91?

**SATA-01-R · TS-419P+ 6282 LCD · 30 dicembre 2026.** Il NAS espone due porte del Kirkwood e quattro del Marvell 7042. I due membri RAID1 restano sul 7042. La candidata standalone incorpora ora nella propria ricetta **H3-01B**, già caricato sul NAS. La ricostruzione restituisce gli stessi byte. Le due prese eSATA attendono la [prova con dischi dedicati](#scheda).

[Collaudi](index.md) · [Installazione 96](p4.md) · [H3 installata](h3-191.md) · [Avvio storico OPT-01](opt-01.md) · [Identificazione in dashboard](console-191.md)

Le due riletture della NOR al rientro da DIAG v2 contengono il DTB `5864b79f`. L’aggiornamento della p1 a `2dbe2c52` ha lasciato invariata la NOR. L’enumerazione dei PHY con prese vuote non dimostra il collegamento di un disco esterno.

## Perché mantenere 01B?

Su Linux 6.12.119 il DTS del 6282 eredita da `kirkwood-ts219.dtsi` i gruppi ausiliari SATA0 (MPP5, 21, 23) e SATA1 (MPP4, 20, 22). GE1 richiede MPP20–27 e 30–33. Con la configurazione originale il primo dispositivo che riserva i pin condivisi impedisce la seconda acquisizione.

| Profilo | Richiesta del nodo SATA | Conseguenza |
| --- | --- | --- |
| Controllo | Entrambi i gruppi generici | Conflitto indipendente dall'ordine |
| SATA-01 originale, 01A | Elimina `pinctrl-0` e `pinctrl-names` | Lascia al firmware la configurazione precedente |
| SATA-01B distribuita | Stato predefinito con soli MPP15 e MPP16 per attività | Lascia MPP20–23 a GE1 in entrambi gli ordini |

La [ricerca sulla scheda](https://github.com/LoreXaI/Revival-OS/blob/e6555469d83530988a0ab3be951aa6ee86852347/docs/evidence/v1.91-rc1/sata-mv/ts419-r5.md) ricostruisce il profilo 11 di U-Boot e la funzione 4 su 15 e 16 da immagini archiviate. Mancano lettura dei registri al passaggio di controllo e verifica elettrica. Conserviamo il multiplexing già distribuito. Sovrapporre 01A eliminerebbe anche la configurazione esplicita di attività e richiederebbe una NOR diversa. Il riconoscimento del controller non dimostra il cablaggio di presenza, attività o LED.

Il controllo preserva GE0, GE1, i due PHY, PCIe, le sei partizioni NOR in sola lettura e l'albero 6281. Le porte SATA hanno clock dedicati e condividono l'interrupt del blocco integrato. Il 7042 segue il percorso PCIe. CPU, memoria e completamenti restano risorse comuni. A prese vuote manca il carico per stimare la contesa su sei porte.

## Che cosa ha verificato il banco?

La ricevuta di avvio di [OPT-01](opt-01.md) vincola la radice `f831bdda`, il kernel e il DTB personalizzato `5864b79f`. Il nuovo inventario riguarda lo stesso avvio. Il primo invio SSH è terminato con codice 255 prima del campione. Il lettore passato su ingresso standard ha completato la raccolta. Nessuna riscrittura o riaccensione per SATA-01-R.

| Verifica | Risultato e limite |
| --- | --- |
| Controller nativo | Driver `sata_mv`, due `phy-mvebu-sata`, ata5 e ata6 senza collegamenti negoziati. Il registro disponibile non conserva il dettaglio del probe iniziale. |
| Interrupt | Il primo filtro ha omesso le due righe. Le [letture successive](evidence/sata-01-r/v1/ge1-before.json) mostrano IRQ 35 del 7042 a 89.970 e IRQ 36 del Kirkwood a zero. Sono contatori cumulativi. Senza link SATA esterno lo zero lascia aperta la verifica di un completamento. |
| PCIe | Root 6282 rev. 00, 7042 rev. 02, Gen1 ×1. Capacità payload 128 e 256 B, configurazione 128 B e MRRS 512 B su entrambi. |
| RAID e volume | Porte relative 1 e 2 del 7042, entrambi i membri sincronizzati, array pulito e inattivo, degrado, mismatch ed errori ext4 a zero. |
| Ethernet | Entrambe abilitate. GE1 senza portante al primo riscontro. Con il notebook collegato direttamente, GE0 e GE1 simultaneamente a **1 Gbit/s full duplex**. Sei frame ricevuti su GE1 senza errori, nessun indirizzo assegnato. Su questo avvio resta fuori prova il traffico IP bidirezionale di GE1. |
| Servizi e salute | Sul medesimo avvio protezione normale, due stati disco buoni, Samba S1, dashboard TLS, rTorrent e Media operativi. Cache di alimentazione con entrambi i dischi in rotazione. SMART attivo, passaggio al sonno e verifica visiva della dashboard non sono stati ripetuti in questo campione. |

## Che cosa accade se cambia la numerazione?

RootFS1 vincola la radice USB a un UUID univoco e controlla la parentela della partizione di stato. Il soccorso verifica anche GPT e rilettura. L'avvio del primario ricerca seriali univoci e partizioni 3, esclude USB e ricontrolla identità, ruoli, contatori e UUID. I volumi registrati usano PARTUUID, impronta seriale e UUID MD. La ricerca di nomi fissi nei percorsi di produzione esaminati ha trovato un riferimento a `sda` nel caso sintetico QEMU.

La dashboard distingue il percorso PCI 7042 da quello SoC. La porta relativa e il WWID univoco conservano l'associazione anche quando cambia `ataN`. Il replay verifica 18 permutazioni, cinque esclusioni, dieci casi di topologia e 54 controlli di identificazione. Restano due attenzioni per il collaudo esterno. Il primario può interrogare altri dischi con `smartctl -i` e il campionatore termico può passare al percorso compatibile. Il solo predicato locale del primario può accettare una p3 rotazionale già associata anche sul SoC. Questo caso sintetico non dimostra un'importazione.

### Che cosa resta di SATA-02?

Gli [strumenti del ramo dashboard](https://github.com/LoreXaI/Revival-OS/tree/8b29e065118d6c5cbf47646b90be5228896f5d58/tools/dashboard-191/sata02) coincidono con quelli della candidata. Due tentativi fisici si sono fermati per lo stato di alimentazione prima di qualsiasi impulso. Le prove sintetiche del riduttore e dei rifiuti non assegnano baie o spie verdi alle porte. Anche l'uscita rossa resta distinta. Il caso omonimo di risveglio in [P4](p4.md) riguarda il supervisore.

## Scheda per Lore {#scheda}

1. Preparare un disco dedicato senza dati o firme di array. Registrare a prese vuote l'identità di root USB, volumi, membri RAID, stato di protezione e rete. Usare l'inventario già disponibile.
2. A NAS spento collegare una sola presa. Dopo l'avvio correlare disco, controller e PHY in sysfs. Confrontare inventario e dashboard. Fermarsi in caso di identità ambigua, importazione, montaggio inatteso o variazione dei membri.
3. Controllare separatamente SMART, percorso termico e standby. Solo su destinazione sintetica accertata verificare trasferimento e impronta in rilettura. Evitare selezioni basate sulla sola lettera del disco.
4. Tornare a prese vuote a macchina spenta, riscontrare lo stato iniziale e ripetere sull'altra presa. Trattare hot-plug e indicatori come prove successive autonome quando siano garantiti smontaggio e rimozione sicuri.

## Come riprodurre i controlli?

Usare la [ricetta 11f8faf](https://github.com/LoreXaI/Revival-OS/tree/11f8fafa92813adcd843e825a467538242bcfadb/kernel/candidate-191) e rendere disponibili i commit del manifesto. Per il replay servono Git, Python 3, compilatore host, BusyBox, fakeroot, Jansson e libcrypto. Impostare `REVIVAL_IDENTIFY_INCLUDE` alla directory delle intestazioni Jansson. Per i DTS servono anche cpp e gli strumenti dtc.

```sh
python3 -B kernel/scripts/verify-patches.py --archive "$LINUX" --firstboot --sata-01b
python3 -B tools/consolidation-191/sata/replay.py | cmp - wiki/docs/testing/evidence/sata-01-r/v1/consumers.json
(cd wiki/docs/testing/evidence/sata-01-r/v1 && sha256sum -c SHA256SUMS.txt)
```

Le prove offline comprendono applicazione e inversione, confronto delle varianti e rifiuto delle alterazioni. La personalizzazione richiede il deposito privato. Riutilizzando zImage e moduli della 96, il confronto riproduce il DTB e la coppia NOR storica, con 169.804 byte di margine nel prefisso. Il ritorno USB firmato a `2e6dee83` mantiene questa NOR. Il ritorno storico da 96 a H3 richiede invece la corrispondente root P4. Nessuno dei due è stato eseguito per questa verifica.

[Confronto dei DTB](evidence/sata-01-r/v1/build.json) · [Consumatori e prove](evidence/sata-01-r/v1/consumers.json) · [Inventario fisico](evidence/sata-01-r/v1/nas.json) · [Doppia portante](evidence/sata-01-r/v1/ge1.json) · [Manifesto](evidence/sata-01-r/v1/manifest.json) · [Impronte](evidence/sata-01-r/v1/SHA256SUMS.txt)
