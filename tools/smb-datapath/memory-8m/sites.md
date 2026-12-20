# Osservatore dei buffer TX r4

Questo modulo diagnostico è riservato al listener Samba temporaneo isolato e alla sua GnuTLS privata. L'ELF originale e i dati dell'allocatore restano invariati sul filesystem. Il launcher applica la risoluzione dei simboli ELF soltanto al figlio tramite LD_PRELOAD. Il controllo OFF omette interamente la DSO.

## Siti inclusi

[verify-sites.sh](verify-sites.sh) controlla gli SHA-256 di GnuTLS, libc e libreria Samba ARM e prova il percorso con il replay genuino di Samba. Il test esclude l'osservatore precedente che ridefiniva memcpy e modificava il puntatore in memoria. L'analisi di readelf e objdump sul binario r4 ha individuato i siti seguenti. La DSO confronta gli offset di ritorno nel testo di GnuTLS rispetto alla base ELF. Le righe di output non contengono indirizzi di ritorno o puntatori.

| Sito del binario r4 | Osservazione |
|---|---|
| append_from_iov | Puntatore gnutls_realloc invocato via BLX, ritorno 0x75f74. Primo oggetto 32 B, secondo M B. Copie di 32 B, 64 B, 16 B e D B via memcpy@plt, ritorno 0x75fc4 |
| iov_store_grow | Stesso puntatore per crescere da M a M + 16 B, ritorno 0x75e38. Si confrontano i valori numerici degli indirizzi prima e dopo, senza dereferenziare il vecchio puntatore |
| encryptv2, chiamata contigua | gnutls_aead_cipher_encrypt via PLT, ritorno 0x78834. Il buffer deve corrispondere al temporaneo dopo la crescita e l'operazione deve essere in place |
| copy_to_iov | Tre copie con ritorno 0x760f8. Tag separato da 16 B con ritorno 0x78890 |
| encryptv2, uscita | Rilascio incorporato nella funzione esterna, due chiamate via puntatore gnutls_free, ritorni 0x788ac e 0x788b8. Nessuna lettura della memoria dopo il rilascio |

Gli oggetti gnutls_realloc e gnutls_free sono riferiti con R_ARM_GLOB_DAT. Il primo punta in origine a un adattatore locale che impone la lunghezza minima 1 e trasferisce il controllo a realloc. Il secondo punta a free di libc. [sites.c](sites.c) esporta due oggetti con gli stessi tipi che delegano alle funzioni di origine. Non interviene sui puntatori a processo avviato. L'ingresso memcpy della DSO inoltra all'entrata verificata __memcpy_chk di libc r4 con il limite di size_t. Questa verifica la lunghezza e passa direttamente alla vera implementazione memcpy dello stesso ELF. La risoluzione avviene anche per altre copie del listener. Solo le copie del thread nel contesto vettoriale e nei siti esatti generano misure. Questo costo dell'interposizione va incluso nel confronto ON/OFF.

## Limiti

Per ogni READ singolo la risposta deve avere tre iovec di 64, 16 e D byte, con D di 122.880 o 65.536 B e M uguale a D + 80. Per il braccio con GET da 16 MiB sono richieste 136 risposte piene e un residuo, per il GET da 120 KiB una sola risposta piena. Ogni riga valida richiede 14 eventi nell'ordine fissato dalla tabella. Un codice non riuscito, una copertura incompleta, un cambio di sequenza, o un conteggio non conciliabile invalidano il confronto.

Le misure sono sincrone su un solo thread. Si conservano in TLS soltanto l'ultimo confronto di basi per il thread del worker, il contatore e il riferimento alla chiamata attiva durante la sua durata. Il cambio di processo azzera lo storico al primo ingresso. Non esiste un registro crescente di puntatori. Il file regolare controllato rimane privato e limitato a 128 KiB sul listener isolato. Si accettano al massimo 256 risposte dati in una serie del worker. Il logger emette solo dati numerici una volta ritornata la chiamata. Sono esclusi dati dei buffer, chiavi, contenuti di sessione e identificativi dei processi.

Le istantanee mincore interrogano fino a 32 pagine da 4 KiB, includendo eventuali pagine di bordo parziali. Il primo campione segue la richiesta di M byte e precede la prima copia visibile. I successivi seguono intestazione, corpo, dati e crescita. Un campione a parte precede la lettura del vettore sorgente. Viene esposto il numero di pagine residenti oppure un valore assente con motivo. Non si può distinguere la residenza della porzione considerata da quella del resto di una pagina condivisa con metadati o altre allocazioni. L'operazione non certifica scrivibilità, stabilità del mapping o copy-on-write. La ricorrenza della base indica la stessa posizione virtuale e non dimostra l'identità delle pagine fisiche.

[sites.py](sites.py) separa il totale delle richieste di memoria dal picco logico M + 48 B. Un riallocatore che sposta l'oggetto può usare altra memoria e copiare byte al suo interno. L'osservatore misura i fault compresi fra ingresso e ritorno alle API, non le istruzioni che li causano. I fault nella misura a vuoto e il residuo non attribuito sono separati dai delta per sito. L'output distingue offset del vettore sorgente, del temporaneo iniziale e di quello dopo la crescita. La zona dati nel temporaneo inizia a offset relativo +80. Il primo store dell'allocatore e il primo store su una precisa pagina non si ricavano dai conteggi.

## Verifiche locali

Da questa directory impostare `O` sulla cartella del [replay ARM verificato](../../../docs/evidence/v1.91-rc1/tools/smb-datapath/tx-buffers/README.md), `HEADERS` sull'albero di include, `CC` su arm-linux-gcc e `QEMU` su qemu-arm. Il controllo si ferma se esiste già l'oggetto da produrre. La cartella esportata contiene solo testo e i test sintetici usano la libreria standard Python. I comandi non accedono alla rete.

```sh
python3 -B test_sites.py
bash verify-sites.sh
```

Per ogni lotto SIM-06 concluso usare `python3 -B site_summary.py "$BATCH"`. Il riepilogo ricalcola la somma dei siti, il numero di pagine residenti e le differenze di copertura dal lotto pubblico, senza dipendere dagli offset puntuali. Una corrispondenza fra variazione delle pagine residenti e fault della copia indica soltanto l'uguaglianza numerica in quella chiamata.
