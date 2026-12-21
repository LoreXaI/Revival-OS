# QK-01 · Revival OS dal guest ARM926 al simulatore Kirkwood

[MEM-03 · servizio applicativo e parità](mem03/README.md)

[Rete, servizi e recheck](NETWORK.md) · [Rapporto iniziale](RESULTS.md) · [Passaggio ad A e B](HANDOFF.md) · [Scenario](scenario.json) · [Manifest](inputs.json) · [Guest](guest/README.md) · [Contratto e modello](bridge/README.md) · [Verifica indipendente](audit/README.md) · [Calibrazione progressiva](calibration/README.md)

Solo TS-419P+. Questo ramo aggiunge adattatori al banco ufficiale ARM926 e al simulatore. Linux nel guest decide come distribuire gli I/O. Per ogni membro un backend locale registra le richieste effettivamente ricevute. Il simulatore può sostituire i costi successivi a quel confine. Nessun accesso al NAS, modifica a QEMU o componente diagnostico da installare nel firmware.

La figura rappresenta il profilo originale. Il [percorso di rete](NETWORK.md) opzionale porta anche il client NFS sull'host, associa la geometria Ethernet alle fasi di I/O e riproduce le trame nel modello C2. Il client locale resta il controllo.
Il [replay su core condiviso](NETWORK.md#contesa-su-un-solo-core--core-v1) distingue CPU, attese e sovrapposizioni fra DMA, motore e dischi a parità di arrivi.

```text
                   scenario.json → piano risolto, seed e digest
                                    │
              ┌─────────────────────┴────────────────────┐
  client SMB host → usernet ristretto → 8139cp    client NFSv3 TCP guest → lo
              └─────────────────────┬────────────────────┘
                  servizi r4, ext4, manutenzione, Linux MD
                       │                              │
        esiti, digest, snapshot                 SCSI → QEMU → NBD
                       │                      un socket Unix per membro
                       └───────────┬──────────────────┘
                              capture.json
                                   ↓
                  QK v1 → validazione e riconciliazione
                     ├→ invarianti, differenze ed esclusioni
                     └→ arrivi per membro → FIFO → H0 EDMA → IRQ Orion
                                           solo nel calendario virtuale
  lotti fisici K5/K6 → controllo esterno separato → interfacce SIM-07
```

## Ripetere da checkout pulito

Dalla radice di questo ramo entrare in `tools/kirkwood-sim/qk01`. Linux x86-64, Python 3.12 con librerie del banco per i boot, Git, e2fsprogs con debugfs e mkfs.ext4, strumenti GPT richiesti dal runner di rilascio, QEMU system ARM con usernet, SCSI e backend NBD, dtc e smbclient. Usare l'ambiente e la gerarchia di file fidati descritti in [inputs.json](inputs.json) sotto la directory privata LAB. Verificare che il wrapper QEMU trovi le proprie librerie. I percorsi di uscita sono nuovi, assoluti ed esterni al repository. Una pipeline serializza i guest. Riservare lo spazio per il disco di sistema, lo stato, gli snapshot e fino a tre membri. Eseguire fuori dalle finestre fisiche.

Per il client Samba verificare anche la [compatibilità delle librerie host](audit/README.md#riprodurre-il-client-del-banco) prima dei boot.

```sh
set -eu
umask 077
: "${LAB:?directory privata degli artefatti out}"
PY="$LAB/smb-191-server/env/bin/python"
OUT=$(mktemp -d)
"$PY" -B qk.py probe --lab "$LAB" --out "$OUT/probe"
"$PY" -B qk.py pipeline --lab "$LAB" --out "$OUT/pair"
"$PY" -B qk.py pipeline --lab "$LAB" --out "$OUT/pair" --resume
```

La seconda riga con pipeline è la ripartenza facoltativa. Una replica completa richiede capture, input e digest coerenti con il codice e il piano originali. Se manca la cattura riparte da immagini pulite. Uno stato parzialmente scritto o incoerente viene rifiutato. Conservare la diagnosi e usare una nuova destinazione. Gli SHA della storia Git identificano l'origine. Il digest dei file Python eseguibili e quello del piano permettono anche il confronto fra checkout equivalenti. Per un replay senza artefatti del banco, dalla stessa directory basta `python3 -B report.py evidence`. Le due catture normalizzate sono compresse senza percorsi host. Le immagini, i dati temporanei e gli archivi integrali restano esterni a Git.

### Comandi separati

```sh
"$PY" -B qk.py capture --lab "$LAB" --scenario single --out "$OUT/raw"
"$PY" -B qk.py pack "$OUT/raw/capture.json" --out "$OUT/packed"
"$PY" -B qk.py validate "$OUT/packed/packet.json"
"$PY" -B qk.py replay "$OUT/packed/packet.json" --out "$OUT/model"
"$PY" -B qk.py compare "$OUT/pair/r1/packet.json" "$OUT/pair/r2/packet.json" --out "$OUT/comparison"
python3 -B -m unittest bridge.test_bridge calibration.test_protocol
```

`replay --costs` accetta un file JSON di costi interi in ns, per esempio `{"sector_ns":10000}`. La variazione riguarda solo il modello. `compare --unpaired` mostra le differenze senza richiedere repliche equivalenti. Ogni input usa il file .sha256 con lo stesso nome di base. Il profilo rapido copre Q0–Q2 e quello esteso aggiunge Q3. Per la suite completa, nella stessa destinazione contenente la coppia già creata,

```sh
for plan in single single-off raid0 raid5 raid1-full; do
    "$PY" -B qk.py once --lab "$LAB" --scenario "$plan" --out "$OUT/$plan"
done
"$PY" -B qk.py faults --lab "$LAB" --out "$OUT/faults"
"$PY" -B audit/legacy.py "$LAB" > "$OUT/legacy.json"
"$PY" -B audit/negative.py > "$OUT/synthetic.json"
"$PY" -B audit/negative.py "$OUT/pair/r1/packet.json" > "$OUT/negative.json"
"$PY" -B audit/external.py "$OUT/raid1-full/packet.json" > "$OUT/external.json"
python3 -B -m calibration catalog "$K6" > "$OUT/catalog.json"
"$PY" -B report.py "$OUT/reduced" --build-from "$OUT"
```

Le ultime verifiche richiedono anche l'archivio privato K6 e gli oggetti Git elencati in [audit](audit/README.md). Per rigenerare K6 seguire il [protocollo K6](../k6/README.md) nel suo checkout fissato, con la versione Python di riferimento. Per la pagina wiki eseguire `PYTHON=/percorso/venv-mkdocs/bin/python bash wiki.sh "$OUT/doc"`. La sorgente è la wiki tematica del ramo. Sono prodotti i siti online e offline in modalità rigorosa, senza pubblicare altri rami.

Per ogni finestra mista il processo del GET registra l'inizio del lettore e la ricezione della risposta corta. L'orchestratore racchiude una lettura di uptime del guest tra due tick monotoni host. L'intero intervallo host deve cadere nel GET e il campione guest deve risultare strettamente interno all'esecuzione del generatore NFS. Una prova ambigua viene esclusa. Questo verifica la sovrapposizione delle attività dei client alla risoluzione disponibile, senza convertire fra clock o attribuire i pacchetti ai dischi.

## Fonti e sostituzioni

| Artefatto | Fonte e verifica |
|---|---|
| Runner di sistema | [Profilo ufficiale](../../../buildroot/README.md), `sh buildroot/phase5/build-services.sh "$PWD/out/services" qemu` dalla radice per il profilo generico. Il profilo ts419 è riservato alla scheda. Buildroot 2025.02.20 e Linux 6.12.119. La build generica non ricrea da sola le immagini private r4. I sei runner in inputs.json identificano le funzioni riutilizzate. |
| Banco servizi | [Serie SMB ARM926](https://github.com/LoreXaI/Revival-OS/blob/389ded37b221669903200be7f369efce8482325c/docs/evidence/v1.91-rc1/smb-arm926-read.md). Stessa zImage, DTB sorgente, eseguibile QEMU, root r4 di servizio e client Samba per hash. La variante RAID0/5 aggiunge solo moduli guest secondo il registro r4. |
| Root, overlay e moduli | [Qualifica r4](../../../docs/evidence/v1.91-rc1/storage-r4.md) e registro privato `r4-root-md/README.md`. Base `63c71b61162674edbdd2c33089e4a590f93a24b4`, serie `1eb59911aa4d287e209b35806b97fbe26a30f2fe`, kit `f943d4f4e4c53744d8b52b9393ce97281b36f558`. Controlli del registro in ambiente di build isolato con `bash verify-kit.sh`, `python3 assemble.py B` e `bash guest-check.sh`. Le patch MD 0008/0009 della serie TS-419P+ riguardano il percorso r4. MD e RAID1 incorporati nel kernel ARM926, RAID0 e RAID456 modulari. Nessun modulo LCD caricato nel guest. |
| Identità | Impronte di zImage, Kconfig, root, DTB, dtc, wrapper, QEMU e client in inputs.json. Verifica prima e dopo, rilievo nel guest di CPU, RAM, driver, kernel, gestore MD, eseguibile Samba, libreria e configurazione effettiva. DTB con entropia nuova per ogni prova. Termica sostituita da fixture di readiness. Stato privato effimero. Nessuna equivalenza ABI dedotta dal numero di release. Non tutte le librerie dinamiche dell'host sono attestate. |
| Servizi e strumenti | Python pexpect per la console, smbclient nativo per PUT, smbprotocol e pyspnego per GET, backend NBD standard library, nessuna sonda nelle immagini. Scenari con seed e risposta corta. [Fixture e limiti](guest/README.md). |
| Aggiornamenti e pacchetti | Restano autonomi [SWUpdate](../../../buildroot/full-system/swupdate/README.md), [writer USB](../../../buildroot/full-system/test-usb-release-rescue-qemu.py), [manutenzione](../../../buildroot/full-system/direct-rootfs1/test-maintenance-qemu.py) e [app](../../../buildroot/full-system/apps/README.md) con `test-app-manager.py`. Il pregresso r4 include rollback su p1, p2 e GPT verificati, con chiavi di prova. Il ponte non ha ripetuto queste qualifiche. |
| Licenze | [Codice Revival](../../../LICENSE) e [avvisi](../../../THIRD_PARTY_NOTICES.md). Strumenti esterni con licenze proprie, tra cui Linux GPL-2.0, QEMU GPL-2.0 con componenti separati e Samba GPL-3.0 o successive. Riferirsi ai pacchetti e al legal-info della build esatta prima di redistribuire. Il dossier non incorpora binari o immagini. |

## Cosa passa tra gli ambienti

| Livello | ARM926 | Modello e destinatario fisico |
|---|---|---|
| CPU e tempo | VersatilePB emulata, ARM926EJ-S, una vCPU. Il clock host include il banco. [TCG icount](https://www.qemu.org/docs/master/devel/tcg-icount.html) non fornisce cicli Feroceon. qemu-arm in user mode verifica solo eseguibili | Kirkwood 88F6282. Costi di esempio separati per calendario IRQ e disco, nessuna somma fra clock |
| Memoria | 256 MiB nominali con estremi osservati, cache non forzata | 512 MiB nominali. Misurare disponibilità e pressione sulla scheda. Nessun raddoppio dei campioni |
| Rete | SMB3 cifrato dal PC verso 8139cp, NFSv3 TCP in locale nel guest | Richieste applicative e integrità. Nessun trasferimento dei descrittori a mv643xx_eth o delle IRQ virtuali |
| CESA | Backend software controllato, nessun accesso ai dispositivi del NAS | Il provider fisico richiede evidenza per messaggio, compreso il fallback. Nessuna previsione di velocità CESA |
| Storage | MD, check, ext4 e SCSI guest, richieste accettate al confine NBD | Modello del solo H0 7042, EDMA e Orion. Nessuna seconda replica o parità. H1 resta escluso |
| Avvio e gestione | init di prova, servizi espliciti, ammissione del lavoro overdue e osservatore MD | NOR, pannello, SMART, calendario completo e componenti reali richiedono verifiche distinte |

Il client NFS interno permette l'uso del mount ufficiale con identità locale e root squash. Si registrano tick del generatore e figli attesi, non la CPU totale NFS del kernel. La finestra mista apre prima il file SMB e rilascia il GET dopo l'avvio del client NFS. Questo dimostra concorrenza dei client, senza assumere simultaneità di pacchetti o di singole richieste al disco. La modalità limitata introduce una pausa fra blocchi, senza garantire 8 MiB/s effettivi. Per spostare il client sarebbe possibile collegare un secondo guest su segmento virtuale privato senza routing, con identità ammessa, RPC, mountd e nfsd raggiungibili. Il singolo inoltro TCP 445 corrente non basta. Servirebbe ripetere l'integrità e misurare il carico dell'altro generatore.

Una sonda di tracepoint richiederebbe una variante del kernel perché FTRACE è disabilitato. NBD preserva l'immagine e rileva operazioni per membro anche senza CONFIG_BLK_DEV_NBD nel guest. Un plugin TCG avrebbe introduzione e costi diversi senza fornire direttamente i legami fra richieste di servizio e journal. Per discriminare il limite, confrontare in futuro a parità di scenario un kernel diagnostico con eventi di blocco all'ingresso e all'uscita MD, misurando la perturbazione contro sonda spenta, split, merge e profondità prima del backend. Finché mancano questi dati il mapping logico resta fuori dominio.

## Consultazione tematica

[Consultare il ponte e le prove](../../../wiki/docs/testing/qk01.md). Per rigenerare gli allegati da questa directory eseguire `python3 -B audit/export_wiki.py "$OUT/estratto"` e confrontare con `diff -r ../../../wiki/docs/testing/evidence/qk01/v1 "$OUT/estratto"`. Il controllo della wiki apre gli allegati direttamente dagli HTML e valida inventario e digest. Le immagini del laboratorio e i grezzi privati [censiti per digest](audit/captures.sha256) servono solo per la verifica integrale della cattura o per nuovi avvii. Ogni nuova campagna riceve una versione separata.
