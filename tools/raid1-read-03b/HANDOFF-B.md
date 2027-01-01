# RAID1-READ-03B · Consegna del pacchetto sperimentale

Per A e B. Solo laboratorio offline. Nessuna firma, installazione, autorizzazione al banco o dipendenza dalle immagini Ethernet.

## Scopo e prerequisiti

Proporre un solo ingresso con **READ-03B-C**. Questo kernel diagnostico aggiunge COMPACT (8) ai confronti REF (0), GROW1024 (1), GROW512 (3), ADAPTIVE (4). Si avvia disarmato. Il kit più ampio READ-03B con i modi 5, 6, 7 rimane un controllo offline. Non usare il suo controllore per la C. La sola differenza prevista del firmware è la uImage. Il rientro usa la coppia H3 ordinaria di consolidamento 96, con la p1 SMART-FINAL-01 combined-8 mantenuta in entrambi i versi. Sono escluse le precedenti coppie TX-RA e unificata RX, con basi USB o moduli differenti.

Confermare sullo stato effettivo le impronte di seguito prima di scegliere la coppia. Una p1 successiva richiede la riconciliazione del manifesto e dei moduli. La revisione del solo numero di versione non distingue le immagini.

| Componente | SHA256 |
| --- | --- |
| READ-03B-C diag.json | `1f98ffba7957ca6a80ded6bd6f07b2c2e29c8a6051ca51e85318a0b8c96b3b04` |
| C forward | `bf9575a766b8952bab309eff54f61e4d7f6d00a82ca72fa2bd1ce554bada8477` |
| C note | `5a688da9f33e72f2db282f38a2706d0ab676f5f4e0accd421f93f23c0c03e1d4` |
| C micro/tests/qualify/hold | `4a2fbc3affd0ef99aa73228864cf836c1b1e83abffcb93edeeadc962259377c2` |
| p1 combined-8 | `464d73db847e8dc7cf052d7cfb195f2ac49827eff6c28b15b79bf20a881fdd4a` |
| Manifesto p1.json | `57705fb9cb666ac8685d0c02a26f2ca5d3d94c742a1c18d054b8edac48005414` |
| H3 ordinaria, SHA256SUMS di rientro | `ec53dde349cdddf75a1e0826d65916186d1b6cc6eeeba1ae9cee4a63dda08f87` |
| RootFS1 | `217a04359f43607524f885fec439ab102dbcc9854ce5780844b66fe95ff0a86b` |
| H3 ordinaria, /sys/kernel/notes | `ae6beb31593c8e28ee77e7e9f441b43fd9e8e940843311ce8b42c92577f722be` |

## Riproduzione

Usare un checkout dello sviluppo con i due script in tools/raid1-read-03b e gli archivi privati di laboratorio. R indica il checkout, L la radice privata out/lab-results, SIM il checkout di experimental/kirkwood-sim e OUT una nuova directory privata vuota. I due alberi compilati con build.sh devono conservare original.c, original.h e i due sorgenti risultanti in src. Non viene invocato alcun compilatore dal confezionamento.

```sh
set -eu
umask 077
T="$R/tools/raid1-read-03b"
C="$L/raid1-read-03/c-b/micro/kernel"
nice -n 19 python3 -B "$T/package.py" --compact "$R" "$L" "$C/target" "$C/replica" "$OUT/kit"
nice -n 19 python3 -B "$T/package.py" --compact "$R" "$L" "$C/replica" "$C/target" "$OUT/repeat"
nice -n 19 python3 -B "$T/verify_pack.py" --compact "$R" "$L" "$SIM" "$OUT/kit" "$OUT/repeat" > "$OUT/audit.json"
sha256sum "$OUT/kit/diag.json" "$OUT/audit.json"
```

La ricetta riusa kernel/hr-softirq-01/package.py e verifica gli strumenti originali per impronta. Controlla la configurazione, i simboli esportati, gli oggetti sensibili e tutti i 50 moduli H3. Verifica anche le dipendenze e il contenuto dei 49 moduli di p1, 48 comuni più algif_skcipher. Dei 25 moduli di soccorso i 12 anteriori al passaggio alla USB coincidono con H3. I tre scarti storici di MD, RAID1 e CESA sono confinati al soccorso. Con MODVERSIONS disattivato, A deve verificare anche la disposizione dei campi. Su ARM EABI a 32 bit il nuovo campo occupa i 4 byte liberi all’offset 20 di file_ra_state. prev_pos rimane a 24 e la dimensione totale a 32. Questa conclusione vale per le due configurazioni ARM verificate. Il pacchetto identifica le varianti con le note ELF, con la stringa U-Boot e con /proc/revival_ra.

La ricostruzione H3, la finestra di decompressione, i limiti NOR, le due CRC e la posizione esatta del DTB sono verificati prima dell'uso. Il secondo controllo confronta i sette file dei due kit, verifica separatamente l'intestazione, il corpo e il ritorno, rifiuta mutazioni e applica il simulatore diagv3/rebase in entrambe le direzioni. Il modello tratta p1 come impronta invariata, le regioni protette come sentinelle e il passaggio vendor come blocchi sintetici. Le interruzioni comprendono cancellazione, scrittura a metà e completamento dei singoli blocchi. Il risultato riguarda i file e la decisione di ammissione simulata. Non certifica la scrittura o il riavvio del dispositivo.

## Consegna ad A e B

1. A replica la coppia dai due alberi e riconcilia diag.json, p1, DTB, note kernel e note dei moduli MD. B dispone del rientro H3 indipendente e ne verifica la disponibilità prima di qualsiasi transizione.
2. Il percorso storico TFTP vendor sovrascrive anche RootFS1. Il suo contenuto identico a destinazione richiede comunque il ripristino dei 36 blocchi mtd2 oltre ai sette del prefisso mtd1. L'ultimo blocco mtd1 e le altre regioni restano protetti. Nessuna scrittura USB prevista. Non assumere l'esistenza di un writer mtd1 esclusivo. H3 ordinaria è priva di MTD e kexec.
3. B verifica con il proprio modello autorizzato la convenzione di riempimento del prefisso prima di confrontare le due riletture. I campi forward_prefix e return_prefix usano ff. Per il percorso QTS con riempimento 00 usare esclusivamente prefix_00.forward o prefix_00.return. Verificare anche la regione RootFS1 integrale e l'invarianza esterna all'intervento. Dopo interruzione, tornare al soccorso se non sono confermati l'intero stato previsto e il completamento.
4. Ad avvio diagnostico attestare le note, la p1 e il caricamento dei moduli previsti, poi REF e MD128. Il controllo è esclusivo e riservato. Usare un unico titolare dell'interfaccia, le fixture previste su ext4 md0 e il percorso di rilascio del controllore. In 5, 6, 7 e 8 il custode delimita ancora la prova a un inode ma il kernel lascia libere le descrizioni del lettore, ciascuna con il proprio credito. Tenere distinti il drenaggio degli invii del readahead e il completamento delle letture. Prima di confrontare varianti verificare le condizioni di cache e le aperture del file. Separare le misure sulle soglie di 16 e 117 MiB dalla conferma di crescita sull'intera dose.
5. Conclusi i test rientrare alla coppia H3 attestata. Verificare note ordinarie, assenza del controllo RA, p1 immutata, servizi, array, stato SMART e segnalazioni BBL con le verifiche di B. Nessun recupero di un vecchio stato del turno SMART.

## Attuazione

Usare un controllore esplicitamente compatibile con la variante B e attestare prima della dose l’assenza di altri titolari. Il dispositivo logico resta md0 in ext4. Il kit di controllo 05afbd41 usa 5 NATIVE512, 6 BOUNDED e 7 NEAR. Per riprodurlo usare c-b/extra/kernel e omettere --compact in tutti e tre i comandi. La build diagnostica conserva i confronti 0 REF, 1 GROW1024, 3 GROW512 e 4 ADAPTIVE. Al disarmo attendere l’uscita del titolare e confermare la rilettura a zero. Il drenaggio degli invii non svuota le cache. Per le comparative a freddo rinnovare le aperture del lettore e verificare anche la cache delle aperture NFSD. Una descrizione rimasta aperta può conservare il credito di sequenzialità. Se mantenerla aperta è lo scopo della prova, classificare il caso separatamente.

Il protocollo binario di /proc/revival_ra continua a usare 80 byte per una lettura completa. Verificare sempre le note del kernel e l’identità del controllore della variante B. Un controllo della sola lunghezza non distingue la 03. Usare REF all’ammissione e al rientro. In questa campagna il limite ordinario di md0 resta 128 KiB.

Confrontare le letture locali e di rete a pari domanda. Separare il costo della strumentazione, i risultati per singola apertura e quelli sul volume. Trattare i contatori di memoria come dati di contesto. La permanenza dell’anticipo dopo 117 MiB si valuta con bordi intermedi e posizione dell’ultima concessione. Un campione tardivo attesta soltanto i dati effettivamente osservabili.

## Preselezione per il Feroceon

1. Confermare coppia, controllo REF e due riferimenti locali MD128. Volumi integri, assenza di manutenzione e cache confrontabili. Dose lunga 264 MiB a 1 GiB, richieste 128 KiB. Stop a 16 MiB e a 16 MiB + 192 KiB per blocchi di 64 KiB. Controllare il residuo in settori rispetto alla dispersione A/A. Se l'anticipo aumenta già nella prova breve, fermare la variante e diagnosticare.
2. Su una sola immagine incrociare 0, 3, 8, 0 e 0, 8, 3, 0. Misurare il margine locale con un controllo MD512 separato e rientro MD128 verificato. Se il margine non supera la dispersione A/A non usare rapporti. Obiettivo di selezione almeno 75% del margine in entrambi gli ordini. A prestazioni equivalenti confrontare il costo della soluzione autonoma. Estendere a 544 MiB se non emerge la fase di ricambio. Modo 4 solo per risolvere una differenza di servizio o pressione rimasta aperta.
3. Per NFS registrare l’ultima concessione rispetto all’offset del file e i bordi attorno a 117 MiB. Una coda senza concessioni sfugge al massimo fra concessioni consecutive. Raccogliere p99, massimo, primo MiB, CPU, READ effettive, I/O per membro, IRQ SATA, softirq, TCP e delta VM disponibili ai bordi. Se il p99 peggiora in entrambi gli ordini oltre la dispersione dei REF che racchiudono la prova, sospendere la promozione generale. Confrontare allocstall, pgscan_direct e refault senza inferire causalità dai soli totali. Verificare anche la reattività di un secondo lettore.
4. Distinguere gli indicatori assenti e i bordi tardivi. Una variazione di contesto non invalida automaticamente i contatori integri. Per errori di contenuto, guasti, mancato disarmo o incoerenza della coppia interrompere. Conservare p1, stato SMART e rientro indipendente. Nessuna autorizzazione di scrittura discende da questa ricetta.
