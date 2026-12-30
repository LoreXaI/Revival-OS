# Quale lavoro limita la ricezione del Kirkwood?

La candidata 1.91 del TS-419P+ usa H3, RX128 e [NFSv3 a 256 KiB](opt-02-phy.md).
La revisione parte da `a6c926c`, immagine `809b8018`, Linux 6.12.119,
SATA-01B, RAID1 LDMIA-U, Samba CTR e MC-14. La stabile 1.90 resta invariata.
Il [dossier del simulatore](https://github.com/LoreXaI/Revival-OS/blob/287551204b0400c9466209b3c3c659bc388af78f/wiki/docs/testing/asym01-selezione.md)
fissa le ipotesi prima del banco. [Indice dei collaudi](index.md).

## Cosa misura il ricevitore?

RX84 ricostruito coincide con l'eseguibile della consegna. Per distinguere il
lavoro del verificatore dalla consegna al processo si alternano quattro percorsi.
Solo `full` controlla ogni byte. `copy` conserva la copia utente,
`MSG_TRUNC` verifica che il buffer resti intatto e `splice` drena una pipe.
Le differenze fra coppie includono cambi di ritmo e di lavoro del kernel.
Sommare questi contributi sovrastimerebbe il beneficio conseguibile sul servizio.

Il derivato conserva TCP_INFO prima e dopo il ciclo. Il guest ARM926 ha restituito
248 byte in entrambe le letture per i quattro percorsi. In emulazione del solo
processo la chiamata è risultata indisponibile. Il mittente conserva anche lo
stato dopo la conferma del ricevitore. Separare i byte ritrasmessi, i DSACK,
gli arrivi fuori ordine e i timeout cumulativi del singolo socket. Le fotografie
della finestra e del timer non descrivono gli eventi intermedi. I contatori
di Loss Probe e finestre zero riguardano il sistema. Zero eventi in entrambi i
profili vale come controllo. Per attribuire un episodio alle famiglie di ETH-06
servono la sequenza e il contesto temporale dei segmenti.

## Il ring o la sincronizzazione DMA?

Due porte con 256 descrittori ciascuna costano circa 509 KiB nominali in più
di RX128. La taglia letta con ethtool non dimostra che tutti gli slot siano
stati riforniti. Su GE1 isolata il controllo 128 → 160 → 128 separa la riapertura
dal cambio di taglia. Segue 128 → 256 → 160 → 160 → 256 → 128 con tratto
centrale senza riallocazione. La gestione resta su GE0. Cambi solo a porta
amministrativamente disattivata, ripristino di taglia, indirizzo e stato
iniziali. Crediti, moderazione, offload e TX512 restano fissi.

**RX-SYNC resta sospesa.** Il prefisso sincronizzato potrebbe bastare per il
pacchetto. Occorre provare la copertura delle scritture DMA del 6282 e il
ritorno alla CPU del resto del buffer prima del riuso. In Linux 6.12.119
`tcp_try_coalesce` può arrivare a `skb_try_coalesce` e scrivere nello spazio
di coda. Il prototipo usa SKIP durante lo smontaggio della mappatura.
Il [calcolo degli intervalli L2](evidence/asym-01-phy/v1/cache.json)
distingue il costo potenziale dal tempo reale. Con il 2,178% dei segmenti
dati storici interessati e un risparmio ipotetico di 250 ns ciascuno, 5,57 ns
aggiunti agli altri annullerebbero il saldo. Gli ACK in ritorno durante TX
richiedono una verifica distinta. SDMA128 e CB128 restano prototipi.

## Cosa garantisce la cessione di pagine?

Il [controllo del servizio N256](evidence/asym-01-phy/v1/nfs.json)
in ARM926 copre una singola WRITE da 256 KiB e quattro scritture di 16 MiB
più 37 byte. File nuovo, troncamento sullo stesso inode, estensione e
riscrittura hanno prodotto 65 WRITE e un COMMIT ciascuno. Verifiche ai due
estremi, errore di stop e perdita del controllo tra casi esercitano il rientro.
Il guest usa loopback e sostituti per l'identità fisica e le protezioni del banco.

- [tmpfs in modalità 23](evidence/asym-01-phy/v1/tmpfs.json) conserva un
  prefisso di 131072 byte durante ENOSPC. Il ripristino usa troncamento e
  fsync dal client sullo stesso inode. Il numero di byte richiesti a NFSD
  da solo non certifica il contenuto. La [composizione H3 isolata](evidence/asym-01-phy/v1/h3-tmpfs.json)
  esclude la modifica ext4. Fra i 48 moduli della p1 cambiano solo NFSD e
  SUNRPC. Il kernel cambia e la compilazione da sola non qualifica l'avvio.
  Prima del banco servono il controllo della pressione di memoria durante
  il reintegro RPC e il confinamento della modalità, che ha portata globale.
- [ext4 in modalità 25](evidence/asym-01-phy/v1/ext4.json) adotta 4031 e 3966
  pagine su 4096 nei due ordini in emulazione, zero sulla riscrittura.
  Il caso ENOSPC iniettato esercita il recupero del donatore prima degli
  azzeramenti e un nuovo tentativo nativo. Il contenuto passa la verifica
  dopo smontaggio pulito, e2fsck e rimontaggio in sola lettura.
  Il [controllo per offset](evidence/asym-01-phy/v1/host.json) distingue
  anche scambi di pagine che un contenuto periodico potrebbe nascondere.

Restano da provare separatamente scrittori concorrenti, troncamenti in corsa,
buchi, errori dei dispositivi, interruzione durante writeback e riproduzione
del journal con verifica indipendente dopo recupero. Nessun uso sui dischi
reali. L'eventuale promozione Ethernet è indipendente da questa qualifica.

## Come verificare le prove offline

Scaricare gli estratti sopra insieme al [manifesto](evidence/asym-01-phy/v1/manifest.json),
alle [impronte](evidence/asym-01-phy/v1/SHA256SUMS.txt), al
[riduttore](evidence/asym-01-phy/v1/replay.py.txt) e al
[risultato](evidence/asym-01-phy/v1/results.json) nella stessa directory.
Eseguire `sha256sum -c SHA256SUMS.txt` e
`python3 -B replay.py.txt | cmp - results.json`. Le console integrali,
gli eseguibili e le identità restano nel deposito privato.

## Dove cade una ritrasmissione?

| Caso storico | Indizio temporale necessario |
|---|---|
| A, fine dati | Ultimi byte disponibili, coda vuota e credito residuo. Con MSS 1448 il resto di 64 KiB è 376 byte. |
| B, fine credito | Coda ancora alimentata e ultima sequenza sul margine della finestra, mobile al variare del credito. |
| C, buco interno | Salti di sequenza delimitati da dati ricevuti, SACK e riscontro dei riempimenti, come nella READ 47 del turno 94. |
| D, chiusura | Dati già riconosciuti, evento in chiusura senza byte ripetuti. In MEM-04B il guest passa da 36 casi su 40 a zero su 40 drenando prima della chiusura. |
| B2, GET del turno 92 | 526 repliche e 761648 byte su 49 MiB, un RTO e zero DSACK. I due bordi non associano gli eventi a una singola READ. |
| Indeterminato | Mancano sequenze o cronologia. Conservare il conteggio con la sua copertura. |

I [replay TCP](https://github.com/LoreXaI/Revival-OS/blob/c48b8be3833044170469a6a97f72a5aece0d8b64/wiki/docs/testing/tcp-replay.md)
e [SIM-07C](https://github.com/LoreXaI/Revival-OS/blob/c48b8be3833044170469a6a97f72a5aece0d8b64/wiki/docs/testing/sim07c.md)
mostrano perché il resto da 376 byte da solo non identifica una causa.
Nello [storico ETH-06](https://github.com/LoreXaI/Revival-OS/blob/c48b8be3833044170469a6a97f72a5aece0d8b64/wiki/docs/testing/eth06.md)
il turno 84a registra 112 e 212 repliche/GiB in RX singola su GE0 e GE1,
1252 e 1212 in simultanea, pari a 1232 sull'aggregato. L'i3 diretto conserva
la firma corta. Via R8000 il confronto PHY-01 con i3 a 4 MiB/s riguarda TX
con zero eventi. Serve lo stesso verso, peer, porta e domanda per isolare
l'effetto del router. La maggiore pressione con due porte da sola non
dimostra retroazione CPU–TCP.
