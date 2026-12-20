# B2 · Provider per una READ SMB da 8 MiB

**Conservare il software per il messaggio intero su r4 con C2+C0.** Una risposta singola con 8.388.608 B di file attraversa il selettore con 8.388.688 B. Tutti i 12 sorgenti generati escludono quella lunghezza prima del primo invio dei dati a CESA. L'immagine verificata non offre al worker un'operazione hardware CCM incrementale qualificata. Il costo CPU di tale operazione e il suo effetto sulle pause restano **non misurabili su questa build**. Il [piano P2](smb-8m-campaign.md) consente un confronto software separato, con massimo READ invariato a 8 MiB.

## Che cosa seleziona la r4

Base `9131d2989d3b01e17fb86486ccf0ddc3f273c942`. Il controllo rigenera le [12 combinazioni valide con SHA-256](../../../tools/smb-datapath/provider-8m/profiles.csv) del [generatore](../../../cesa/smb-ccm-transform-lab/prepare.py). La sola riga coincidente con il sorgente archiviato di GnuTLS 3.8.13 ha `--hardware-only --guard-contention --optimized-ccm`, SHA-256 `94c712926e56fb6327ff4b25bae0eeb37a94cd67f7b8b8bdf0fcb15f0282252c`. L'identità dei binari ARM e quella del sorgente sono controlli separati. La verifica non ricompila GnuTLS per provare l'identità binaria.

| Opzione del generatore | Effetto nel sorgente | r4 |
|---|---|---|
| `hardware-only` | Rimuove i percorsi artificiali fixture e guasto, conserva il fallback software | sì |
| `guard-contention` | Il tentativo di lock può delegare subito al software per contesa | sì |
| `optimized-ccm` | Cambia la preparazione del temporaneo TX e usa `memxor3` in TX | sì |
| `nettle-decrypt` | Richiede l'opzione precedente e cambia l'uso di `memxor3` in RX | no |

Il [controllo offline](../../../tools/smb-datapath/provider-8m/verify.py) ha verificato l'identità dell'enumerazione e di `ccm_lab_shape` sui dodici file e l'ordine del controllo TX, della chiamata a `seal` e del ritorno a GnuTLS. Il [test host](../../../tools/smb-datapath/provider-8m/shape.c) compila esclusivamente il predicato estratto, con una funzione locale per annotare l'evento. I [30 risultati](../../../tools/smb-datapath/provider-8m/shape.csv) distinguono modalità disattivata (0) e stato del selettore dopo disponibilità dei driver (3). Cinque altri controlli rifiutano puntatori assenti o lunghezze incompatibili di nonce, AAD e tag. Nessuna chiamata a un dispositivo. Il risultato positivo del predicato indica solo ammissibilità.

| Dati del READ singolo, B | Messaggio, B | Esito del predicato in modalità 3 |
|---:|---:|---|
| 122.880 | 122.960 | ammissibile |
| 130.991 | 131.071 | ammissibile |
| 130.992 | 131.072 | ammissibile al limite |
| 130.993 | 131.073 | `shape-fallback` |
| 131.072 | 131.152 | `shape-fallback` |
| 262.144 | 262.224 | `shape-fallback` |
| 1.048.576 | 1.048.656 | `shape-fallback` |
| 8.388.608 | 8.388.688 | `shape-fallback` |

La somma include 64 B di intestazione SMB2 e 16 B di corpo READ. Restano esterni il transform da 52 B e il framing di trasporto. Il nonce di 11 B, i 32 B associati e il tag da 16 B seguono l'ABI di Samba. Per composti, code e controlli serve la lunghezza effettiva di ogni messaggio.

* Senza `REVIVAL_CCM_LAB` il selettore resta disattivato. La GnuTLS privata importa `nettle_ccm_encrypt_message` e `nettle_ccm_decrypt_message`. Per AES-128-CCM l'uscita software TX percorre `_ccm_encrypt`.
* Con `REVIVAL_CCM_LAB=afalg`, fuori da FIPS, il profilo prova ad aprire i driver `mv-ecb-aes` e `mv-cbc-aes` alla configurazione della chiave. In assenza di un driver richiesto chiude i descrittori e disattiva il percorso. Una forma esclusa torna al software prima del lock. Per una forma ammessa restano possibili contesa o errore di trasporto. Il comportamento di recupero esistente non qualifica una ripresa dopo una trasformazione incrementale parziale.
* Per attribuire un successo TX nel profilo r4 serve `encrypt` con direzione, numero e lunghezze riconciliati. L'evento `shape-fallback` è comune a TX e RX. Una traccia assente o ambigua lascia ignoto l'esito osservato. Separare code e controlli dagli 8 MiB pieni anche se gli IRQ aumentano. Il [precedente a 120 e 128 KiB](smb-k5-cesa-provider.md) e i [costi storici](smb-k5-cesa-performance.md) si riferiscono a quelle geometrie.

La [diagnostica fisica P0](smb-server-data/k6-8m/p0-provider.json) conferma la previsione su questo banco. Nei tre GET con AF_ALG, ciascuno da 16 MiB verificati, si contano 137 successi CESA a 120 KiB inclusa la coda, 128 fallback a 128 KiB e due fallback su due READ pieni a 8 MiB. Le lunghezze dati non compaiono né fra i controlli server né fra i messaggi client della stessa sessione. Nella sessione a 8 MiB con AF_ALG i dieci eventi TX `encrypt` riguardano tutti messaggi di controllo.

## Limite dell'interfaccia disponibile

La nuova esecuzione del [controllo C2](tools/smb-datapath/provider/check-c2.sh) coincide con [l'esito archiviato](tools/smb-datapath/provider/c2.txt). Il kernel ha CESA come modulo e CCM, CTR, USER_API_AEAD e USER_API_SKCIPHER disattivati nella configurazione. La root LCD Lab aggiunge comunque `algif_skcipher.ko` esterno, dipendente da `af_alg.ko`. Mancano `algif_aead.ko` e `ccm.ko` nell'indice. CESA importa le registrazioni skcipher e ahash. Nessuna delle 12 configurazioni generate fornisce un provider CCM hardware con aggiornamenti per richiesta.

La soglia 131.072 B appartiene all'adattatore. I temporanei statici sono dimensionati per quel massimo. Le [lunghezze richieste](tools/smb-datapath/provider/README.md) per i due invii al limite arrivano a 131.136 e 131.088 B. Capacità del socket e frammentazione TDMA sono vincoli distinti. Aumentare il massimo non fornirebbe lo stato autenticato per richiesta. Non sono stati aggiunti un algoritmo, una sequenza di messaggi indipendenti, un recupero su dati parziali o una modifica al kernel. Le celle CESA incrementale e CESA incrementale con ottimizzazioni restano escluse, senza stime estrapolate da 120 KiB.

## Confronto software isolato

La [libreria TX ARM esistente](tools/smb-datapath/tx-buffers/README.md) importa le API Nettle `ccm_aes128` per chiave, nonce, aggiornamento, cifratura e digest. L'uso richiede gli ELF e l'ABI Samba 4.22.11 verificati. Il [filtro del listener](tools/smb-datapath/tx-buffers/tx.c) ammette nel cursore una READ riuscita, singola, con transform e tre vettori disgiunti, senza padding, oltre 131.072 B di messaggio e fino a 8 MiB di dati, con AES-128-CCM e fuori da FIPS. Si affida al chiamante Samba verificato per proprietà della risposta scrivibile e destinazione del tag. Le forme escluse seguono il percorso originale. A 120 KiB il cursore non interviene.

| `REVIVAL_SMB_TX` | Percorso per READ piena da 8 MiB con forma ammessa |
|---|---|
| `stock` | GnuTLS r4, raccolta e ridistribuzione dei vettori |
| `gather` | Replica diagnostica delle fasi GnuTLS, con lo stesso provider sottostante |
| `stream32`, `stream64`, `stream96`, `stream128` | Cursore software Nettle, rispettivamente 257, 129, 86 e 65 lotti logici |

Il lotto da 120 KiB è assente dal selettore del listener. Una prova diretta dell'API con quel lotto rimane distinta. Il [cursore](tools/smb-datapath/tx-buffers/stream.h) mantiene una sola operazione a lunghezza totale nota, un solo tag, contesto e blocco di appoggio locali cancellati al termine. In caso di errore durante il lavoro sul posto, l'intera risposta va scartata. La prova in memoria non certifica il comportamento del socket alla disconnessione. Il client può ricevere la risposta solo dopo completamento e accodamento.

Per isolare il confronto software usare la stessa libreria privata in entrambi i figli, `stock` e `stream32` nel confronto dedicato, con `REVIVAL_CCM_LAB` e `REVIVAL_CCM_TRACE` assenti. Verificare prima le rotte e i residui in una sessione diagnostica separata, poi omettere `REVIVAL_SMB_TX_LOG` e le sonde temporali. A 8 MiB la [prova ARM sintetica](tools/smb-datapath/tx-buffers/summary.csv) contabilizza 16.777.376 B di copie esplicite nella raccolta e ridistribuzione stock e zero in queste due fasi del cursore. Cambia anche il punto d'ingresso nell'API. Solo le [coppie in memoria](tools/smb-datapath/tx-pairs/README.md) mantengono gli stessi aggiornamenti Nettle. Il calo dei fault o della CPU sul sistema intero richiede misure proprie.

Per il ritorno chiudere il figlio privato e rimuovere soltanto ambiente e file temporanei del banco. Riavviare l'eventuale controllo privato con l'ambiente di riferimento, senza interposizione, verificando mapping, listener ordinario e servizi. Nessuna modifica persistente, alla firma, alla cifratura, a RX o al massimo READ.

## Riproduzione

Dalla radice del checkout, con Python 3, compilatore C host, Bash e binutils, usare il percorso assoluto dell'archivio C2 contenente `.config`, `zImage` e `notes` e una cartella di [replay ARM verificato](tools/smb-datapath/tx-buffers/README.md). Il secondo file sorgente è la copia generata archiviata per il confronto. Il controllo ha respinto sia gli input scambiati sia il file generato passato come originale.

```sh
set -eu
D=tools/smb-datapath/provider-8m
(cd "$D" && sha256sum -c SHA256SUMS)
export C2="$archive/images/c2-c0-base" REPLAY="$out/tx-replay"
python3 -B "$D/verify.py" "$gnutls_source/lib/nettle/cipher.c" "$archive_r4/cipher.c"
```

[Impronte del controllo e dei risultati](../../../tools/smb-datapath/provider-8m/SHA256SUMS) · [Procedura originale di build ARM](tools/smb-datapath/tx-buffers/build.sh). Nessuna nuova libreria da installare per questa verifica.
