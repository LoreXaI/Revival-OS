# DIAG v3 · RA su un inode di md0

**Sorella diagnostica per Linux 6.12.119.** Approvata solo per il
laboratorio offline. Richiede il controllo comune con `v3_claim` e
`v3_release`. Applicare `patch -p1 < ra.patch` sulla sorgente DIAG v3
con mm/readahead.c originale 415f9bad. Inversa con `patch -R -p1`.
`python3 -B make.py "$src" | cmp - ra.patch` riproduce il delta.
Nessun campo nuovo in file_ra_state. A controllo spento resta la lettura
della modalità nei due percorsi e cambia la disposizione del codice.

## Custodia B

1. Seguire prima RAID1-READ-02, servizi e protocollo. Richiedere volume
   ext4 md0 atteso, membri invariati, RAID1 sano, protezioni e autorizzazione
   del turno. Associare identità del volume, inode e digest al file ammesso.
   Gli alias dello stesso inode condividono la prova. Escludere altri utenti
   e mutazioni. Salvare e rileggere il BDI prima delle aperture. Confronti
   A/A, AB e BA con REF finale e migliore nativa a parità di stato freddo,
   lettore e controllo. Una dose verificata è l'unità indipendente.
2. Un solo custode con CAP_SYS_ADMIN apre il file locale O_RDONLY e
   /proc/revival_ra O_RDWR, entrambi CLOEXEC senza duplicati ereditati.
   Il controllo comune esclude revival_hr per tutta l'apertura. La scrittura
   è una coppia di u32 ARM little endian (modo, fd locale). Il modo 1
   richiede BDI 128 KiB. 128 e 256 limitano l'anticipo in KiB con BDI
   1.024 KiB fisso. Il modo 2 sospende i rinnovi sullo stesso BDI e forza
   una pagina nel ramo sincrono ordinario. La coppia (0,0) spegne la
   variante. Vietare passaggi fra famiglie senza rientro e drenaggio.
3. Ogni read da 32 byte deve restituire otto u32, versione 3, modalità,
   ingressi sul bersaglio, concessioni di crescita, prima pagina concessa,
   interruzioni, conflitto BDI, ingressi di altra apertura durante la crescita.
   Contatori di sessione conservati a zero modalità fino alla nuova
   attivazione. Un conflitto sospende l'effetto fino al reset. Il contatore
   concessioni precede le allocazioni. Il tetto non espone un conteggio
   delle contrazioni. Verificare sempre modalità e attività sul bersaglio.
4. Custode con scadenza esterna. Alla perdita del lettore, errore, stallo,
   protezione o identità dubbia, interrompere le nuove dosi, scrivere
   (0,0), leggere modo zero, chiudere entrambi i descrittori e verificare
   nuova apertura in REF. La chiusura dell'ultimo riferimento disarma anche
   dopo SIGKILL. Nessuna scadenza autonoma interna. Attendere lettori,
   cache NFSD e I/O residui. Ripristinare il BDI originale solo a identità
   confermata e rileggere. La chiusura non ritira richieste già ammesse.
   Nessuna istruzione del guest che crea dischi o invalida cache va sul NAS.

## Criterio e limiti

Crescita alla prima apertura idonea fissata con get_file, dopo almeno
4.096 pagine di distanza in marcatori consecutivi attesi da 32 pagine.
Finestre da 256 pagine con prossimo marcatore a 32 pagine dalla fine.
Il nominale e la dimensione lasciata nell'apertura restano da 32 pagine,
così REF non eredita la finestra grande. Il file deve avere almeno 32 MiB.
La politica differisce da READ-02. Non riusa la sola storia in cache.
Il marcatore non prova il consumo di tutti i byte fra due accessi.
Un'apertura NFSD può servire più RPC o più utenti. Il riferimento
aggiuntivo prolunga la vita dell'apertura e va sempre rilasciato.

Il tetto restringe il nominale senza riscriverlo. La richiesta oltre soglia
conserva l'eccezione io_pages. Contrazione solo su marcatore atteso di
ordine zero e richiesta compatibile. RANDOM sincrono, WILLNEED, accessi
diretti e formazione iniziale delle finestre mmap seguono i propri
percorsi. Pagine già presenti non vengono espulse. Distinguere settori,
richieste e beneficio applicativo. Preservare i criteri del piano comune,
compresi CPU per MiB, banda, continuità, secondo lettore, pressione,
integrità e drenaggio. Resta aperto il confronto fisico con le native.

## Riproduzione

Preparare percorsi nuovi e temporanei privati. Il primo argomento è
la radice della candidata che contiene kernel/hr-softirq-01/guest.py
SHA c839f6f9. L'immagine ARM926 b79282fc usa NFSD integrato.
Il guest senza scheda di rete attende eth0 invano all'avvio. La prova
usa soltanto loopback. Il tentativo iniziale run1 ha incontrato la quota
di /tmp prima dell'avvio. Le prove successive usano /dev/shm.

```sh
export TMPDIR=/dev/shm
python3 -B guest.py "$candidate" "$images" "$qemu" "$kernel" "$cc" "$out/local" >"$out/local.log" 2>&1
python3 -B extract.py "$out/local"
python3 -B nfs.py "$sim/tools/kirkwood-sim" "$out/nfs-kit"
python3 -B "$out/nfs-kit/guest.py" "$candidate" "$images" "$qemu" "$kernel" "$cc" "$out/nfs" >"$out/nfs.log" 2>&1
python3 -B extract.py "$out/nfs"
```

## Cosa attestano gli estratti?

`RA_EVIDENCE="$allegato" python3 -B test_ra.py` verifica il delta,
la geometria del marcatore, il calcolo ideale del limite ed entrambi gli
estratti. Gli ultimi due si rigenerano con extract.py dai log privati.

* **Locale, guest.json**. RAID1 1.0 su due dischi sintetici da 64 MiB,
  RAM 128 MiB, file di 40 MiB con parola distinta per posizione. Guardie
  per conflitti HR, seconda apertura di controllo, argomenti non ammessi
  e SIGKILL del custode. A 16 MiB nessuna crescita, poi otto concessioni
  fino a 24 MiB. Primo marcatore alla pagina 4.128. Ritorno a REF sullo
  stesso file e 32 pagine residenti oltre 28 MiB. Un salto fra due tratti
  da 10 MiB e una seconda apertura su 4 MiB non ottengono concessioni.
  Tetto a BDI fisso 1 MiB, sequenza 128 → REF → 256 → sospensione → REF.
  Pagine residenti nelle successive 512 dopo 100 ms di attesa pari a
  32, 480, 96, 0 e 496. L'ultima lettura usa l'apertura nata col tetto.
  L'osservazione mincore comprende pagine ammesse in precedenza.
* **Loopback, nfs.json**. NFSv3 TCP, due worker, mount N256, letture
  applicative da 64 KiB. Zero concessioni a 16 MiB, poi 20 fino a
  36 MiB con primo indice 4.320. Altri 4 MiB in REF. Filecache passa
  da zero a 320 acquisizioni, 319 hit e una allocazione senza rilasci.
  Le 320 operazioni READ su 40 MiB corrispondono in media a 128 KiB
  utili. La negoziazione a 256 KiB non prova la taglia di ogni RPC.
  Non è visibile req_count per rinnovo. Un rinnovo con domanda superiore
  a 32 pagine azzera la storia. Questa dose ha concesso crescita, senza
  dimostrare la stessa continuità con più client o con un altro profilo.

Rimangono da qualificare sul nuovo kernel i controlli EIO e consigli
individuali di READ-02, la pressione di memoria, il tetto nella cache
NFSD e la concorrenza sostenuta. Non trasferire al silicio tempi QEMU.
