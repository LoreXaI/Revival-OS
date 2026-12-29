# In quali momenti si allungano le letture?

R-ML-02, ARM926 UP Linux 6.12.119. **La fase del check cambia la posizione dei massimi.** Il tempo prima della presentazione a MD, il percorso del BIO e il ritardo dopo il risveglio contribuiscono in proporzioni diverse. Analisi retrospettiva su campioni già acquisiti, senza aggiornare le regole del [piano](../PLAN.md). I conteggi per lettura descrivono l'esposizione. L'unità indipendente rimane l'avvio.

## Come verificare

Da tools/r-ml-02 con Python 3.11 e pexpect, senza guest. Il programma richiama i controlli esistenti di evaluate.py, timeline.py e mixed/report.py. Le quattro sorgenti hanno lo stesso contenuto strutturato delle estrazioni dalle console private. La ricevuta include le impronte delle quattro sorgenti. I test fissano i controlli dell'archivio.

```sh
set -eu
E=../../wiki/docs/testing/evidence/r-ml-02/v1
python3 -B tails/inspect_tails.py "$E" | cmp - "$E/tails.json"
python3 -B -m unittest discover -s tails
```

Per ciascuna delle 116 fasi con lettore si sceglie la prima occorrenza del massimo, numerando le operazioni da 1. Il tempo di inizio è relativo alla richiesta di check, espresso in ms. Le classi da 100 ms includono l'estremo sinistro ed escludono il destro. Ogni lettura comprende pread e verifica dei byte. Gli intervalli fra letture sono separati. La mediana locale considera otto letture intere per lato oppure rimane assente. Gli intervalli delle prove intermittenti comprendono pause intenzionali fra raffiche, quindi queste mediane non identificano un recupero del servizio.

## La coda coincide con la fine del file?

Nel lettore lungo, le 1.024 richieste attraversano sedici volte il file. La tabella conta le letture oltre 5 ms divise per quelle iniziate nell'intervallo. Main comprende anche i controlli E e F su LDMIA. Le differenze di copertura vietano di trattare la tabella come un confronto appaiato. L'attivazione di gate08 non dimostra l'esecuzione di ogni ramo del regolatore.

| Lotto | 0–200 ms | 200–1.000 ms | 1.000–1.500 ms |
|---|---:|---:|---:|
| Main continuo | 39/2.019 | 0/13.101 | 30/5.360 |
| Repeat continuo | 29/1.716 | 0/10.763 | 35/3.905 |
| Phase, ritardo nominale 125 ms | 0/801 | 1/10.507 | 26/5.031 |
| Gate | 5/2.410 | 16/9.848 | 1/4.126 |

- Nei due lotti brevi 16/32 massimi cadono sulla prima richiesta. Nell'intermittente le raffiche 1, 4 e 7, programmate a 0, 1.125 e 2.250 ms dall'inizio del lettore, contengono tutti i 16 massimi e tutte le 31 letture oltre 5 ms. Le altre 640 letture non superano 1,923 ms.
- Su repeat, 11/16 massimi raggiungono 10 ms. Si trovano alle richieste 908–1.006, fra 1.170 e 1.283 ms dalla richiesta di check. L'intervallo precedente è di 16–24 µs. La seconda durata più alta resta sempre sotto 10 ms. In sei casi su undici le otto letture dopo la punta hanno mediana inferiore alle otto precedenti. Non emerge un recupero sistematico. Su main lungo solo 1/20 massimi raggiunge 10 ms. Resta aperto l'effetto dell'host.
- Ritardando il lettore, 14/16 massimi cadono ancora fra 1.000 e 1.400 ms dall'avvio MD, ora alle richieste 767–883. Con gate otto massimi cadono fra 200 e 250 ms e nessuno fra 1.100 e 1.400 ms. Una lettura raggiunge ancora 16,278 ms. Il profilo di esposizione spiega meglio la posizione della punta rispetto alla sola fine del file. Manca l'ora di riemissione MD nella serie di rendimento.

## Quale tratto può causare la pausa?

Quattro massimi brevi tracciati separatamente. Dalla richiesta applicativa fino a E14, dal submit MD al primo E15 di completamento software, poi risveglio E11, rientro E13 e fine verifica. Ci sono più E15 per singola lettura. Non si può attribuire il tratto centrale al dispositivo fisico. I tempi delle sonde non sostituiscono le serie libere.

| Variante | Prima del submit | Submit–endio | Endio–wake | Wake–ingresso | Fino a verifica | Totale ms |
|---|---:|---:|---:|---:|---:|---:|
| C4 B | 1,848 | 2,723 | 0,106 | 1,000 | 0,999 | 6,676 |
| C4 D | 0,132 | 6,247 | 0,017 | 0,189 | 1,052 | 7,637 |
| LDMIA B | 6,337 | 5,697 | 0,108 | 1,580 | 0,978 | 14,700 |
| LDMIA D | 0,182 | 2,871 | 0,015 | 1,701 | 0,799 | 5,568 |

Per LDMIA B, 4,200 dei 6,337 ms precedenti E14 intercorrono fra una deselezione eseguibile E12 e il rientro E13. Nessuno dei quattro massimi interseca una cessione. Nei due casi con finestra di drenaggio sovrapposta compare x=9. Le decisioni precedenti possono comunque aver cambiato la traiettoria.

## Quanto spiega la sincronizzazione delle scritture?

Nei [carichi misti](../mixed/README.md), il massimo dello scrittore è sull'operazione comprensiva di fsync in 28/32 casi diretti e 32/32 buffered ogni otto, 16/16 per ciascuna variante con fsync finale. Nel buffered con sola sincronizzazione finale tutti i lettori raggiungono 10 ms almeno una volta. In 14/16 casi il massimo del lettore termina certamente prima che l'ultima scrittura inizi. Margine minimo 26,780 ms. Nel diretto finale accade in 4/16 casi. Gli altri sono indeterminati rispetto a questo criterio.

Per il lettore, il limite superiore alla fine dell'operazione j è il termine del job meno la somma delle durate successive. Il limite inferiore è la somma delle durate fino a j inclusa. Per l'ultima operazione l'estremo finale è noto. L'avvio dell'ultima operazione dello scrittore si ottiene sottraendone la durata dal termine del suo job. Si usa il tempo comune di avvio e si lasciano liberi gli intervalli non misurati. Il margine esclude la sola sincronizzazione finale come spiegazione generale. Non esclude attività anticipata del journal o writeback.

## Che cosa potrebbe smentire questa interpretazione?

Controllare la prima emissione e le successive dopo una pausa del regolatore con la cronologia già disponibile nel codice diagnostico. Se i massimi avvengono prima della nuova emissione o a produttore ancora fermo, rivedere la spiegazione basata sulla ripresa. Per distinguere l'attesa del core dall'I/O conservare E12, E13, E14 ed E15 e l'intervallo fra letture. Solo a fronte di una concentrazione ripetibile dopo la ripartenza avrebbe senso confrontare una prima finestra ridotta a profondità già nativa, senza timer, nuove cessioni o cambi di persistenza. Un'eventuale riduzione della punta va controllata anche su pause secondarie, tempo totale e avanzamento MD. Nessuna autorizzazione operativa deriva da questo esame.
