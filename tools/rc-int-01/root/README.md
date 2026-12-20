# Riprodurre la root e verificare il rientro

**r5.** Seguire la [build a due root](../r5.md) e il [ritorno alla rev2](rescue-rev2.md). I comandi storici per G2 si riferiscono a `8749da7`.

**Review confluita nella r5.** Per riprodurre G2/rev2 usare il commit `8749da7`. In questa revisione il delta residente atteso contiene 21 file, incluso `usr/sbin/revival-media`, e il digest del selettore SMB è aggiornato. Costruire esclusivamente in una destinazione nuova. I risultati G2 sotto non qualificano queste modifiche.

La revisione di banco **G2/rev2** usa una sola p1 `S1.ext4` con S0 attivo all'avvio su R0, ETH-H e R1. Il selettore temporaneo sceglie S1 solo a servizio fermo con policy CESA già valida. La scelta scompare al riavvio. La p1 `S0.ext4` senza il pacchetto è un riferimento separato. Non sostituirla tra due misure S0/S1. Le p1 X0 e X1 derivano entrambe dal profilo S0 senza pacchetto S1 e contengono i moduli propri.

## Dalla root qualificata al contenuto della candidata

La costruzione incrementale parte solo dalla p1 B r4 di 128 MiB con SHA-256 `65c00ffdad2cb00efa58563571c1eae24d9935d3dbcceafa3640c78368f345fc`. Richiede i file privati del laboratorio. Ha conservato configurazione della macchina, versione interna 1.91-rc1, UUID, ancoraggi e librerie. Individuare la build dal manifesto esterno e dalle impronte, mai dalla sola stringa di versione. Il percorso evita di ricompilare da capo la distribuzione Buildroot o Samba. Non produce un template di release universale.

- **Storage e dashboard.** [stage.sh](stage.sh) ricompila in ARM i due programmi di gestione topologia e protezioni mediante gli installer del progetto. Crea i servizi e gli asset per LAN con pacchetti e Media. Il confronto con la p1 iniziale ammette solo i [20 file di sistema](s0.paths) attesi. Il controllo completo percorre anche tutti i file e i link estratti.
- **Regressione ereditata.** L'immagine r4 e la sua base precedente ai due moduli MD contenevano nella tabella root solo il campionamento salute. La prima costruzione a 19 file conservava l'omissione. Il controllo `launch-audit.py --require-overlay storage --require-overlay media` ha fermato la consegna. G2/rev2 reinstalla la [tabella](crontab) da quattro righe identica alla r3, controllata contro gli installer della candidata. Ogni eseguibile deve essere presente. Eventi ogni minuto, salute e Media ogni cinque, manutenzione al minuto 1 e poi ogni cinque. Nessun cambio all'algoritmo dello scheduler. Le p1 iniziali sono escluse. Ricontrollare cron e guardie anche a sistema avviato.
- **Samba.** Il [commit di B](https://github.com/LoreXaI/Revival-OS/commit/fc6ddb3e82cd7c134d3333ee42af95a10290acef) è integrato in `eca9220` senza i listener, i runner o le sonde del laboratorio. Lo script ricrea i [cinque file aggiuntivi o aggiornati](s1.sha256), con un eseguibile privato e dipendenza esplicita, senza cambiare GnuTLS globale. Verifica anche l'installer senza modalità overlay sullo staging con header del target. La ricetta ordinaria prevede `REVIVAL_SAMBA_S1=1` o `--samba-s1` nel kit. Il controllo locale sullo staging non certifica una nuova build completa del template con un altro sysroot.
- **XOR.** Da R0 a X0 le dipendenze MD passano dalle richieste Kbuild alla configurazione effettiva. X1 cambia il solo simbolo ASYNC_TX_DMA rispetto a X0. Preservare tutti i 63 file di ciascun profilo e la sua coppia di recupero. Vedere la [matrice kernel](../kernel/README.md).

## Comandi offline

Da checkout pulito usare directory nuove e percorsi assoluti. Oltre agli [ingressi dei kernel](../kernel/README.md), esportare CC Bootlin ARM GCC, KIT per la cartella storage-source del kit sorgente RAID, UTIL per il suo util-linux 2.41.5 compilato staticamente, HEADERS per gli include ARM di GnuTLS e Nettle e PATCHELF per l'eseguibile host Buildroot 0.13. La [distinta](build-inputs.json) vincola compilatore, archivi statici e header. I file proprietari e gli identificativi non fanno parte del repository.

~~~bash
set -euo pipefail
umask 077
r=tools/rc-int-01/root
bash "$r/build.sh" "$P1" "$kernel_output" "$roots"
(cd "$roots" && sha256sum -c SHA256SUMS)
python3 -B "$r/usb-plan.py" "$before" "$P1" "$roots/S1.ext4" "$plans"
~~~

Per replicare usare output e checkout nuovi e confrontare p1, rapporti e tutte le impronte del kernel. Il pianificatore legge solo immagini regolari. Scrive una copia sparsa del modello USB originale, controlla il contenuto atteso su p1 nelle due direzioni, GPT e ogni byte esterno a p1. Il file di layout del laboratorio non rappresenta una lettura corrente del supporto. Per l'installazione di servizio B verifica firme del kit privato con gli ancoraggi già registrati, capienza, p2, p1 e layout effettivi. La regola dell'aggiornatore impone massimo 100663296 byte per SWU e almeno ceil(2 × byte SWU / 1024) + 16384 KiB disponibili prima del caricamento. Non riutilizzare i bundle guest con chiavi di prova.

## QK-01

Usare il [ponte fissato a 174b2cf](https://github.com/LoreXaI/Revival-OS/tree/174b2cfd0d7ae93f27d7656d7f0de9072908ad67/tools/kirkwood-sim/qk01) e il suo ambiente privato LAB. Verificare anche la versione delle librerie del client locale. Passare all'adattatore il digest atteso, ricavato da un manifesto indipendente. Eseguire ogni diversa condizione in un output nuovo.

~~~bash
python3 -B "$r/qk.py" "$bridge" "$LAB" "$roots/S1.ext4" "$out" "$sha_S1" --nfs-timeo 50
python3 -B "$r/qk-report.py" "$out" "$sha_S1"
~~~

Il ponte controlla sei runner ufficiali, associa al nuovo profilo la sola p1 selezionata e genera due guest da zero. La famiglia RC-INT-01 separa queste acquisizioni dal precedente esperimento. Le durate del client NFSv3 TCP loopback hanno due configurazioni distinte. `--nfs-timeo 5` conserva la richiesta breve del banco storico, `50` sposta da 0,5 a 5 secondi il timeout iniziale di quel solo mount. In entrambi i casi valgono soft e retrans=1. Un arresto non è una misura completata. Il test esige esito NFS, rilettura e confronto dei dati, identità SMB e assenza di perdite. L'applicazione SMB nel guest usa il servizio software di default. Due richieste diagnostiche di taglia diversa nello scenario non cambiano la configurazione sul NAS. Il modello H0 riceve gli eventi dei singoli membri già ripartiti da MD, senza espandere una seconda volta il RAID.

### Cronologia e controprova

[Sei tentativi](qk-attempts.json) in ordine di esecuzione. Ogni riga significa acquisizione guest e replay per membro. I valori sono richieste, non secondi. Una coppia incompleta resta esclusa dal confronto.

| ID | p1 | timeo in decimi di secondo | Replica 1 | Replica 2 |
|---|---|---:|---|---|
| q0 | S0 iniziale | 5 | Verifica del job NFS fallita, causa ignota | Non avviata |
| q1 | S0 iniziale | 5 | 4 122 | 4 174 |
| q2 | S1 iniziale | 5 | Errore di I/O NFS in limit | Non avviata |
| q3 | S1 rev2 | 5 | 4 167 | Errore di I/O NFS in limit |
| q4 | S1 rev2 | 50 | 4 174 | 4 141 |
| q5 | S1 rev2 | 5 | 4 136 | 4 084 |

La [prova col timeout esteso](qk-results.json) e la [controprova breve](qk-control.json) sono entrambe complete. Nessuna identifica la causa dell'errore intermittente di I/O. I sei servizi e controlli pre, post, free, limit, smb e nfs sono verificati in ciascuna delle quattro repliche finali. Le richieste offerte cambiano fra acquisizioni. Per ogni singola acquisizione il replay completa esattamente il lavoro offerto. Conservare il controllo NFS sul ferro.

Per riconciliare il registro privato con directory q0…q5, eseguire `python3 -B "$r/qk-history.py" "$archivio" | cmp - "$r/qk-attempts.json"`. Le prime prove precedono la diagnostica finale. I digest conservano le differenze di strumentazione. Le ricevute non contengono le console.

### Passaggio USB concordato

Prima del primo cambio di kernel si verifica la transizione p1 sulla coppia C2+C0 di servizio. Il confronto offline dei 199 file sotto /lib/modules fra p1 r4 e S1 rev2 ha trovato identici i contenuti, inclusi i 63 del kernel LCD Lab. Questa verifica riguarda i byte dei file. Il banco deve confermare la corrispondenza con il sistema in uso. Per entrambe le direzioni i pacchetti privati selezionati sono da 75 383 808 byte con gzip livello 9. Soglia minima p2 pari a 163 618 KiB a ogni caricamento. A ha verificato entrambe le firme con gli ancoraggi pubblici di r4 e riconciliato i quattro payload decompressi con il piano. I pacchetti non fanno parte degli allegati pubblici.
