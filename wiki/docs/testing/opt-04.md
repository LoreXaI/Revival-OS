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

## La coda vuota implica inattività?

No. In tre osservazioni su H3 ordinaria 1.91 con p1 `bfbc1f3f`, il ruolo 0
eseguiva l'autotest esteso mentre il ruolo 1 risultava in standby. I contatori
del block layer sono rimasti fermi. Un servizio che pianifica lavoro sul
disco deve considerare anche l'attività interna.

Il modello `tools/kirkwood-sim/opt04/sched.py` conserva separatamente i segnali
di I/O host, manutenzione MD e attività interna. Distingue inoltre standby,
quiete osservata e stato incerto. Mantiene i segnali concomitanti e non
concede accessi al disco. La durata della sovrapposizione resta ignota.
Nessuna nuova interrogazione periodica.

Le 38 sonde consumano 717 tick su 615 s fra pubblicazioni Health a 100 Hz,
pari a 188,68 ms CPU per sonda in media e all'1,17% di un core. Health nel
complesso conta 2.152 tick inclusi quei 717. Fra i bordi di sistema passano
614,13 s. Le due basi temporali restano distinte. I tentativi SMART di Health
sono zero, il manutentore ha contabilità separata. Il risparmio netto di una
sonda sostitutiva è ancora da misurare.

Per riprodurre usare `python3 -B -m opt04.sched` da `tools/kirkwood-sim`
con l'oggetto Git `57502cc2` disponibile. In alternativa passare con
`--input` l'estratto pubblico `long.json` di OPT-04 della stessa revisione.
Per i controlli eseguire `python3 -B -m unittest opt04.test_sched opt04.test_replay`.

[Replay del turno](evidence/opt-04/smart-v1/sched-sim.json) ·
[Manifesto SMART](evidence/opt-04/smart-v1/manifest.json) ·
[Impronte SMART](evidence/opt-04/smart-v1/SHA256SUMS.txt)

## Quanto resta da risparmiare in SMART-FINAL-01?

Nel guest ARM926 su p1 CORE `8ca95588`, la lettura SMART completa a profilo già appreso richiede 30 ms CPU contro 120 ms con il solo database incorporato. Due ordini contrapposti, 8 processi per gruppo, risposte SAT sintetiche identiche. Le righe di costo contengono numero di acquisizioni, tick CPU a 100 Hz, nascite di task globali e tempo trascorso in ms. La sonda E5 semplice resta fuori dalla cache. Il beneficio sul Feroceon è da misurare.

Il replay distingue quiete host, standby, attività interna, RAID e incertezza anche a ruoli invertiti. La finestra modellata di 1800 s a passo 30 s include le sonde passive. REF totalizza 150 comandi, A+B 192 e C con riuso entro 120 s 177, di cui 9 SMART READ DATA. C conserva il rinnovo Health a 210 s e la scadenza termica a 300 s. Una perdita prolungata dei tick lascia scadere la temperatura e richiede il ripiego. La riduzione a parità di copertura si valuta rispetto ad A+B. La traccia fisica del primo autotest con I/O host nullo rimane distinta da queste ipotesi.

Da `tools/kirkwood-sim` eseguire `python3 -B -m opt04.smart_final` e `python3 -B -m unittest opt04.test_smart_final opt04.test_sched opt04.test_replay`. Occorrono nella stessa banca oggetti Git le origini fissate nel riduttore, incluso il ramo sperimentale SMART-FINAL. Gli argomenti facoltativi `--console` e `--cpu-console` verificano le console private 2 e 6 contro le estrazioni versionate. La misura di CPU riguarda solo la chiamata completa a caldo. Le osservazioni all'avvio o al termine del test, le finestre amministrative e la dashboard non entrano nella proiezione.

[Replay e provenienza](evidence/opt-04/final-v1/replay.json) · [Manifesto](evidence/opt-04/final-v1/manifest.json) · [Impronte](evidence/opt-04/final-v1/SHA256SUMS.txt)
