# Quanto costa Health nei campioni S7?

**Prima discriminante per la 1.91 sperimentale**. Nei due cicli idle di OPT-03 i
rami compatibili con le due sonde impegnano in media 344,504 ms residui,
la lettura delle policy 293,737 ms. In quattro casi su quattro i primi
169–170 ms sul processo principale precedono l'unica sospensione in stato 2.
Non conosciamo la syscall né la latenza del disco.

## Quali costi sono separabili?

| Famiglia candidata | Nascite | Residuo medio, ms |
|---|---:|---:|
| Lettura delle impostazioni | 46 | 293,737 |
| Di cui doppio controllo di p2 | 30 | 199,780 |
| Identificativi | 2 | 11,179 |
| Due processi principali compatibili con le sonde | 2 | 344,504 |

Il watchdog può attendere circa un secondo fuori CPU. Genitori e figli si
sovrappongono, perciò le loro durate non si sommano. Nel campione RX con maschera
704 il ricevitore era eseguibile durante 303,480 ms della lettura delle policy.
La prima sonda è troncata e la seconda manca. Nessuna causalità assegnata.
S7 registra nascite, cambi di contesto e uscite. Mancano argv e conferme di exec.
Il residuo esclude le softirq osservabili e il tick dove disponibile, con
possibili altre interruzioni e costo della strumentazione.

La maschera idle era 64 su DIAG v2, p1 N256. La continuità del codice è
verificata tra `dc4bdf7b` e `0e5b5064`. La H3 ordinaria `bfbc1f3f`
ha un [campione indipendente](sim09.md) del 5,745122% con dashboard chiusa.
Non sottrarre direttamente questi costi alla misura. Per la prova successiva
servono campioni naturali appaiati con lo stesso stato energetico, conteggio
delle sonde effettive e delta di CPU globale e dei contatori di Health.
La riduzione della CPU di un figlio non dimostra il beneficio di servizio.

## Come si riproduce?

Su `experimental/kirkwood-sim`, da `tools/kirkwood-sim`, eseguire
`python3 -IB opt04/replay.py --verify` e `python3 -B -m unittest opt04.test_replay`.
Servono gli oggetti Git dell'esperimento e della candidata. Il replay verifica
l'originale termico di OPT-03 prima della nuova riduzione. I test su p1 sono
separati nel ramo `experimental/opt-04`. Nessun parametro di produzione o
coefficiente del simulatore è stato modificato.

[Intervalli e sensibilità](evidence/opt-04/v1/extract.json) ·
[Manifesto](evidence/opt-04/v1/manifest.json) ·
[Impronte](evidence/opt-04/v1/SHA256SUMS.txt)
