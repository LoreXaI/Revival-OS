# XOR-DMA-01 · revisione offline per A e B

**Coppia per revisione statica. Installazione esclusa.** Il consumo CPU e la convenienza sul Kirkwood restano ignoti. Il percorso di produzione e la candidata sono invariati.

[Pagina di consultazione](../../wiki/docs/testing/xor-dma-01.md) · [Kernel e moduli](arm/README.md) · [Matrice per operazione](channel/README.md#matrice-per-operazione) · [Copie di memoria](channel/COPIES.md) · [QEMU](md/README.md)

## Qual è la prima differenza?

La configurazione storica LCD compila i moduli supplementari con richieste esplicite a Kbuild. Nel controllo OFF l'intera configurazione MD è risolta da Kconfig e la selezione delle capacità DMA cambia già nel codice incorporato. Anche Ethernet cambia fra REF e OFF. Solo OFF e ON condividono la stessa base C2. In questa coppia è sufficiente un simbolo per cambiare la ricerca ordinaria del canale. In ON l'inizializzazione acquisisce DMAengine e il selettore chiama la ricerca per tipo. Con OFF la ricerca ordinaria restituisce NULL. Una dipendenza compatibile preesistente può essere riutilizzata in entrambi i profili.

| Pacchetto di revisione | Immagini e moduli | Cosa permette di controllare |
|---|---|---|
| [REF](arm/reports/REF.json) | zImage 1.653.264 B, file moduli 3.185.225 B | Ricostruzione e limiti della ricetta LCD storica |
| [OFF](arm/reports/OFF.json) | uImage generica 1.665.084 B, file moduli 3.185.989 B | MD completo e C2 con ricerca ordinaria spenta |
| [ON](arm/reports/ON.json) | uImage generica 1.665.108 B, file moduli 3.191.903 B | MD completo e C2 con ricerca accesa, margine 169.900 B sui sette blocchi |

I tre profili hanno [ingressi e ricette comuni](arm/reports/inputs.json), [delta espliciti](arm/reports/compare.json) e rapporti separati. La sola opzione non trasforma una root r4 in una coppia compatibile. Le dipendenze di recovery, gli import e gli indici cambiano. La release non basta per selezionare l'albero corretto. La [prova del trasporto](arm/README.md#perché-il-trasporto-cesa-ha-richiesto-tre-prove) ricostruisce il modulo usato dal manifesto Samba. La presenza dei file non qualifica il servizio sul NAS.

## Cosa si può delegare?

Nella [fixture](channel/evidence/README.md) sono selezionabili copie richieste dai consumatori e XOR ordinario. La sindrome P+Q e alcune verifiche restano software. La [matrice](channel/README.md#matrice-per-operazione) separa l'operazione completa dai suoi sottopassi. La disponibilità del provider non modifica automaticamente le copie ordinarie di rete, Samba, page cache o storage. Per le 64 operazioni storiche HW1 è stato recuperato il riepilogo, senza i log primari necessari a misurare il costo per richiesta. Nessuna inferenza di risparmio CPU per RAID1.

## Continuità del percorso software

Il banco ARM926 ha avviato 12 casi per ciascun profilo. La replica di compilazione da checkout pulito a `1cc2d9d` ha riprodotto per ciascuna variante configurazione, header, zImage, Module.symvers, digest degli undici moduli e import. Il contenitore ext4 dei moduli ha identificativi e orari di creazione propri. Il confronto riguarda i file contenuti. La zImage del guest cresce da 3.853.800 a 3.853.848 B. Queste dimensioni non vanno applicate alla NOR del NAS.

Il [controllo del recupero](md/README.md#aggiornamento-e-ritorno-alla-root-precedente) usa la coppia storica r3 e r4. Il runner ordinario ha verificato installazione e ritorno con p2 e GPT intatte. La variante con SWUpdate ha richiesto la correzione della fixture di montaggio, senza alterare le root. Il profilo LCD resta escluso da questo controllo.

## Piano di verifica futura

1. **Preflight con B.** Richiedere un mandato fisico dedicato. Preparare separatamente OFF e ON con la medesima Ethernet, kernel, DTB individuale, RootFS1 operativa e root p1 ciascuna coerente con il suo profilo. Verificare hash, indici, moduli, provider Samba, immagini di rientro e mappa della macchina secondo [recupero](../../wiki/docs/flows/update-recovery.md). Escludere la RootFS1 minima. Una root USB alternativa non corregge un kernel NOR difettoso. Prima prova breve in RAM, senza dischi di produzione. In caso di problemi rientrare con l'intera coppia storica verificata e controllare volumi, filesystem e servizi.
2. **Diagnostica separata.** Su supporti di prova o banco RAM isolato per SIM-07, distinguere scelta, preparazione, invio, completamento e ripiego prima dell'invio. Registrare per canale dipendenze, byte, mapping, disponibilità e avanzamento. Verificare prima le copie evitabili, poi copie di pagina e XOR di stripe intera o parziale, infine il check. Controllare i digest, la salute MD e la ricostruzione. Fermare per stallo, mismatch o errore DMA. Non ripetere alla cieca una scrittura parziale.
3. **Confronto senza sonde.** Alternare OFF/ON e ON/OFF su identici byte completati, taglie, profondità, contenuto, stato iniziale e cadenza. Conservare separatamente controlli negativi RAID1, parità RAID5/6 su supporti dedicati e interferenza con servizi. Misurare CPU sistema e worker per GiB, tempo di completamento, IRQ, memoria, p95/p99 e pause a pari domanda. Separare le repliche indipendenti dai dati di sviluppo. Non attribuire una differenza al motore sulla sola base degli IRQ.
4. **Decisione.** Richiedere un beneficio ripetibile rispetto alla dispersione del controllo e nessuna regressione di correttezza, latenza o recupero. Riportare anche gli esiti negativi e i casi non comparabili. Il profilo fisico RAID1 non qualifica la parità. SIM-07 e la sperimentazione sul silicio rimangono futuri.

Alla chiusura del ramo il responsabile dell'integrazione porterà in Collaudi su main il confronto e i suoi limiti, mantenendo la distinzione tra evidenza di laboratorio e disponibilità nel firmware.

## Riprodurre gli allegati

Da questa directory in un checkout Git completo, con Python 3.11 o successivo e cartella temporanea nuova, si possono verificare gli estratti senza immagini Linux. Per le due build MkDocs indicare in `PYTHON` l'interprete con le dipendenze di `wiki/requirements.txt`.

```sh
out=$(mktemp -d)
python3 -B export_wiki.py "$out/allegati"
diff -r ../../wiki/docs/testing/evidence/xor-dma-01/v1 "$out/allegati"
bash wiki.sh "$out/siti"
```
