# Quando la seconda copia fa finire prima la lettura?

**DIAG-V3, ricerca offline per RAID1-READ-01/02.** Su 264 MiB sintetici,
due copie da 80 MiB/s con anticipo effettivo di 8 MiB e regioni di 4 MiB
risparmiano 949 ms. Se la seconda copia rende 40 MiB/s si perdono invece
288 ms, anche con più tempo di trasferimento simultaneo. Nessun dato del
NAS, nessuna taratura sul guest, nessuna decisione di installazione.

Dalla directory tools/kirkwood-sim si ricalcola l'[estratto](../../../../wiki/docs/testing/evidence/diag-v3/v2/hdd.json)
con la libreria standard Python e gli ingressi locali del simulatore.

```sh
python3 -B -m unittest diagv3.hdd.test_hdd raid1read.mech.test_model
python3 -B -m diagv3.hdd --verify ../../wiki/docs/testing/evidence/diag-v3/v2/hdd.json
```

Senza opzioni si ottiene il JSON canonico. Il replay riusa
[la stessa meccanica](../../raid1read/mech/README.md), con costi CPU mid,
un IRQ ipotetico per comando, due FIFO, un bus comune e consumo ordinato.
Il profilo single legge solo dal primo disco. È un riferimento controllato.
Il selettore Linux nativo può già scegliere entrambi i membri. Ogni coppia
cambia solo la politica. I comandi sono allineati e interi perché
[RR-LBA](../../raid1read/md/RR-LBA.patch) decide dal primo settore senza
spezzare il bio. Le finestre sono credito effettivo del modello. Un tetto
BDI da solo non prova quel credito. Nessuna equivalenza fra comando fisico,
read del processo e RPC. Anche stop16_cmd64 cambia il comando simulato.

## Come si calcola il pareggio?

Per il solo prefisso consumato si uniscono gli intervalli semiaperti su
ciascun membro, poi si misura la loro intersezione I. Si riportano entrambi
i denominatori, unione e intera consegna. Per issue l'intervallo inizia
all'invio in FIFO software, per tags all'avvio dispositivo, entrambi
terminano al completamento CPU. Per data si usa solo il tratto finale
della lettura meccanica dei byte richiesti. Sono esclusi preparazione,
posizionamento, scorrimento dei salti in cache, secondo lettore e comandi
mai consumati. Non si aggiunge di nuovo il costo DMA.

Con D somma dei tempi dati sui due membri e U tempo senza alcun dato
utile in lettura, la durata è D + U − I. Single ha I nullo. A parità
di dose RR anticipa la consegna se I supera la variazione di D + U
(break_even_ns). La differenza è saved_ns. Un pareggio negativo significa
che si riducono già altri tempi. È un bilancio a posteriori. La prova
predittiva nel modello consiste nel variare a priori il costo per salto
conservando tutti gli altri ingressi e cercare il cambio di segno.

| Ipotesi | I in ms | Pareggio in ms | Risparmio in ms |
| --- | ---: | ---: | ---: |
| 80/80, finestra 8 MiB | 976,21 | 27,45 | 948,76 |
| 80/40, stessa finestra | 1625,36 | 1913,68 | −288,32 |
| 80/80, finestra 128 KiB | 0 | 642,11 | −642,11 |

Nel caso centrale 50 ms complessivi di seek e rotazione per salto
lasciano 45,32 ms di vantaggio sul file, 52 ms danno 18,68 ms di perdita.
Intervallo fra due prove ipotetiche, nessuna interpolazione o soglia HDD
universale. I punti 52 e 60 estendono la griglia iniziale dopo avere
osservato il margine residuo a 50 ms. Invertire le velocità cambia anche
il riferimento single. Per il confronto col disco più veloce usare la
riga 80/40. Il primo accesso di ciascun disco parte in posizione.

## Quali osservazioni possono smentire il beneficio?

* Con alternanza ideale sequenziale, una finestra troppo corta o un lettore
  già saturo possono annullare il vantaggio. In alias gli extent da 4 MiB
  separati da altri 4 MiB insistono sul primo membro. In skip i salti restano,
  il modello paga il percorso attraverso la cache invece del costo fisso.
  jumps conta salti LBA del prefisso utile per membro. seek comprende anche
  drenaggio e concorrente. Nessuno dei due conta movimenti reali della testina.
* last_useful_done_ns è l'ultimo completamento necessario, end_ns l'ultima
  consegna. ready_out_of_order_KiB somma dati pronti prima di almeno un
  predecessore, max_prefix_delay_ns è la massima attesa di quel predecessore.
  Il primo MiB è separato dagli intervalli successivi p50, p95, p99 e massimo
  in tail_ns. In pause_second il massimo sale a 201,16 ms malgrado p99 di
  12,74 ms. Dopo stop1 entrambi i dischi hanno letto, ma I è zero. Verificare
  anche lavoro eccedente e drenaggio dopo 1 e 16 MiB.
* Il secondo lettore del modello invia 16 richieste da 4 KiB al membro zero.
  Con rango superiore p95 e p99 coincidono col massimo. A 8 MiB il massimo
  scende da 132,00 a 70,79 ms, peggiore dei 22,71 ms di single a 1 MiB.
  Confrontare anche il migliore profilo nativo. Una sonda intermittente
  non qualifica un secondo client NFS.

## Come leggere eventuali dati di A e B?

Applicare prima i criteri di A, conservando A/A, andata e ritorno, zone,
freddo, dose, integrità, servizio N256, secondo lettore e arresti. Solo su
dosi già ammesse usare `diagv3.hdd.native.from_dose(dose)` sul risultato
di reduce.py di A, oppure `totals` per dati minimali. Servono impronta
della dose, byte consegnati, durata, CPU occupata globale in ms/MiB,
delta cumulati di letture e settori da 512 B dei due membri a drenaggio.
I padri e MD restano controlli distinti. Se esistono solo campioni
cumulativi al secondo conservare i bordi verificati, con la loro incertezza.
Non ricostruire conteggi interi da tassi arrotondati. La CPU simulata include
il drenaggio e costi ipotetici, la CPU osservata segue l'inviluppo di A.
Il risultato normalizzato è descrittivo, senza scelta o ordinamento.

Anche a conteggi, durata e CPU uguali sono possibili intervalli pendenti
disgiunti o sovrapposti. Il test mostra entrambi i casi. Mancano identità,
indirizzo, inizio e completamento per singola richiesta, su clock comune,
con attribuzione al prefisso consumato. Anche con tali eventi si potrebbe
stimare la simultaneità pendente e l'ordine dei completamenti. Resterebbero
ignoti riordino firmware, effettiva lettura dei piatti e seek. Nessuna
ipotesi sui salti si conferma dai cumulati.

A parità di anticipo, guadagno assente o invertito nei due ordini oltre
le soglie A/A e d'incertezza smentisce il beneficio previsto nel profilo
provato. Regressioni su CPU, pause, secondo lettore o spreco possono
escludere una scelta anche con vantaggio di banda. Dati insufficienti
lasciano aperta la domanda. Le sole dosi native non verificano RR.
Nessuna nuova acquisizione richiesta.
