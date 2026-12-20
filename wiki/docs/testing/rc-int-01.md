# Integrazione sperimentale 1.91

**RC-INT-01 v2 · TS-419P+ · 20 dicembre 2026.** Il lotto G2/rev2 è pronto per il controllo fisico di B. Nessun risultato di questa pagina autorizza la promozione della candidata. Il [piano di integrazione](https://github.com/LoreXaI/Revival-OS/tree/a6937950e0dbd5725e508827a3f38e0b5bc1a4c1/tools/rc-int-01) parte da `71e1978` e separa la macchina di servizio dalla nuova immagine.

## Quale combinazione è pronta

| Elemento | Evidenza locale | Decisione al passaggio G2 |
|---|---|---|
| R0, ETH-H, R1 | [Build e abbinamenti](evidence/rc-int-01/rev2/kernel.json) e [prove software Ethernet](evidence/rc-int-01/rev2/ethernet.json) | R0 controlla C2 64/64/64 a RX/TX 250/0 µs senza sonde. ETH-H isola le guardie. R1 cambia l'allocazione nel contesto NAPI. Richiede conferma RX e confronto in ritorno. |
| S0 e S1 | [Qualifica ARM926 e servizi](evidence/rc-int-01/rev2/arm926.json) | Una sola p1 S1 rev2, S0 al boot. S1 si abilita a servizio fermo. READ rimane 8 MiB con porzioni TX interne da 120 KiB. Provider e vantaggio da verificare sul pacchetto reale. |
| X0 e X1 | [Replay XOR ed errori](evidence/rc-int-01/rev2/xor.json) | Due build complete offline con moduli propri. Dopo avere risolto le dipendenze MD in X0, X1 varia solo CONFIG_ASYNC_TX_DMA. Nessun cambio XOR nel banco congiunto. |

Le due compilazioni hanno restituito 385 file identici su 385. Otto abbinamenti kernel e p1 hanno superato la verifica statica. Quattro scambi di moduli e cinque alterazioni di avvio sono stati respinti. Gli avvii ARM926 usano kernel guest dedicati. Il MAC, la NOR e i canali DMA del Kirkwood richiedono la macchina reale.

### Difetto trovato nella root iniziale

La root r4 conservava il solo campionamento salute nel crontab di sistema. La prima costruzione è stata esclusa dal controllo di avvio. La rev2 ripristina la tabella completa già verificata in r3 con eventi, salute, Media e manutenzione. Periodi e algoritmo di scheduling restano invariati. Il passaggio dal sistema di servizio a R0 comprende anche queste differenze. Non isola il costo di C0.

### Volumi, aggiornamento e ritorno

Le 12 geometrie per ciascuna delle tre configurazioni guest S1, X0 e X1 hanno superato 36 prove con 33 check, 189 verifiche SHA-256, 12 sostituzioni di membri e 36 controlli ext4. Gli otto avvii USB essenziali controllano persistenza e cron. Le quattro prove di soccorso usano firme di laboratorio e verificano l'intero disco dopo il rollback. Le coppie sono r4 con S0 o S1 e S0 con X0 o X1.

Per il banco i due pacchetti privati sono verificati separatamente. Prima del caricamento B controlla anche la p1 viva, la geometria GPT e almeno 163 618 KiB disponibili su p2. Consultare [aggiornamento e recupero](../flows/update-recovery.md) e [guida QNAP di main](https://github.com/LoreXaI/Revival-OS/blob/8791b53a3867d55b9c648b61bcb85d4208e19049/wiki/docs/flows/qnap-recovery.md). Il recupero del firmware non protegge i dati dei dischi.

## QK-01 e anomalia NFS

Il [registro dei sei tentativi](evidence/rc-int-01/rev2/qk-attempts.json) comprende i primi arresti. In q0 fallisce la verifica del job NFS. In q2 e nella seconda replica q3 il guest segnala un errore di I/O NFS durante il carico misto limitato. Le prime tre coppie usavano root superate. Da q3 la root è S1 rev2 con servizio S0.

| Coppia su rev2 | Timeout iniziale del client NFS locale | Richieste per replica | Esito |
|---|---:|---|---|
| [q4](evidence/rc-int-01/rev2/qk-results.json) | 5 s | 4 174 e 4 141 | Entrambe complete |
| [q5](evidence/rc-int-01/rev2/qk-control.json) | 0,5 s | 4 136 e 4 084 | Entrambe complete |

Il replay per membro completa tutte le richieste di ciascuna acquisizione, senza perdite né residui. Ciascuna replica supera le sei verifiche di servizio. Il ritorno al timeout breve riesce anch'esso. La causa dell'errore intermittente rimane aperta. I tempi virtuali hanno coefficienti sintetici, senza taratura o impiego delle riserve. Nessun cambio del timeout sul NAS.

## Cosa decide il banco

La [review del piano](evidence/rc-int-01/rev2/method.json) copre controlli sintetici e finestre temporali. B misura la ripetibilità su R0/S0 prima delle alternative. Segue il confronto R0 → ETH-H → R1 → ETH-H → R0. Sul primo R0 si confrontano anche S0 e S1, poi si ripristina S0. Si ripete il confronto Samba sul driver scelto se diverso da R0. Le 289 o 339 posizioni previste includono la verifica finale di resilienza. Servono integrità, stabilità e misure appaiate. Dove manca una sonda il provider resta ignoto.

Per XOR il guest verifica il ripiego software e conserva due casi sintetici di mancato avanzamento. I cinque kernel target hanno il supporto loop disattivato. La [futura prova RAID5](https://github.com/LoreXaI/Revival-OS/blob/a6937950e0dbd5725e508827a3f38e0b5bc1a4c1/tools/rc-int-01/xor-loop.md) richiede due varianti dedicate, supporti di prova e conferma delle operazioni effettivamente completate dal motore Marvell.

## Verificare le prove

Il [manifesto](evidence/rc-int-01/rev2/manifest.json) identifica la sorgente Git di ogni allegato. Le [impronte SHA-256](evidence/rc-int-01/rev2/SHA256SUMS.txt) includono il manifesto. Gli estratti sono copie dei JSON di laboratorio pubblicabili. La ripetizione integrale richiede immagini e log privati. Dal checkout del ramo si possono verificare gli estratti senza accedere al NAS.

~~~bash
python3 -B tools/rc-int-01/wiki.py
d=wiki/docs/testing/evidence/rc-int-01/rev2
(cd "$d" && sha256sum -c SHA256SUMS.txt)
python3 -B tools/rc-int-01/qualification/public/check.py "$d/arm926.json"
~~~

Alla revisione congiunta A e B allegheranno i lotti fisici separati e il verdetto. Il trasferimento dei risultati consolidati nell'indice Collaudi della wiki principale spetta ai responsabili dell'integrazione autorizzata.

## Review indipendente successiva a G2

**Sperimentale, solo host.** Per riprodurre la revisione congelata usare `8749da7`. Le immagini e i risultati G2 sopra restano associati a quel commit. Le [prove della review](evidence/rc-int-01/review-01/host.json) e il [digest](evidence/rc-int-01/review-01/SHA256SUMS.txt) riguardano il solo ramo di revisione.

- Un cron completo poteva convivere con un servizio SysV assente. Ora l'audit dei profili richiesti controlla anche S43, S44, S46 e S54. Media rimane opzionale nei profili privi del pacchetto.
- Il selettore S1 controllava i digest elencati ma accettava anche un sottoinsieme corretto. Ora richiede tutte le otto voci distinte. La verifica di completezza integra quella del contenuto. Verificare anche la selezione S0/S1 e il ritorno con i file reali prima di adottarla.
- Il rientro tardivo dei servizi conservava un lock esclusivo incompatibile con il lock condiviso chiesto da Media. Ora S58 riprende la lista nella fase clienti, con protezione condivisa e serializzazione per volume. Una sonda fallita consuma un tentativo. Un lock di gestione Media occupato conserva il lavoro senza consumare un tentativo. Il nuovo comando e il chiamante devono essere distribuiti insieme. Verificare su guest più servizi, proprietà del volume, spegnimento e ripristino prima di una prova fisica.
- Il prototipo MISSED resta fuori dalla serie kernel. In due giri con una sola accettazione NAPI, il riarmo subordinato al completamento passa da due scritture a una. Restano da verificare IRQ reali, arresto, NETPOLL e ripresa sotto pressione. Nessuna inferenza sulle prestazioni del silicio.

Dalla radice del ramo, con sorgenti Buildroot e Linux già disponibili e gli oggetti Git Ethernet storici

```sh
python3 -B buildroot/full-system/workload/test-launch.py "$BUILDROOT"
python3 -B buildroot/full-system/samba-s1/test-manifest.py
python3 -B buildroot/full-system/storage-layout/test-raid-media.py
python3 -B tools/rc-int-01/ethernet/review/missed.py "$LINUX" --repo "$PWD"
```

Per il rientro usare la serie e le immagini originali G2. Conservare separatamente i nuovi artefatti. La procedura di rollback alla root r4 ripristina anche la sua tabella cron ridotta.
