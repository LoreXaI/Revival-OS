# rTorrent e risoluzione dei magnet

**Candidata 1.91 · RT-MAGNET-01.** Il client di P4 può restare su un nome provvisorio `.meta` anche con un peer connesso che offre i metadati. In QEMU ARM926 la correzione risolve il nome senza attendere un altro messaggio e conserva la pausa di [Download Station](../domains/applications.md). L’episodio osservato sul TS-419P+ resta da attribuire. La base P4 osservata con la dashboard 858ce2c include già questa correzione.

## Magnet fermo con rTorrent in esecuzione

**RT-MAGNET-02 · candidata 1.91, 4ea6c1b.** Due letture della coda sul TS-419P+ hanno mostrato un magnet in attesa con avvio richiesto, sessione chiusa e nessun peer. rTorrent rispondeva, con 181 nodi DHT. Il numero di nodi non dice se un peer possiede i metadati di quello specifico magnet. La causa della chiusura resta aperta.

Con rTorrent ARM e un peer locale, chiudere deliberatamente la sessione dei soli metadati riproduce lo stato osservato. Ripetere il solo avvio la lascia chiusa. **Riprova ricerca** riallinea lo stato con arresto e avvio della singola ricerca. La richiesta è esplicita e il gestore ricontrolla lo stato dei metadati. Restano esclusi i trasferimenti attivi, le verifiche e le sessioni protette. Quando i metadati arrivano, **Continua** mostra il piano dei dati. Vedi [procedura](../flows/torrent-update.md) e [prove della candidata](../domains/dashboard.md#dischi-e-volumi).

Il test ARM usa il gestore della candidata. La composizione offline per P4 riapplica la modifica al gestore con il controllo di ammissione di e4630be. Dopo l’[aggiornamento del TS-419P+](../domains/dashboard.md#verifica-sul-ts-419p) la coda conteneva ancora una ricerca chiusa in attesa dei metadati. Il codice servito via HTTPS include **Riprova ricerca**. Il comando non è stato inviato. La ripresa sul NAS e la causa della chiusura restano da verificare.

## Perché il file .torrent può funzionare

Il file contiene già il dizionario `info`. Nel caso magnet provato, rTorrent 0.9.8 deve ottenerlo dal peer tramite `ut_metadata`. Il peer invia insieme il bitfield e il messaggio che annuncia l’estensione. Nella lettura breve libtorrent 0.13.8 passa allo stato di scarto del bitfield ed esce dal ciclo con il messaggio successivo ancora nel buffer. Se il peer aspetta la richiesta, entrambe le parti rimangono in attesa.

La [patch della candidata](https://github.com/LoreXaI/Revival-OS/blob/9170e640eb2e3137ee2b610603de262355ed75fd/apps/rtorrent/cesa/magnet-buffered-bitfield.patch) consuma subito il corpo del bitfield quando è già completo. Per un corpo incompleto mantiene lo scarto progressivo. Restano invariati i controlli sulla lunghezza, la validazione dei metadati e la politica di avvio. Il keepalive è uno stimolo del test sulla versione precedente.

## Confronto funzionale

Un guest VersatilePB ARM926 con Linux 6.12.119, senza scheda di rete, esegue il client, un tracker e un peer sintetici su loopback. Il canale di controllo è SCGI locale. Il peer invia 56 byte in un’unica scrittura. Sulla P4 originale il socket resta aperto per almeno 3 s senza richiesta. Dopo un keepalive il client chiede il blocco zero. Con la libreria corretta lo chiede spontaneamente. In entrambi i casi il nome finale è `Case`, con `is_meta=0`, `active=0` e `metadata_only=1`.

La matrice in QEMU user usa lo stesso client ARM e lo stesso contenuto per i due ingressi. Il ritorno alla libreria P4 riproduce i sette esiti iniziali.

| Flusso | P4 originale | Correzione |
| --- | --- | --- |
| Bitfield seguito dall’annuncio, 56 o 63 B | Richiesta dopo keepalive | Richiesta spontanea |
| Lettura da 64 B, bitfield spezzato o ordine inverso | Nome risolto | Nome risolto |
| Peer che tace dopo la richiesta | In attesa | In attesa |
| File .torrent | 16.384 B verificati | 16.384 B verificati |

Sulla variante sono passati anche tre cicli di acquisizione e rimozione di metadati da 2.049 file e quattro casi di trasferimento, padding, ripresa e rifiuto di padding errato.

## Cosa misura la simulazione

Il modello del lettore enumera i tagli in uno, due o tre intervalli di consegna dei messaggi da 56, 63 e 64 byte. Su 5.512 disposizioni, 22 richiedono un evento ulteriore con il codice precedente e zero con la correzione. Sono casi sintetici del ciclo di lettura. Non indicano la probabilità del blocco su Internet, la latenza del NAS o la disponibilità dei metadati presso altri peer.

## Replica e rientro

La ricostruzione ARM con GCC 13.3, `-O2`, `_FORTIFY_SOURCE=1` e serie `hardware-direct` ha riprodotto byte per byte la libreria P4 prima del delta. È stato ricostruito il collegamento storico e rimosso RPATH prima dello strip. Il laboratorio ha ricompilato da sorgenti per l’assenza del precedente albero già compilato. La ricetta di rilascio conserva le verifiche di origine. SONAME, dipendenze dinamiche ed esportazioni coincidono.

Dalla radice del checkout usare il client ARM di P4, QEMU user, la root di riferimento e la directory con la nuova libreria e il suo collegamento `libtorrent.so.21`. Il test apre soltanto peer e tracker sintetici. Il replay del guest completo richiede anche il materiale privato indicato nel manifesto.

```sh
python3 -B apps/rtorrent/web/test-magnet-wire.py "$RTORRENT" "$QEMU" "$TARGET" --expect-stall
python3 -B apps/rtorrent/web/test-magnet-wire.py "$RTORRENT" "$QEMU" "$TARGET" --lib "$FIX"
python3 -B apps/rtorrent/web/test-magnet-memory.py "$RTORRENT" "$QEMU" "$TARGET" "$CC" --lib "$FIX"
python3 -B apps/rtorrent/cesa/test-padding-wire.py "$RTORRENT" "$QEMU" "$TARGET" --lib "$FIX" --optimized
python3 -B apps/rtorrent/web/simulate-magnet-reads.py
```

Per replicare il rientro ripetere la prima prova. Nel firmware conservare il pacchetto di ritorno della build verificata e il collegamento relativo alla libreria. La prova virtuale riguarda la sostituzione della libreria. Aggiornamento e rientro del sistema combinato spettano al turno coordinato con B. Alla promozione il responsabile della candidata riconcilia la guida applicazioni e i collaudi di main con il commit indicato nel manifesto.

[Esiti delle prove](evidence/rtorrent/magnet-v1/results.json) · [Manifesto e impronte delle fonti](evidence/rtorrent/magnet-v1/manifest.json) · [Verifica SHA-256](evidence/rtorrent/magnet-v1/SHA256SUMS.txt) · [Indice dei collaudi](index.md)
