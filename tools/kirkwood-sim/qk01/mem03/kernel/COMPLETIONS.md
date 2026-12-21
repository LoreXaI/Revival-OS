# MEM-03 · che cosa aggrega già Linux?

**TS-419P+, X1D in RAM, Linux 6.12.119.** Il driver può raccogliere più descrittori per passaggio. MD può trattare più stripe senza riaddormentarsi. Nel check P misurato, però, il chiamante attende la singola XOR prima di proseguire e la callback di MD avviene dopo il controllo degli zeri. Per ricavare il margine di una verifica differita bisogna misurare separatamente il polling evitato e i nuovi costi di notifica, coda e scansione. Questa analisi del codice lascia aperto il guadagno sul silicio.

## Quali sorgenti sono stati confrontati?

Base del [disegno MEM-03](../DESIGN.md) `5080b9590319f558428997870a2006a5eb4aa51c`. Riferimento ufficiale disponibile offline `origin/main` a `6fdc09c06b732a261fc7050324d702f64ff1c979`. Il [registro storico](https://github.com/LoreXaI/Revival-OS/blob/6fdc09c06b732a261fc7050324d702f64ff1c979/wiki/docs/testing/laboratorio.md) distingue X0/X1. I profili fisici successivi **X0D e X1D** includono il supporto loop e la diagnostica. Differiscono fra loro per la sola riga `CONFIG_ASYNC_TX_DMA`, abilitata in X1D. H3 r5 è un altro profilo.

Confronto diretto fra il [tar di Linux 6.12.119](https://cdn.kernel.org/pub/linux/kernel/v6.x/linux-6.12.119.tar.xz) con [digest del progetto](https://github.com/LoreXaI/Revival-OS/blob/69f765eca8aa67ee07dc12d0590006484b780ba4/buildroot/patches/linux/linux.hash) e l'albero preparato comune X0D/X1D. Dei 19 file esaminati, 16 sono identici byte per byte.

| File modificato | SHA-256 upstream | SHA-256 preparato |
|---|---|---|
| `drivers/md/md.c` | `5d456b1dc4827b7e106693be60c23b96daeb771f6d548ca46cd6fa0f35a45044` | `a35c725362a78ab10d8df88ec8b8823107c49895931f9a8905f97bde1112ced1` |
| `drivers/md/md.h` | `a71944b9f079e72db40f1f2df63eae6b409e6945588ec9d8de17e5d9c8f7c196` | `565409d156dd35bc098cc9090e8728c0e56633c9507b5e5f20d2c059a75c4dab` |
| `drivers/dma/mv_xor.c` | `ced6d16959fdd754b79178fabddd397390c501355b580f58ee7b0ec3b7869920` | `7acb199a9048a323d2a034f4e3dd2a0932989ea93df5d360a8613c7154b6f6e5` |

Le impronte delle nove [patch di base](https://github.com/LoreXaI/Revival-OS/tree/8749da7f210011050a734c7de2965ce50638701d/buildroot/board/ts419/patches/linux) e delle [C1/C2 Ethernet](https://github.com/LoreXaI/Revival-OS/tree/69f765eca8aa67ee07dc12d0590006484b780ba4/tools/ethernet-consolidation/patches) coincidono con gli ingressi della coppia fisica. Rimossi in memoria i cambi 0009 e 0008, i due file MD coincidono con upstream. La 0008 traccia anche I/O con inizio a tick zero. La 0009 regola il campionamento descritto sotto. Il solo delta del driver è la diagnostica del banco, SHA-256 `472beddcf2464e5b420f5378106f7106648af46832bd36c8933c867779edb143`, verificata contro il diff a tre righe di contesto. Aggiunge 40 righe. Le citazioni seguenti indicano le righe **preparate**, salvo dove compare U per upstream.

Per ripetere, dalla radice del checkout indicare in `ARCHIVE` il tar, in `SRC` le sorgenti del banco, in `OBJ` l'albero di oggetti X1D. I file preparati completi richiedono l'archivio privato. Il comando legge il tar una sola volta.

```sh
python3 -B - "$ARCHIVE" "$SRC" "$OBJ" <<'PY'
from pathlib import Path
import hashlib, sys, tarfile
tar, src, obj = map(Path, sys.argv[1:])
def digest(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()
assert digest(tar) == '143b287965acb9e270095b95894e59e2eba306d7e1f6b260d4ba74fca70c0333'
assert digest(obj / '.config') == 'a0eea3eba1e8fc8a100f5d58d6b2e75480073ef33ab836b603e298cfe9707977'
files = set("""
drivers/md/md.c drivers/md/md.h drivers/md/raid5.c drivers/md/raid5.h
drivers/dma/mv_xor.c drivers/dma/mv_xor.h drivers/dma/dmaengine.c drivers/dma/dmaengine.h
crypto/async_tx/async_xor.c crypto/async_tx/async_tx.c include/linux/async_tx.h
include/linux/dmaengine.h include/linux/interrupt.h include/linux/llist.h
include/linux/cpumask.h arch/arm/boot/dts/marvell/kirkwood.dtsi
drivers/irqchip/irq-orion.c kernel/irq/chip.c kernel/softirq.c
""".split())
changed = set()
with tarfile.open(tar, 'r|xz') as archive:
    for m in archive:
        path = m.name.partition('/')[2]
        if path not in files:
            continue
        files.remove(path)
        a = hashlib.sha256(archive.extractfile(m).read()).hexdigest()
        b = digest(src / path)
        if a != b:
            changed.add(path)
            print(path, a, b)
        if not files:
            break
assert not files and changed == {'drivers/md/md.c', 'drivers/md/md.h', 'drivers/dma/mv_xor.c'}
PY
```

## Come arriva e termina una stripe?

1. **Offerta MD.** `drivers/md/md.c` 9318, 9379–9465 accumula i settori richiesti da `sync_request` esclusi i salti. A pagina 4 KiB la finestra è 256 settori, equivalenti a 32 passi ordinari da 8 settori. Ai punti di regolazione e sopra `speed_min`, un eccesso su `speed_max` provoca una pausa di 500 ms e un riesame. Altrimenti, per check esplicito su MD nativo ARM, `md_sync_may_continue` (8751–8820) lascia proseguire sotto 4 × 8 settori attivi su RAID5. Da 32 settori campiona l'I/O ordinario e l'attività esterna alle partizioni. Se trova interferenza, aspetta che `recovery_active` scenda a zero. Anche la fine del check richiede lo svuotamento. **Quattro è una soglia di campionamento**, indipendente dal numero di DMA accettati.
2. **Preparazione.** [raid5.c](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/raid5.c#L2211-L2250) 6623–6651, 4972–4987, 5170–5183 e 4308–4316 accoda la richiesta di sync, attende i dati e invalida la copia in cache di P per il confronto. In `raid_run_ops` sotto `local_lock` (2275–2344) la chiamata `ops_run_check_p` prepara offsets e pagine per CPU, P come destinazione e prima sorgente, senza dipendenza o callback DMA. Per tre membri è una sola XOR di 4096 B con tre ingressi. I buffer temporanei del chiamante non sopravvivono come proprietà di un lavoro differito.
3. **Selezione.** [async_xor.c](https://github.com/gregkh/linux/blob/v6.12.119/crypto/async_tx/async_xor.c#L281-L390) 281–390 prova XOR_VAL. Il Marvell registrato offre MEMCPY, XOR e INTERRUPT (X1D 1138–1146, 1441–1444, U 1098–1106 e 1401–1404). Il ripiego imposta DROP_DST, toglie ACK ed esegue `async_xor_offs`. Se mancano canale, spazio di conversione o allineamento utile, esegue la versione CPU (100–138, 181–249), con P sorgente implicita. [0011](../check-cpu/README.md) forza solo questo controllo CPU in condizioni ristrette. Anche qui segue la scansione degli zeri.
4. **Attesa attuale.** Con DMA, `async_tx_quiesce` (crypto/async_tx/async_tx.c 263–276) usa `dma_wait_for_async_tx` e `dma_sync_wait` (drivers/dma/dmaengine.c 1568–1585 e 526–544). Attesa attiva, `cpu_relax` e interrogazione di stato, con limiti distinti da 5 s per attesa dell'invio e della conclusione. Errore finale fatale nel chiamante. Il ciclo di ripetizione di `device_prep_dma_xor` in async_xor.c 69–79 precede questi controlli e non ha un analogo limite locale. Conservare il [caso di rifiuto persistente](https://github.com/LoreXaI/Revival-OS/blob/8749da7f210011050a734c7de2965ce50638701d/tools/rc-int-01/xor/README.md).
5. **Esito.** Quiesce conferma il descrittore e azzera il puntatore. `memchr_inv` cerca il primo byte non nullo nella pagina di P. Quindi `async_trigger_callback` senza predecessore invoca in linea `ops_complete_check` (async_tx.c 221–256, raid5.c 2199–2209 e 2245–2249). Qui si registra la disponibilità del risultato. Nel successivo trattamento, raid5.c 4341–4378 riesamina i guasti, conteggia il mismatch in settori e con CHECK esclude la riparazione. Solo soddisfatte le condizioni di 5200–5207 `md_done_sync` sottrae i settori e chiama `wake_up` su `recovery_wait` (md.c 8822–8833). È una coda distinta da quella del thread raid5d.

## Chi avvia il canale e chi raccoglie i risultati?

* **Capacità.** `kirkwood.dtsi` 274–312 descrive due unità con due figli ciascuna. In [mv_xor.c](https://github.com/gregkh/linux/blob/v6.12.119/drivers/dma/mv_xor.c) 1410–1464 (U 1370–1424) su un core il limite è un figlio per dispositivo. `mv_xor_engine_count` è statico, dichiarato e confrontato (1346, 1426), mai incrementato in questa versione. Ciò è coerente con i due canali osservati. `DMA_XOR` senza predecessore usa la tabella per CPU e tipo, a distribuzione stabile fra ribilanciamenti (async_tx.c 42–53, include/linux/dmaengine.h 1374–1394, dmaengine.c 321–390 e 551–554). Modellare un canale condivisibile per questa sequenza. Non alternare dma0/dma1 a ogni stripe.
* **Risorse.** [mv_xor.h](https://github.com/gregkh/linux/blob/v6.12.119/drivers/dma/mv_xor.h) 14–20, mv_xor.c 474–515 e 1144 distinguono 3072 slot nominali da 64 B per canale, disponibilità reale anche inferiore e massimo 8 sorgenti per XOR. Lo slot software passa tra liste libere, allocate, in catena e completate. Senza ACK resta in `completed_slots` finché un passaggio successivo lo trova confermato (245–290, 385–415, 616–635). La fine del lavoro hardware non implica il riuso dello slot, della pagina o del credito MD.
* **Avvio.** `mv_xor_tx_submit` 419–471 (U 382–431) collega il nuovo descrittore alla coda. A catena vuota, o a canale inattivo con corrente sulla vecchia coda, avvia subito. `mv_chan_start_new_chain` 209–220 imposta NEXT, incrementa `pending` e chiama `mv_xor_issue_pending` 787–795. Con `MV_XOR_THRESHOLD=1` azzera il conteggio e attiva. Le append ordinarie non incrementano `pending`. Alzare la soglia rischia di trattenere la prima richiesta. Né `issue_pending` finale della sonda né `async_tx_issue_pending_all` in raid5.c 6811 e 6904 garantiscono la partenza in blocco.
* **Cause e riarmo.** EOD per descrittore viene richiesto con `DMA_PREP_INTERRUPT` (mv_xor.c 79–92, U 48–61). Async XOR lo imposta se esiste la callback (async_xor.c 40–57). Il check corrente non la fornisce a questo stadio. La variante differita con callback per stripe cambia questa condizione. EOC di catena e STOP sono cause distinte abilitate insieme a EOD ed errori (mv_xor.h 51–67, mv_xor.c 140–168 e 1150–1165). Il gestore 770–785 legge la metà del registro del canale, esamina gli errori, pianifica il tasklet e cancella EOD/EOC/STOP con una sola scrittura. Il driver non disarma la maschera XOR a ogni passaggio. Sul livello Orion il gestore generico maschera e riabilita condizionatamente la linea attorno al gestore IRQ (irq-orion.c 33–47, 68–94 e kernel/irq/chip.c 409–418, 605–652). Il tasklet pendente può assorbire altre pianificazioni. Il bit viene liberato prima della sua esecuzione (include/linux/interrupt.h 718–722 e kernel/softirq.c 774–810).
* **Raccolta.** Tasklet e polling di un cookie non ancora completo chiamano lo stesso `mv_chan_slot_cleanup` sotto lock (294–383, 714–730). Campionano BUSY e CURR, riciclano gli ACK precedenti, poi percorrono la catena dal più vecchio fino al descrittore corrente campionato incluso, oppure alla fine della lista. Trattano individualmente gli elementi con SUCCESS. Nessun budget fisso da 2, 4 o 8. Se il canale era inattivo e resta lavoro, il codice può ripartire dalla testa o dal successivo, oppure ripianificare il tasklet. Aggiorna `completed_cookie` dopo le azioni. Un passaggio può trovare zero risultati, anche dopo un IRQ, se li ha già raccolti il polling.
* **Visibilità.** Per stripe valida si mappano tre ingressi TO_DEVICE e P anche BIDIRECTIONAL (async_xor.c 205–222). `dma_set_unmap` aggiunge un riferimento. Il descrittore lo rilascia prima della callback e delle dipendenze sotto lock (mv_xor.c 222–243). Il chiamante rilascia il proprio al rientro di `do_async_xor`. Solo l'ultimo rilascio effettua gli unmap (include/linux/dmaengine.h 631–640 e 656–663, dmaengine.c 1389–1418 e 1462–1477). In una variante asincrona attendere anche il ritorno del mittente e la visibilità CPU prima di leggere P. Nessuna scansione, attesa o nuova submit allo stesso canale nella callback. Conservare la [verifica di durata delle risorse](../lifetime.py).

## Quanto lavoro è realmente condivisibile?

Il rilascio sotto raid5d può seguire due sequenze. Se l'operazione termina in linea, il riferimento aggiunto dalla chiamata si esaurisce mentre il chiamante possiede ancora lo stripe. `raid5_release_stripe` può allora limitarsi a decrementare il contatore. Il rilascio finale avviene nel lotto attivo. Se l'ultimo riferimento arriva più tardi, il percorso usuale lo mette su `released_stripes` e richiede un risveglio solo alla transizione da lista vuota (raid5.c 397–425 e include/linux/llist.h 239–249). `release_stripe_list` preleva tutta la lista, inverte l'ordine e rilascia ogni ingresso. Il reinserimento in `handle_list` può a sua volta richiedere un risveglio (raid5.c 254–276, 311–316 e 368–395).

Con zero worker aggiuntivi, impostazione iniziale a 7584–7586, raid5d tratta fino a `MAX_STRIPE_BATCH=8` stripe anche di natura diversa per passaggio, con `cond_resched` e nuove iterazioni finché c'è attività (raid5.h 493, raid5.c 6732–6770 e 6837–6886). Le configurazioni con worker hanno un altro percorso (202–216, 6773–6815). `__md_wakeup_thread` imposta THREAD_WAKEUP e notifica la coda solo se vi sono dormienti (md.c 8149–8159 e 8176–8187). Contare separatamente richieste, risvegli effettivi, ingressi nel worker e turni di scansione. Un worker già attivo può drenare più gruppi senza cambio di contesto.

| Variabile | Regola per il confronto |
|---|---|
| Q | Misurare i lavori accettati ma senza callback, distinguere coda, servizio e risultato pronto. In stock il singolo chiamante check P non prosegue oltre la sua XOR finché non termina. |
| B | Massimo di risultati **già pronti** trattati nel turno ipotizzato. Registrare numerosità e risvegli reali. Con Q=2 e due crediti trattenuti fino al worker, B=4/8 richiede scarico parziale o scadenza. Anche con crediti restituiti serve un produttore che possa inviare altro lavoro. |
| IRQ | A parità di callback, contare EOD richiesti, fini catena, ingressi IRQ, passaggi del tasklet e polling distinti. Una politica solo EOC resta ipotetica con Async XOR e callback. Una catena aperta da altri utenti può differire la notifica oltre il limite. Nessuna riduzione della maschera condivisa. |
| Costo | Conservare per stripe preparazione, mapping, completamento individuale, rilascio, test dello zero ed esito. Variare solo la quota comune provata per ingresso IRQ o turno effettivo. Aggiungere gestione della coda e scadenza. Non sommare tempi sovrapposti di attesa e lavoro IRQ. |

L'[estratto fisico xor-v1](../../../../../wiki/docs/testing/evidence/qk01/xor-v1/physical.json) separa 1024 completamenti nella fase check dai 2097 totali. La diagnostica conta invii e SUCCESS di XOR multisorgente del driver intero (mv_xor.c 26–55, 317–322, 433–435), senza identità MD, istanti o numero di IRQ per stripe. La [sonda v3](../probe/xor_lab_v3.c) 301–356 e 439–505 usa canale esclusivo, destinazione separata, IRQ richiesto, ACK anticipato e riuso solo a fine ondata. Il valore `peak_pending_at_return` osserva callback mancanti al ritorno di submit. Due pendenti possono anche dipendere da un tasklet in ritardo. Nessuna misura diretta di servizio simultaneo, attesa MD o vantaggio su dischi.

Per discriminare le strategie servono sullo stesso clock il tempo in quiesce al netto delle sovrapposizioni, il numero di successi per passaggio distinto per origine, le transizioni di coda vuota e i risvegli reali di raid5d. Tenere separata la sonda dal confronto pulito, mantenendo integrità, lavoro MD, sentinella e limiti del [piano](../probe/README.md). Nessun fit o cambio di configurazione da questa analisi.
