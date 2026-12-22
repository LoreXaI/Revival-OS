# Immagini sperimentali P1, P2 e P3

Usare un checkout pulito di questo ramo con la storia fino ad ab2001c, un file regolare P0 esatto, e2fsprogs 1.47.2 e una nuova directory di laboratorio. Nessun dispositivo a blocchi. Serve il profilo profiles.json pubblicato fra gli allegati storage-gate/v2. Il procedimento verifica il digest prima e dopo, applica modifiche solo alla copia e rifiuta output diversi dalle repliche pubblicate. Scartare l'output in caso di errore.

Fornire ARM_ROOT estratta da P0, ARMCC con il corrispondente g++, ARMJSON con gli header e la libreria statica Jansson ARM, OPENSSL_INCLUDE per armel 3.5.10. DEV_INCLUDE raccoglie i soli header di libxmlrpc-core-c3-dev 1.60.05-1, libcurl4-openssl-dev 8.18.0-1ubuntu2 e libtorrent-dev 0.13.8-2.1build3. Gli ultimi tre pacchetti sono di sviluppo host. Il compilatore e le librerie collegate sono ARM. Il controllo dei simboli e la prova dei frammenti di dispatch non esauriscono la compatibilità con i demoni. Per una release ripetere la verifica contro lo SDK finale e le azioni applicative reali.

```bash
bash tools/sys01-profiles/build.sh "$LAB/objects"
for p in P1 P2 P3; do
    python3 -B tools/sys01-profiles/compose.py "$p" "$P0" "$LAB/objects" "$LAB/$p" "$MANIFESTS"
done
```

P1 preserva la correzione resume-volume presente nella base installata mediante applicazione del solo diff dell'indicizzatore. P2 seleziona esplicitamente la build a eventi. Il valore predefinito dell'installer di sviluppo resta periodico. P3 è l'unione senza sovrapposizioni. L'audit dei punti di lancio richiede il pin di revival-supervise della revisione storage per P1 e P3 e quello di P0 per P2. Le immagini sono radici ext4 non firmate. La verifica di recupero richiede l'adattatore guest di laboratorio e chiavi effimere. La prova di aggiornamento di una radice non prova l'esecuzione di tutti i suoi servizi.
