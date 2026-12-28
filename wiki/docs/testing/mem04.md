# MEM-04 · Quando conviene spendere RAM per liberare il core?

**28 dicembre 2026 · Ricerca offline · TS-419P+, ARM926.** Il risultato più promettente per il servizio è la lettura anticipata selettiva nelle scansioni integrali. Il risultato più preciso per TCP è la [mappa di ammissione](mem04-tcp.md). Aumentare il budget può eliminare tutti gli invii parziali misurati di Samba senza un guadagno affidabile di CPU globale o banda. Conservare la gestione Linux ordinaria, senza riserva fissa o modifiche ai client.

[MEM-04B](mem04b.md) verifica quanto lavoro resta agli altri servizi e quando gli ACK cambiano la geometria durante la chiamata.

Il [Metodo 1.1 di main](https://github.com/LoreXaI/Revival-OS/blob/6e617046795c67d2855106d51abc57a8c45a60d4/wiki/docs/testing/metodo-laboratorio.md) guida il confronto sul ramo experimental/kirkwood-sim. Il [dossier delle fonti](mem04-fonti.md) distingue precedenti, alternative native e requisiti effettivi. H3/P4 è la fonte delle misure storiche. La composizione 96 (a10ad8e) e la revisione c2d0cab sono riferimenti di configurazione separati. Le prove ARM926 usano Linux 6.12.119 in guest. Tempi di QEMU, cache virtuali e prezzi del simulatore non stimano le prestazioni sul Kirkwood. Candidata e stabile invariate.

## Quali costi si eliminano?

| Intervento sul NAS | Costo, memoria e beneficio | Decisione e limite |
| --- | --- | --- |
| SEQUENTIAL su descrittore privato | Più lettura anticipata, 1.024–1.026 → 512–517 operazioni per 128 MiB sul disco virtuale. Meno CPU di processo in 8/8 confronti | Prima verifica da proporre per copia o backup sequenziale. Rientrare con NORMAL o chiusura se cambiano accessi o pressione |
| Riuso di quattro oggetti da 64 KiB | 256 KiB privati, 64 → 4 pread, 3,75 MiB di copie evitati, CPU processo −49,20%, banda +0,72% | Risultato sintetico. Un quinto oggetto lascia 28 letture per collisioni. Controllo CPU globale fallito. Preferire sendfile ove ammesso |
| SO_SNDBUF effettivo 2 MiB | Circa +1,5 MB di massimo campionato per socket sintetico. Su Samba cifrato 38 → 24 chiamate per 24 READ, 14 → 0 parziali | Banda +1,063% e CPU guest −0,713% nella replica senza sonda. Sotto il criterio del 5%. Tenere l'espansione automatica |
| LOWAT 64 KiB | Con lettore pronto, picco addebitato 620.792 → 322.620 B, CPU produttore +11,71% | Utile come limite di memoria da studiare sotto pressione. Il costo cresce e manca una firma di segmentazione univoca |
| Un messaggio in più pronto | Circa 1 MiB per flusso SMB simulato. Possibile sovrapposizione di CPU, CESA e rete a profondità maggiore di uno | Nessun lavoro eliminato dal solo anticipo. Veto se ritarda un altro servizio. Liberare lo slot al termine senza rimpiazzarlo |
| Più descrittori e riciclo | Raddoppiare entrambi i ring costa circa 391 KiB logici aggiuntivi per porta. Può coprire un blocco breve | Conservare i ring correnti. Una coda crescente a regime richiede più servizio. Manca una distribuzione fisica dei tempi di restituzione |

Il [confronto TCP](mem04-tcp.md) separa l'uscita dal produttore, il drenaggio e l'ultimo byte utile. La geometria 5 + 5 + 22 è confermata nel kernel del guest. Con la stessa quantità di dati si osserva anche una prima emissione in cinque gruppi da due. La previsione dipende dai gruppi e dagli ACK arrivati prima della decisione. Nessuna soglia universale da installare.

## Quanta memoria si può impegnare?

Nella [fotografia H3](evidence/mem04/v1/memory.json), in KiB, MemTotal 514.616, MemFree 5.852, MemAvailable 476.752, Cached 300.124, Shmem 2.812, Dirty e Writeback zero. Disponibilità stimata, cache, slab e pagine condivise si sovrappongono. In una finestra BUS-01 il recupero diretto scandisce 1.106 pagine mentre MemAvailable cresce di 316 KiB. I bordi della finestra non bastano per ammettere una riserva.

Nel GET Direct120 di 49 MiB a profondità uno, con limite READ 8/1/1/8 MiB, l'incremento di VmHWM è 8.384/1.152/1.088/8.384 KiB. Il caso B2 e un trasferimento senza eventi condividono 1.088 KiB. Il costo del socket può coesistere con quello del messaggio ancora privato. Moltiplicare per connessioni attive e aggiungere i costi per porta una sola volta. Le pagine mappate DMA possono essere le stesse già addebitate ai buffer. Separare le sonde, la cache utile espulsa e la memoria rimasta dopo l'ultimo ACK e il completamento dei riferimenti.

I 512 MiB nominali non definiscono una quota spendibile. Mancano minimi simultanei sotto pressione sulla 96, costo dei ricaricamenti e misura continua del ritorno a riposo. Evitare osservatori periodici che tengano svegli core e volumi.

## Quale accesso allo storage beneficia della cache?

[Quattro avvii ARM926](evidence/mem04/v1/storage.json), ext4 su SCSI virtuale, 96 o 192 MiB nominali, dose di 208 MiB per finestra e contenuto integralmente confrontato. A freddo il primo file richiede 24 MiB al dispositivo, a caldo zero. Si varia l'ordine del secondo accesso rispetto a una scansione da 128 MiB. Si rilegge anche la coda da 8 MiB della scansione.

- A 96 MiB dopo un solo accesso precedente, DONTNEED ogni MiB della scansione salva 24 MiB ma sacrifica gli 8 MiB finali. Le letture complessive passano da 176 a 160 MiB. Con due accessi precedenti o a 192 MiB Linux protegge già il primo file e il totale peggiora da 152 a 160. NOREUSE non cambia i settori.
- SEQUENTIAL dimezza circa le operazioni a parità di settori. CPU di processo −2,67…−7,28%, tick occupati del guest −2,37…−6,29%, durata netta −2,82…−7,23%. Il p95 degli intervalli per MiB con osservatori peggiora in quattro confronti su otto. Le repliche sullo stesso avvio e la concorrenza sull'host limitano i tempi. Nessuna variante supera insieme i criteri su letture, CPU e durata.
- Le scritture da 8 MiB includono fdatasync finale, drenaggio e rilettura a freddo. Spostare una sincronizzazione modifica la garanzia intermedia. Mantenere i contratti di scrittura, COMMIT, journal, arresto e standby. Nessuna prova di tenuta alla perdita di alimentazione.

## Che cosa cambia dal riciclo storico?

[MEM-01 al commit 29214f1](https://github.com/LoreXaI/Revival-OS/tree/29214f170259a58575da8ffac3a038b355db3cd1/tools/kirkwood-sim/mem01) è stato riesaminato su 141 file versionati e 64 reperti privati. Il [riscontro](evidence/mem04/v1/legacy.json) separa le 10.440 celle M1 dai 10.950 confronti HYBRID, con 9.564 scelte distinte e 17 controlli di equivalenza separati. In M1 a prezzo centrale R1 copre le 345 sequenze ammesse di R0. Con 64 posti R2 ne copre 32, R2T 34 e R3 93. La copia selettiva può abbreviare il possesso, a costo di lavoro sul core. Un mapping persistente continua a richiedere le sincronizzazioni di coerenza.

Con due gruppi di 64 restituzioni e 79 posti si possono osservare 49 rifiuti oppure zero scambiando due durate. Rimangono 64 riusi nei due casi. Un rifiuto del riciclo libera la pagina e non implica perdita della trama. Un lotto di approvvigionamento più piccolo in un altro contrasto risparmia 48 pagine lasciando 14 rifiuti. Servono istanti e concentrazione dei ritorni oltre alla vita media. PAGE_POOL manca nei profili H3 e 96 esaminati. Il driver non integra BQL. Le alternative richiederebbero una qualifica dedicata.

In [ETH-06](eth06-f6.md) R1 riduce il tempo del processo RX, con segno variabile sul totale. Sul TX GE0 entrano 837 depositi su 5.352 chiamate, 4.515 esclusioni fclone. Rispettare proprietà e cloni fino all'ultimo rilascio, fermare il dispositivo prima di ritirare i descrittori, completare i riferimenti e verificare la restituzione su chiusura, errore e cancellazione. Mai condividere dati o stato crittografico tra utenti. Scartare il contesto dopo errore e conservare il percorso ordinario prima dell'invio.

## Come confrontare i servizi?

Nel [bilancio per protocollo](https://github.com/LoreXaI/Revival-OS/blob/0367b66c56f9554580c3dca9c0961e1456688aaa/tools/kirkwood-sim/mem04/PROTOCOLS.md) il denominatore è il MiB utile completato o l'operazione interattiva. Misurare il core occupato una volta. IRQ, softirq, processi e lavoro del kernel descrivono quote del totale. Riportare separatamente motori autonomi, sincronizzazioni, attese e sovrapposizione. La differenza fra due servizi non isola il cifrario. Non si dispone di una scomposizione completa per tutti i percorsi.

- Storico sul NAS, HTTPS mTLS da AES a ChaCha20 passa da 6,35 a 14,67 MiB/s. AICH e MD4 in RAM da 26,44 a 41,49 MiB/s. Il download aMule predefinito è 2.048 KiB/s, da verificare nella configurazione salvata. Il recheck rTorrent con Samba concorrente passa da 23,13 a 27,22 MiB/s con AF_ALG diretto. Questi risultati riguardano operazioni distinte.
- [MEM-03](mem03-close.md) misura 50.521.072 B di copie evitate per GET con S1 direct. Su H3 il worker scende del 6,83% e il globale sale dello 0,88%. Il riuso AF_ALG sull'host porta accept4 da 846 a 14 lasciando 846 invii e ricezioni. QD2, callback XOR e risvegli MD restano distinti dal vantaggio al servizio. Nessuna nuova politica di raggruppamento dei completamenti.
- Samba cifrato è provato direttamente nel guest. Per NFS, HTTP statico, DLNA, Esplora file, servizi interni, copie locali e manutenzione le nuove prove riguardano componenti o modelli. Verificare splice o sendfile effettivo, trasformazioni, richieste Range e seek, integrità e riservatezza, tempo del primo elenco, scadenze concorrenti e avanzamento RAID. Il percorso cifrato Samba esclude il semplice sendfile. Nessuna estensione automatica da una scansione sequenziale.
- [SIM-07](sim07.md) separa tmpfs ed ext4. L'errore medio di 1,56 punti sul costo RAID vale per B05. I 448 confronti storici di offerta ridotta non migliorano la banda aggregata. In [SIM-07C](sim07c.md) scendere da 247 a 61 repliche costa 7,969 → 7,699 MiB/s. Due distribuzioni di perdita riproducono B2. L'origine fisica resta aperta. READ 1 MiB migliora prima consegna e pausa massima in 16 confronti con controlli condivisi, finisce più tardi in 13. Resta finalista da confrontare a pari byte, credito e profondità con 8 MiB.

## Dove si propaga il ritmo del client?

I [modelli riproducibili](evidence/mem04/v1/report.json) comprendono 160 contrasti F6 e 42 G13. Separano serializzazione sulla linea, DMA, ring, rilascio software, ACK e nuovo credito. I circa 192 µs del Ryzen sono osservati prima di GRO. Il collegamento diretto dell'i3 basta per osservare la famiglia da 376 B. I profili di servizio variano profondità, intermittenza e fase, separando la capacità del percorso dalle richieste del lettore. Sono classi comportamentali ipotetiche, senza identificazione del driver o simulazione radio.

- In RX con 4 ms di blocco del core il modello perde 56 frame a 128 posti e nessuno a 256. Picco 184 e p95 4,362 ms a 256. Con 46 arrivi e 40 rilasci per periodo anche 512 posti si saturano. In TX con ring invariato e gruppi TSO da 8 a 32, IRQ 56 → 32, p95 684 → 697 µs. Non attribuire a una maggiore capacità il vantaggio dei lotti.
- Per workstation e backup sulla stessa porta, due slot anziché uno danno 24,96 → 40,22 MiB/s aggregati. Il backup termina a 771 ms anziché 561. Il desktop con una sola operazione non guadagna. Per la workstation isolata la CPU resta 44,174 ms/MiB. Il beneficio dipende dalla sovrapposizione disponibile e dal prezzo del motore. Nella prima versione del modello NFS attendeva erroneamente CESA occupata da SMB. Dopo la correzione, sul controllo a due porte il primo dato NFS arriva a 1,156 ms anche durante CESA. I casi misti sono riesami di sviluppo.

## Che cosa lasciare a SCHED-01 e a B?

Usare eventi già necessari al servizio. Contare byte completati, parziali, ritorni per scrivibilità, tempo al primo byte, età della richiesta più vecchia, ritardo del concorrente e lavoro manutentivo completato. Ai confini del carico controllare recupero diretto, pagine sporche, memoria trattenuta e tempo di svuotamento. Una perturbazione finita rientra quando il servizio supera gli arrivi e le code tornano al riferimento. Se crescono fra finestre successive, ritirare l'anticipo. Non prolungare il possesso per riempire un lotto. Ammissibile al più una prova di anticipo limitato con domanda già presente e senza violazioni di scadenza. Nessun regolatore installato.

**Minima verifica futura di B**, solo con mandato separato. Prima A/A sullo stesso lettore sequenziale, poi ABBA Linux ordinario contro SEQUENTIAL sul suo descrittore indipendente, dati identici, cache iniziale documentata e validazione del contenuto. Aggiungere il secondo lettore, un servizio periodico e manutenzione già autorizzata. Confrontare CPU complessiva per MiB, operazioni e settori, banda a dose completa, p95 e massimo, attese del concorrente, progresso e rientro. Fermarsi a deriva dei controlli, errore, arretramento del servizio o pressione persistente. Chiudere il descrittore e verificare il riferimento. Riaprire il budget SMB solo se il costo di ripresa domina in modo ripetibile. La discriminazione fisica di SIM-07C resta separata.

## Come ripetere i controlli?

[Laboratorio, piani e acquisizioni](https://github.com/LoreXaI/Revival-OS/tree/0367b66c56f9554580c3dca9c0961e1456688aaa/tools/kirkwood-sim/mem04), codice 0367b66, piano iniziale 6bd68ed, base 8dccbd9. Da tools/kirkwood-sim con Python 3.11 o successivo e oggetto Git 29214f1 disponibile, senza connessioni o nuovi avvii

```sh
python3 -B -m mem04 --verify
python3 -B -m unittest discover -s mem04 -t .
python3 -B -m unittest mem04.kernel_test mem04.smb_tests
```

[Manifesto](evidence/mem04/v1/manifest.json) e [impronte](evidence/mem04/v1/SHA256SUMS.txt) collegano le trasformazioni agli estratti. Il replay pubblico rigenera le riduzioni e i modelli. Per risalire ai grezzi, inclusi i 64 originali MEM-01, usare il controllo separato con archivio privato descritto nel manifesto. Le acquisizioni di rete conservano gli eventi disponibili al ponte, senza PCAP integrale. I tempi di una nuova esecuzione possono differire.

- 600 trasferimenti TCP ARM926 ordinari fra [trasporto](evidence/mem04/v1/transport.json), [LOWAT e riuso](evidence/mem04/v1/extra.json), [budget](evidence/mem04/v1/budget.json), [mappa](evidence/mem04/v1/admission.json) e [controprova ACK](evidence/mem04/v1/flight.json).
- [Layout ARM](evidence/mem04/v1/layout.json) e [29 trasferimenti diagnostici](evidence/mem04/v1/kernel.json) con contabilità interna.
- [Samba con sonda](evidence/mem04/v1/smb.json) e [replica senza sonda](evidence/mem04/v1/plain.json), 21 esposizioni valide incluso il pilota. Una prova iniziale esclusa. Le quattro prove storage, gli archivi e i modelli sono distinti dai trasferimenti di rete.
