# OPT-01 · Quanto resta del vantaggio di U4 e U8 con CESA?

La prova confronta quattro preparatori nel medesimo processo. Il solo ingresso per il banco è tx.arm con controllo di identità e custodia esterna di B. Nessun caricamento in Samba. Nessun codice di trasporto o installazione in questo kit.

## Come verificare gli artefatti offline?

Occorrono il checkout ae3ce7f, la toolchain Bootlin ARM GCC 13.3, gli header del laboratorio S1 e il contenuto lib e usr/lib della p1 2e6dee83 estratto come in ../s1/reproduce.sh. CC, HEADERS, ROOT e QEMU sono percorsi assoluti. ROOT indica la radice delle librerie estratte. Usare un output nuovo e il checkout per esteso. Il compilatore e le librerie non devono dipendere da LD_PRELOAD o LD_LIBRARY_PATH.

~~~sh
sha256sum -c SHA256SUMS
python3 -B test_reduce.py
bash build.sh "$CHECKOUT" "$OUT"
(cd "$ROOT" && sha256sum -c "$OUT/deps.sha256")
sha256sum "$OUT/tx.arm"
"$QEMU" -cpu arm926 -L "$ROOT" "$OUT/tx.arm" ram > "$OUT/ram.log"
"$QEMU" -cpu arm926 -L "$ROOT" "$OUT/dry.arm" tx > "$OUT/dry.log"
python3 -B reduce.py --dry "$OUT/ram.log" "$OUT/dry.log"
~~~

Per il controllo negativo, in ambiente ARM926 senza Marvell, tx.arm in modalità tx si arresta alla prima risposta. Solo dry.arm contiene il selettore software di OFFLINE_CHECKS. È escluso dal banco. Il replay --dry verifica il formato e la completezza, senza classificare. I tempi e i contatori di memoria e CPU dell'host non hanno valore predittivo.

## Quale lavoro viene misurato?

- Il probe di preparazione riusa il buffer da 120 KiB. Prima dei tempi confronta tutti i byte dei 441 lotti per variante con una costruzione indipendente. Verifica anche riporti, sentinelle, allineamenti, code e registri salvati. L'oracolo separato non viene addebitato alle 16 dosi.
- La prova TX usa i sorgenti di produzione compilati separatamente con i soli simboli distinti e senza OFFLINE_CHECKS. I due socket AF_ALG specificano esclusivamente i driver Marvell. Per ogni risposta sono obbligatori 9 lotti CBC e 9 ECB, rispettivamente 65.680 e 65.632 byte finali, 6 operazioni di setup, 2 accept, 18 invii, 18 ricezioni, 4 chiusure, esito SEALED e gate PUBLISHED. Qualunque divergenza ferma la prova.
- Ogni finestra comprende 49 risposte sintetiche da 1 MiB, 80 byte di intestazioni per risposta e due copie del tag come nel bridge. Dati di prova pubblici come in tx49.c. Le risposte sono pronte e residenti prima del cronometro. Al termine di ciascuna dose Nettle ricalcola e confronta separatamente tutti i byte e i tag. Nessuna negoziazione, rete o richiesta al volume dati.
- ROW contiene ordine e posizione da zero, variante, preparazione dati, CPU di processo, durata monotona, tick occupati iniziali e finali, tempo di verifica, fault minori e cambi di contesto volontari e involontari. Tempi in ns. NS contiene i 49 intervalli monotoni di TX. DONE riporta dosi, RSS massimo, VmPeak in KiB e major fault complessivi. Un major fault nel tratto cronometrato determina veto.

## Come leggere un risultato?

Usare python3 -B reduce.py RAM_LOG TX_LOG sulle sole righe originali del processo, prive di cornice. Il risultato è subordinato alla verifica indipendente di B delle due ammissioni, identità, provider, IRQ e rientro. Il riduttore non costituisce un'autorizzazione. FREEZE.md conserva i criteri. I rapporti RAM/TX indicano una scala, non una scomposizione additiva. La differenza fra wall e CPU include anche attese estranee a CESA. Non si può inferire da questi dati la banda SMB a 8 MiB.

## Quale alternativa supera il confronto sul Feroceon?

**U8 accede al confronto SMB con CTR e REF.** A, B e C concordano sulla selezione. Tutte le dosi sono state acquisite su un solo avvio. Il processo usa il 2,10% e il 2,41% di CPU in meno per MiB rispetto a CTR, con durata inferiore dello 0,48% e del 2,20%. U4 ha un costo locale simile ma in queste finestre aumentano la CPU globale e le pause. Le due osservazioni non isolano la causa. Il limite NFS del server è 65.536 B, separato da quanto effettivamente richiesto dai client.

Dalla cartella eseguire `python3 -B replay.py` per ricostruire il rapporto da samples. SHA-256 atteso dell'output su Python 3.12 `9abf5696660e5a957a28105595a53105b37c9db9bee43af9860947f7d1653d4a`. Gli intervalli sono i dati del processo fra le righe di ammissione e rientro. Solo con il deposito privato di B, `python3 -B extract.py ARCHIVIO NUOVA_CARTELLA` verifica il manifesto e le sue undici impronte, controlla il contorno e ricrea samples. PINS e BUILD.sha256 sono gli inventari originali, comprensivi di file privati della build e del dry. SHA256SUMS copre l'estratto distribuibile. Le tre dipendenze devono corrispondere a deps.sha256. I major fault totali sono diagnostici e includono l'avvio. Ogni intervallo misurato impone zero major fault nel binario. Entrambi i totali sono zero sul ferro.

La verifica tramite due bind esatti, conteggi e incremento di 7.056 IRQ CESA sull'intero TX è concorde con 392 × 18 operazioni. Mancano timestamp hardware per associare gli eventi individualmente. Le 882 commutazioni volontarie per dose sono costanti. In assenza di attribuzione per richiesta il rumore di sistema può incidere sulle code. Il risparmio minimo di U8 supera di 0,10 punti la soglia del 2%. In caso di parità nel servizio prevale CTR.
