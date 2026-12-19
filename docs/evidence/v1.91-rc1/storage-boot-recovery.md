# Ripristino dello storage all’avvio

La candidata 1.91 basata sulla r4 recupera un volume registrato e completo dopo un’interruzione durante le scritture. Linux MD decide il lavoro di risincronizzazione. Il filesystem rimane smontato fino al termine. La dashboard resta disponibile e mostra l’avanzamento o la causa del blocco. Le prove qui descritte usano immagini usa e getta su ARM926 emulato. La prova non include un’installazione sulla macchina fisica.

## Percorso di avvio

1. [S37](../../../buildroot/full-system/revival-raid-startup) riconosce i seriali registrati, la partizione 3 e l’UUID del primario. [S38](../../../buildroot/full-system/storage-layout/storage-volumes) risolve il registro dei volumi aggiuntivi tramite PARTUUID e impronta del seriale. Il percorso a freddo usa i dispositivi espliciti e `mdadm --assemble --readonly`. L’anteprima manuale del primario mantiene il requisito di membri puliti.
2. Il [controllo comune](../../../buildroot/full-system/storage-layout/storage-raid-boot) verifica il registro, le identità MD, la validità dei checksum, lo stesso contatore eventi, la mappa completa dei ruoli, gli UUID distinti, la geometria e gli offset. Confronta gli slot e i dispositivi osservati con sysfs. Un array completo e pulito con filesystem pronto segue il normale percorso di mount.
3. Per il recupero del primario occorrono le identità corrispondenti in `raid-startup` e `raid-write`, l’ordine dei ruoli previsto dalla policy di scrittura e `raid-write-autostart` impostato a `enable`. Il registro degli altri volumi deve richiedere `mounted`. Le modalità offline e una formattazione pendente restano escluse. Una policy di sola lettura permette l’anteprima ordinaria `ro,noload` sul primario con MD pulito. Un primario con MD sporco resta in sola lettura e smontato se la scrittura non è autorizzata.
4. La [supervisione S58](../../../buildroot/full-system/revival-supervise) avanza il lavoro separatamente per volume. Prima di abilitare la scrittura rivalida UUID, generazioni, membri, registro, filesystem e protezioni. Durante il resync controlla le generazioni, gli slot e gli stati in sysfs, le autorizzazioni e le protezioni, senza riesaminare i superblocchi ad ogni ciclo. I contatori MD possono cambiare mentre Linux aggiorna i membri. L’esame completo si ripete alla fine. Un cambio di policy, un blocco di manutenzione o un arresto impediscono nuove transizioni. Lo stop di un array attribuibile al recupero usa il record volatile anche in presenza di un blocco amministrativo.
5. Il [valutatore di protezione](../../../buildroot/full-system/storage-protection/storage-protection.c) pubblica in RAM le generazioni dei dischi osservati senza allarme SMART critico e il blocco termico. Questo controllo richiede dati recenti e `revival-thermal ready`. Il blocco della manutenzione preventiva per filesystem smontato continua a proteggere scheduler e servizi. Nel banco del primario il valutatore ha tenuto sospesa la manutenzione e ha ammesso al recupero entrambi i dischi.
6. Con array completo e inattivo, ext4 identificato, stato `clean`, journal interno e nessun errore registrato, `needs_recovery` consente esclusivamente `e2fsck -p -E journal_only`. Il recupero richiede un esito 0 o 1 e un nuovo controllo del superblocco. L’opt-in di avvio in scrittura autorizza questa operazione a freddo. La [promozione manuale](../../../buildroot/full-system/revival-raid-read-write) conserva la policy separata `raid-journal-replay`.
7. Il gestore ferma l’array di cui ha verificato la proprietà e riutilizza le procedure ordinarie di montaggio e registrazione. Gli script di init rivalutano i servizi configurati. Un errore di lancio usa il [budget di riprova esistente](../../../buildroot/full-system/service-recovery.sh). La sospensione P2P attende lo sblocco senza consumare quel budget. Per Revival Media conta il volume effettivamente configurato.

## Decisioni e intervento

| Condizione | Comportamento |
| --- | --- |
| Membro assente o non identificato | Attesa di una variazione delle partizioni fisiche o delle rispettive generazioni. Un cambio consente un nuovo tentativo con verifica delle identità. Il polling del pannello non avvia sonde SMART. |
| RAID0 incompleto | Servono tutti i dischi originali. Verificare collegamenti e disponibilità del backup. |
| RAID ridondante incompleto | Nessun avvio automatico degradato. Verificare nel pannello le azioni confermate di [assemblaggio, reintegro e sostituzione](../storage-native/raid-recovery.md). Anche il percorso degradato richiede metadati idonei. RAID5 e RAID6 sporchi e degradati restano esclusi. |
| Eventi, ruoli, checksum, identità o geometria discordanti | Blocco. Verificare i membri e la cronologia degli interventi prima di riprovare. |
| Generazione diversa, reshape o altra operazione MD | Blocco della transizione. Verificare stato e proprietà dell’array. |
| Protezioni temporaneamente indisponibili | Attesa con volume smontato. Verificare termica, ventola e SMART. |
| Nuova interruzione durante il resync | Al boot si rivalutano i membri e il checkpoint del kernel. Nessun avanzamento precedente viene usato come prova di completamento. |
| Replay interrotto | Il marcatore persistente `boot-v1` identifica boot, registro e membri. Nello stesso boot serve un journal già pulito. Al boot successivo una prova coincidente consente di riprendere la verifica. Per il primario è accettato anche il record storico esatto di un altro boot con entrambi gli UUID corretti. Un errore di replay accertato o un record estraneo richiede una verifica offline. |
| Servizio ancora fermo | Verificare stato del servizio, autorizzazioni e disponibilità della rete. I tentativi automatici dopo errori sono limitati. |

La risposta di [storage-layout](../../../buildroot/full-system/storage-layout/storage-layout.c) include `boot_recovery` quando esiste uno stato specifico. Il [pannello](../../../ui/phase4/settings.js) mostra il messaggio del backend e l’eventuale percentuale da `sync_completed`. La prova Firefox ha mostrato il primario al 37%, un RAID6 con membro assente e il successivo aggiornamento automatico a volume rimontato, senza richieste di modifica.

## Matrice ARM926

| Registro | Livello e membri | Metadati | Lavoro previsto dopo il taglio |
| --- | --- | --- | --- |
| Primario | RAID1 × 2 | 1.0 | Resync nativo e journal ext4 |
| Aggiuntivo | RAID0 × 2, 3, 4 | 1.2, layout original | Solo journal ext4 |
| Aggiuntivo | RAID1 × 2, 3, 4 | 1.2 | Resync nativo e journal ext4 |
| Aggiuntivo | RAID5 × 3, 4 | 1.2, left-symmetric | Resync nativo e journal ext4 |
| Aggiuntivo | RAID6 × 4 | 1.2, left-symmetric | Resync nativo e journal ext4 |
| Aggiuntivo | RAID10 × 4 | 1.2, near=2 | Resync nativo e journal ext4 |

Tutte e 13 le prove integrate sono riuscite, una per ciascuna delle 11 configurazioni e due verifiche supplementari del primario con e senza bitmap interna. La [tabella delle singole prove](storage-boot-recovery.tsv) indica lo stato MD iniziale, i tagli di alimentazione emulati, il numero di osservazioni di `resync=PENDING`, i campioni percentuali disponibili, l’esito API e la rilettura dopo un successivo smontaggio e rimontaggio pulito. Un trattino indica che il supervisore non ha campionato una percentuale intermedia. Le immagini sono piccole e la risincronizzazione può concludersi fra due osservazioni. I digest delle console identificano le sessioni private del banco. I nuovi avvii generano altri UUID e tempi.

Un primo banco indipendente ha verificato il percorso Linux nativo con 11 digest SHA-256 corretti su 11 dopo interruzione della VM, assemblaggio in sola lettura, attivazione MD, attesa dove applicabile, replay e rilettura in sola lettura.

La [prova integrata](../../../buildroot/full-system/storage-layout/test-raid-boot-qemu.py) crea il registro e i dati in una VM Versatile PB, verifica il journal pendente, interrompe il processo QEMU e riavvia le stesse immagini. Usa S37, S38, il valutatore con ingresso SMART sintetico e il comando `check` di S58. Verifica la restituzione del contenuto, la rimozione dell’intento di replay e il risultato tramite l’API locale. I servizi e la disponibilità termica usano controfigure. La prova del primario estesa ha inoltre verificato quanto segue.

- Una generazione alterata blocca la transizione. Un blocco di layout permette ancora lo stop del recupero.
- Senza autorizzazione all’avvio in scrittura, i digest SHA-256 grezzi dei due membri rimangono invariati.
- La rimozione e riscoperta del membro originale provoca una nuova ammissione. Il cambio di generazione richiede l’aggiornamento della protezione.
- Un secondo taglio con resync al 3,1% lascia al boot successivo entrambi i membri `active`. La verifica del marcatore storico, il replay e il mount riescono. Un primo avvio SMB fallito viene riprovato una volta.

Il primario è stato inoltre provato con e senza bitmap interna. Il writer accetta la coppia `Feature Map 0x1` e `consistency_policy=bitmap` oppure `0x0` e `resync`. Le altre funzionalità dei superblocchi richiedono una verifica dedicata.

Le [fixture host](../../../buildroot/full-system/storage-layout/test-raid-boot.py) coprono anche contatori adiacenti a 64 bit, ruoli e UUID duplicati, parità degradata, checksum e offset errati, errori ext4, marcatori estranei, revoca dei permessi e sospensione P2P. Le regressioni ARM926 dedicate hanno verificato l’avvio ordinario, la promozione manuale, un replay fallito e il relativo blocco di riprova, l’assemblaggio degradato confermato e lo stop con confronto dei digest.

## Attesa della protezione termica

Se la piattaforma richiede il consenso termico prima di rilevare i membri, S37 e S38 segnalano l’attesa. L’API restituisce `protections`. Al rientro di `revival-thermal ready`, S58 richiama il percorso ordinario di identificazione, anche se i dischi erano già presenti. Un membro ancora assente attiva la normale attesa di un cambio di topologia.

Due prove ARM926 supplementari hanno simulato il vincolo termico prima di S37 e S38. Nelle copie degli script della VM si usano un identificativo di piattaforma di prova e un esito positivo per il caricamento dei due moduli Kirkwood, assenti su Versatile PB. La prova verifica che, tra S36 e il primo controllo del supervisore ancora in attesa, nessun array sia attivo e i contatori di richieste e settori letti o scritti dei membri restino invariati. Dopo il consenso, l’UUID dell’array in sola lettura coincide con il registro. La scrittura attende ancora la verifica della salute dei dischi. I digest delle policy restano identici fino al ripristino completo. Il contenuto sopravvive anche al successivo rimontaggio pulito.

| Profilo | Esito | SHA-256 della console |
| --- | --- | --- |
| `primary` | Completato | `fb2d565a7ca76077ec592ce38af71f5c203df47357c022ae2d3ccb9e09ee03b3` |
| `raid1-2` | Completato | `a55ca8f82b4d607130a6335f75c09d981378f14b309fa1aa3bfa0cea9b96b936` |

## Riproduzione

Usare la fixture ARM926 di [test-raid-startup-qemu.py](../../../buildroot/full-system/test-raid-startup-qemu.py), i moduli dello stesso kernel e gli eseguibili ARM ricostruiti con gli installatori di layout e protezione. Le variabili indicano gli input locali del banco. Le immagini scrivibili vengono create in una directory temporanea.

```sh
tests=buildroot/full-system/storage-layout
python3 "$tests/test-raid-boot.py"
for profile in primary raid0-2 raid0-3 raid0-4 raid1-2 raid1-3 raid1-4 raid5-3 raid5-4 raid6-4 raid10-4
do
    set --
    if [ "$profile" = primary ]; then set -- --interrupt; fi
    python3 "$tests/test-raid-boot-qemu.py" "$images" --qemu "$qemu" \
        --module-tree "$modules" --layout-helper "$layout" --protection-helper "$protection" \
        --busybox "$busybox" --libcrypto "$libcrypto" --profile "$profile" \
        --console "$profile.log" "$@" || exit 1
done
for mode in bitmap no-bitmap
do
    set --
    if [ "$mode" = bitmap ]; then set -- --bitmap; fi
    python3 "$tests/test-raid-boot-qemu.py" "$images" --qemu "$qemu" \
        --module-tree "$modules" --layout-helper "$layout" --protection-helper "$protection" \
        --busybox "$busybox" --libcrypto "$libcrypto" --profile primary \
        --console "$mode.log" "$@" || exit 1
done
for profile in primary raid1-2
do
    python3 "$tests/test-raid-boot-qemu.py" "$images" --qemu "$qemu" \
        --module-tree "$modules" --layout-helper "$layout" --protection-helper "$protection" \
        --busybox "$busybox" --libcrypto "$libcrypto" --profile "$profile" \
        --console "thermal-$profile.log" --thermal-delay || exit 1
done
```

| Input | SHA-256 |
| --- | --- |
| Linux 6.12.119 zImage Versatile PB | `08d1eae07f3530dc5c324fec5a5eee0248640bae8d44f408c3306ad684dceca9` |
| DTB della fixture | `c206bc0262f5573d19b640473b989c6b72a35b3171c70ff33add562e951cd216` |
| rootfs.ext4 di partenza | `53d0f3c3965a621775a082bafcff5872c04f40272eb51cee35f3010e702d2f66` |
| BusyBox ARM | `2140553f24b1b34d1e29cba688e003dab85dca619bee1d67102a1e748979a897` |

La matrice copre i layout prodotti di default nel banco. Non certifica ogni bitmap, formato esterno, errore fisico o combinazione di guasti. Una risincronizzazione ristabilisce la coerenza richiesta dal livello MD. L’identità del contenuto storico di blocchi già divergenti richiede verifiche dei dati e backup.

Riferimenti tecnici utilizzati dal progetto per il comportamento di [Linux MD](https://docs.kernel.org/6.12/admin-guide/md.html), [mdadm](https://man7.org/linux/man-pages/man8/mdadm.8.html), [ext4](https://docs.kernel.org/6.12/admin-guide/ext4.html#mount-options) ed [e2fsck](https://man7.org/linux/man-pages/man8/e2fsck.8.html).
