# RAID1-OPT-02 · Quale margine rimane a pari velocità?

**TS-419P+, 96, Linux 6.12.119.** Nel check isolato il costo globale
scende da 14,076 a 12,852 ms/MiB fra LDMIA e LDMIA-U. La finestra U-02
copre 3.783,0625 MiB in 49,40 s, con nove campioni su nove. A 32 MiB/s
il margine sarebbe **3,92 punti CPU** a costi specifici costanti.
Manca una prova a velocità effettiva pareggiata. Sono esclusi U parziale
da 5,95 s e il primo tentativo R-U. La scelta per l’integrazione
sperimentale è LDMIA-U con ripiego LDMIA. R rimane un confronto storico.

Profilo offline facoltativo per l’integrazione 1.91. Metodo 1.1 di main
`9b23c442`, simulatore `295f13f24b0ab5d30ae929c0906ff4b455eb888c`.
Il profilo usa gli allegati opt02-v2, senza import nei replay storici,
selettori del firmware o modifiche ai coefficienti precedenti. Per tornare
ai profili precedenti basta usare i loro comandi invariati.

## Misure e unità

Una finestra fisica isolata ammessa per variante, otto intervalli contigui
per finestra. Questi 40 intervalli condividono la storia dei rispettivi avvii.
La dose logica deriva dalle posizioni di avanzamento in KiB. I contatori di
lettura comprendono entrambi i membri. Le medie si ricavano dai totali.

| Variante | MiB/s logici | CPU globale ms/MiB | KiB/lettura | Letture/MiB | IRQ storage/MiB |
|---|---:|---:|---:|---:|---:|
| REF | 34,77 | 28,766 | 129,41 | 15,825 | 15,818 |
| LDMIA | 71,02 | 14,076 | 272,48 | 7,518 | 7,457 |
| LDMIA-U | 76,58 | 12,852 | 217,04 | 9,432 | 9,327 |
| LDMIA-R | 71,18 | 14,050 | 282,03 | 7,266 | 7,201 |
| LDMIA-R-U | 79,47 | 12,180 | 202,56 | 10,105 | 10,026 |

Tempo CPU in tick da 10 ms esclusi idle e iowait. La quantizzazione fra
clock e bordi consente valori grezzi appena oltre 100% (REF 100,02%).
Il tempo pesato per membro diviso per la durata dà la profondità media.
I settori fisici da 512 B determinano il traffico. Il gruppo IRQ storage
non identifica le singole notifiche del 7042. Le differenze di zona,
precedenti operazioni e ritmo di emissione impediscono un’attribuzione
causale al confronto, a R o alle allocazioni. Il costo di memoria aggiuntivo
di U per questa geometria è fino a 8 MiB per array oltre ai metadati.
Le dimensioni sono medie per intervallo. La distribuzione delle singole
richieste e il costo isolato di allocazione non sono osservati.

## Proiezioni condizionali

`report.json` mantiene separati i dati fisici, la prova RAM1 e i calcoli
a 8, 16, 24 e 32 MiB/s. CPU percentuale ipotetica = ms/MiB × MiB/s / 10.
Si considerano velocità sostenibili dal modello per tutte le varianti con
payload di 128 B e overhead di 24 B. A 32 MiB/s la stima REF → LDMIA è
47,01 punti, REF → LDMIA-U 50,92, LDMIA → R 0,08 e R → R-U 5,98. Sono margini lordi potenziali.
Per stimare il lavoro realmente restituito alle applicazioni occorrono
prove miste alla stessa velocità effettiva, p95, massimo e dose concorrente.

Le sensibilità abbinano il minimo di una finestra al massimo dell’altra
e viceversa. A 32 MiB/s il margine LDMIA → LDMIA-U va da −9,77 a +20,96
punti, quello R → R-U da −8,33 a +19,06 punti.
Sono estremi descrittivi senza significato di intervallo di confidenza.
L’estrapolazione di un singolo intervallo può superare la capacità del core.
I criteri di qualifica e le selezioni precedenti restano invariati.

RAM1 misura il tempo di processo per il confronto in RAM, mediana di
tutti i campioni per metodo e dimensione complessiva delle due sorgenti,
4 MiB logici per campione. Per LDMIA i costi a 8, 128 e 2048 KiB sono
0,629, 1,637 e 4,566 ms/MiB. Il costo del confronto è già incluso nel
tempo globale. I due costi non vanno sommati.

Il ponte 6282 e il 7042 negoziano Gen1 ×1, MPS 128 B e MRRS 512 B.
I due membri trasferiscono verso l’host sulla stessa lane. La banda
decodificata è 250 MB/s per verso. Per payload 128 B e 20, 24 o 28 B
di overhead il tetto logico ideale è 103,10, 100,39 o 97,81 MiB/s.
La dimensione effettiva dei pacchetti è ignota. Una richiesta da 202,56 KiB
implica molte transazioni PCIe. Questi limiti non provano saturazione.
Il guest ARM926 con SCSI emulato qualifica la semantica. Il suo tempo
non calibra né Feroceon né SATA-MV, DMA, NCQ o traffico concorrente.

## Replay senza accesso al banco

Eseguire da questa directory con Python 3.10+ e sola libreria standard.

```sh
E=../../../wiki/docs/testing/evidence/mem04c-pcie/opt02-v2
(cd "$E" && sha256sum -c SHA256SUMS.txt)
python3 -B opt02.py | cmp - "$E/report.json"
python3 -B -m unittest -v test_opt02
```

`data.json` contiene le serie compatte, i nomi e gli SHA-256 dei cinque
estratti di A, la riduzione del file RAM1 e le capacità PCIe. A conserva i grezzi. Quattro estratti sono già in RAID1-OPT-02
`bae1082` (v2, v3 e v5). U-02 proviene dalla riduzione ammessa di A. Per rigenerare il dataset, impostare A_DIR alla
directory dei cinque JSON ammessi e SIM_ROOT alla radice del worktree
kirkwood-sim indicato sopra con il profilo PCIe locale di C
(`mem04c-pcie/v1/pcie.json`, SHA-256 fissato in `extract.py`).

```sh
python3 -B extract.py "$A_DIR" "$SIM_ROOT/wiki/docs/testing/evidence" | cmp - "$E/data.json"
python3 -B crosscheck.py "$A_DIR" "$SIM_ROOT"
```

Il controllo opzionale confronta sei tetti con `mem04c.pcie` e 180 valori
con le riduzioni di A. Nessuna lettura di dispositivi e nessun nuovo avvio.
