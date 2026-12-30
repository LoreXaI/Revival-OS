# RR-LBA · Un errore di lettura ordinaria torna al selettore nativo?

**Il guest V3 completa due letture dopo errore e una transizione indipendente.** La prima prova combinata g2 resta esclusa. Le successive verifiche con due controller sono nel [dossier RCA](../rca/README.md). Manca una prova sul controller reale e manca la controprova simmetrica con entrambi i membri in lettura e scrittura. Nessuna autorizzazione a sostituire il modulo di un array attivo.

## Modulo Kirkwood

Con un albero target V3 attendibile già compilato, directory nuova, dalla cartella rr del kit, eseguire

```sh
python3 -B module.py "$TARGET" ../../raid1read/md/RR-LBA.patch "$OUT"
```

La ricetta riprende la riga Kbuild del modulo, verifica LDMIA-U, patch, configurazione, Module.symvers, dipendenze generate da modpost e identità dei due moduli dopo strip. Gli oggetti vengono generati fuori dall’albero originale. U ed294392 e RR 7f35b8d4 coincidono con la coppia storica di RAID1-READ-01 e con la compilazione V3 separata. Il parametro read_region_kb parte da zero. Una selezione diversa richiede sempre lettura di ritorno. Il guest usa RAID1 integrato, quindi non qualifica il caricamento Kirkwood.

## Tre avvii ARM926 con md0 sintetico

Linux 6.12.119 con RR integrato, immagine db3efcd9, RAID1 metadata 1.0, due membri rotazionali, nessuna scheda di rete. Il caso riprende il launcher e gli ingressi di [RAID1-READ-01](../../raid1read/README.md), con blkdebug su una sola lettura, timeout SCSI 2 s, zero retry SCSI e riscontro esplicito di read_region_kb 0 → 4096 → 0. Le letture da 4096 B usano O_DIRECT, controllo del contenuto e offset distinti. I settori sono da 512 B.

| Avvio | Prova | Riscontro |
|---|---|---|
| g8 fault0 | md0 in sola lettura, errore sdb al settore fisico 34816 | MD 32768 ripianificato su sdc3, due confronti integri, arresto md0 |
| g5 fault1 | md0 clean scrivibile, errore sdc al settore fisico 132864 | MD 130816 ripianificato su sdb3, due confronti integri, arresto md0 |
| g6 transition | Senza errore LSI, fail e rimozione sdb3, aggiunta sdd3 | Cinque confronti integri, inclusi degradato e recover osservato prima della lettura. Ripristino del selettore e dell’anticipo, check successivo, ext4, check e repair, riassemblaggio RO, hash e e2fsck -fn riusciti |

Entrambi i casi EIO mostrano bad DSA e ABORT del controller LSI emulato. La prova discrimina ritentativo e integrità del blocco. Non identifica ogni scelta del selettore, in particolare dopo md_set_readonly che imposta MD_RECOVERY_NEEDED. Nel guest manca il contatore strumentato delle decisioni. Il sorgente esclude esplicitamente le richieste ripetute con err_path o r1bio_existed. Il nome del messaggio del kernel non basta per provare il cambio di lato. Il riduttore verifica il nome effettivo del membro.

## Esclusioni

- g1, lettura bufferizzata, non attesta il retry. Le richieste REQ_RAHEAD e REQ_NOWAIT sono escluse da raid1_should_handle_error.
- g2, dopo redirect e lettura in recover, Oops in sym_prepare_nego nel guest. Acquisizione parziale interrotta da EDQUOT sul tmpfs del PC. Nessuna attribuzione causale a RR o alla quota. Nessuna equivalenza fra i tre avvii separati e questo percorso.
- g3, solo sdb supera il controllo in sola lettura. Su sdc manca EIO anche in g4 dopo la conferma della rotazione. g7, sdb in modalità scrivibile restituisce i dati corretti ma il messaggio di redirect nomina ancora sdb3. Per questo g8 usa sola lettura per imporre IO_BLOCKED. Le due prove ammesse hanno condizioni diverse.
- g5 e g6 hanno lo script ad2e04cc. La revisione 70005741 aggiunge la condizione di sola lettura esclusivamente per fault0.

## Replay

G indica tools/raid1-opt-02/guest al commit 11f62d77d875f4bd9d5f309120771cd2bef9480f con il relativo albero. Usare unicamente il guest sacrificabile isolato. Per la sola verifica delle ricevute originali usare la seconda riga con l’archivio privato originale in A.

```sh
python3 -B retry.py "$R/out" "$G" "$GRR/obj/arch/arm/boot" "$NEW" db3efcd93f32ef85451dc847063d382654fa87fb12d2613f7c8a4f1030b76ea5
python3 -B reduce_retry.py "$A/g8/fault0" "$A/g5/fault1" "$A/g6/transition" | diff -u "$E/retry.json" -
```

Le nuove esecuzioni hanno nuovi digest di console. Nessuna stima di tempo fisico dal guest.

Per il precedente nel check, usare `python3 -B previous.py "$RD"` con
RD radice privata di RAID1-READ-01/C. La coppia compat e confirm parte
dallo stesso manifesto 8978dea1. Il primo tentativo non arriva a FINISH,
il secondo termina anche dopo bad DSA e ABORT come ref e unwatched.
Conservare il timeout fra le esclusioni. La sua causa resta aperta.
