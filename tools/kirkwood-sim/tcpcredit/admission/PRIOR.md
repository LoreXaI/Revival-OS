# TCP-CREDIT-03 · Quale segnale precede un recupero TCP?

**Nessuno degli episodi fisici misura un preavviso utilizzabile per la prima
raffica di scarti RX del NAS.** Il caso meglio datato con buchi sul ricevitore
ha il NAS in TX. Il caso con il NAS in RX osserva una duplicazione. La differenza
conta per scegliere il modello di recupero.

Da `tools/kirkwood-sim`, con gli oggetti Git del simulatore e della candidata
disponibili localmente, eseguire il riduttore sugli estratti pubblici.

```sh
python3 -B -m tcpcredit.admission.prior > prior.json
python3 -B -m unittest sim07b.test_retrans sim07b.test_episodes tcpcredit.history.test_history
```

[prior.py](prior.py) fissa la revisione `bfe455c3`, eredita la fonte GE1
`9427f078` da TCP-CREDIT-01, controlla le tabelle SHA256 e conserva in
`sources` la provenienza di ogni ingresso. Le durate sono in ns salvo
suffisso diverso. La selezione resta retrospettiva. Nessuna taratura.

## RX del NAS · GE0, turno 85, finestra 7

Origine sul NAS al primo passaggio prima di GRO dei 376 B finali del
blocco 189. La distanza dall'ultimo ACK visibile è 59.744 B di sequenza.
Non misura i dati ancora in volo sul cavo.

| Evento | µs dal primo passaggio |
|---|---:|
| Fine del poll dell'originale | 50,935 |
| Fine del poll successivo | 170,690 |
| Ricomparsa degli stessi byte | 3.947,170 |
| Ingresso nel driver del primo ACK che copre il blocco | 3.992,275 |

La copia precede il riscontro di 45,105 µs, nello stesso poll. Il driver
potrebbe aver ricevuto un ACK suscitato proprio dalla copia. Il timer del
mittente e l'uscita sul cavo restano ignoti. Fra i 512 blocchi questo ritardo
è il maggiore. Nei 15 casi da almeno 1 ms il 97,45% del tempo cumulato
cade dopo il poll della coda.

La F2.5 su GE0 era limitata a 4 MiB/s, 32 MiB in RAM. Sui 3.376 poll
ne compaiono 1.547 con dati del flusso. Il lavoro massimo è 38/64.
Mediana, p99 e massimo fra marcatori sono 42,340, 211,035 e 284,270 µs,
inclusi IRQ e sonde. Non si può usare questa distribuzione per stimare
i poll a domanda libera, per ricostruire aperture del ring in altri boot
o come costo del core sulla p1 SMART-FINAL.

## TX del NAS · READ 47 e B2

Nel GET 94, sul Ryzen prima di GRO, il primo salto vale zero. I tre buchi
di 9, 9 e 12 MSS iniziano a 0, 567,446 e 1.718,259 µs. Il primo SACK è a
+6,570 µs. I riempimenti iniziano a 2.294,825, 2.308,135 e 2.489,907 µs.
L'ultimo termina a 2.681,479 µs. Il segmento terminale da 360 B era già
arrivato a 2.294,015 µs. Dopo di esso restano **387,464 µs**, inclusi
810 ns prima del primo riempimento. È attesa esposta in questa cattura,
senza attribuzione al tempo applicativo risparmiabile.

I tre buchi si sovrappongono. Nei 153 arrivi prima del primo riempimento il
ricevitore continua ad avanzare fuori ordine. Il margine di credito osservato
è almeno 1.600.376 B. Tutti i riempimenti hanno TSval successivo ai dati che
avevano superato il rispettivo buco. Questo favorisce una nuova emissione.
Rimangono ignoti punto di perdita, istante del riscontro sul NAS e decisione
TCP. Il picco nei 100 µs del prefisso raggiunge 15 eventi e viene eguagliato
o superato in tutte le altre 48 READ. Non discrimina il caso.

Nel GET B2 del turno 92, ai bordi TCP distanti 6,922 s, si contano 526 MSS
ripetuti, 35 fuori ordine sul PC, un RTO e zero DSACK. I 237,460 ms del
frame più lento al proxy riguardano la READ 42. Non localizzano l'RTO.
Nella griglia sintetica SIM-07C con scadenza 210 ms rimangono compatibili
sia un episodio con riscontro trattenuto sia ripartizioni su più episodi.
Una griglia assente indica esclusione già sui contatori. Le combinazioni
compatibili non sono probabilità.

## RX del NAS · i3 diretto GE1

DIAG v2, FULL da 256 MiB, due ordini, quattro dosi per capacità. Le righe
conservano contatori socket, host e interfaccia separati.

| Ring | Repliche socket | DSACK socket | Loss Probe dell'host mittente |
|---:|---:|---:|---:|
| 128 | 59 | 59 | 64 |
| 160 | 77 | 77 | 88 |
| 256 | 143 | 143 | 159 |

Nessun RTO, fuori ordine o deficit di segmenti osservato. FastRetrans e
LossProbeRecovery dell'host a zero. La differenza 311 − 279 non identifica
32 sonde con dati nuovi. Mancano associazione per socket e sequenze emesse.
Diciannove repliche cadono in dosi senza transizioni a finestra zero.
Il bordo del credito può essere raggiunto prima di tale annuncio.

Separatamente, nel primo RX128 storico ASYM si osservano 30 errori RX,
32 repliche e 2 DSACK. La lettura MAC cumulativa indica 26 eventi CRC,
4 errori MAC e zero overrun. Manca il bordo iniziale per i sottotipi e
manca l'associazione dei descrittori a sequenze e istanti TCP.

## Controprove e limite causale

Nel guest SIM-07C G lo scarto di un MSS e il ritardo dell'originale
producono entrambi una replica da 1.448 B. Solo nel secondo ritorna DSACK.
Un ACK trattenuto produce invece 376 B ripetuti senza scarto. In G5 tutte
le 15 copie terminano sul credito e precedono la finestra zero. Il caso
non determina la frequenza di questo comportamento sul NAS.

In MEM-03 quattro GET senza repliche hanno pause massime del consumatore
oltre due secondi. Nel guest MEM-04 con lettore intermittente il budget TX
fisso da 2 MiB riduce il lavoro del processo ma porta la coda finale
da 50,782 a 191,146 ms. Nel deficit sintetico con servizio 40 il ring 512
assorbe 32 turni senza scarti e perde 1.064 elementi in 256 turni.
Contare sempre il drenaggio e distinguere rallentamento e perdita.

In queste finestre manca una modifica di credito deliberata. Senza
l'istante della decisione e il primo ACK modificato non si possono datare
il primo effetto sul mittente, gli arrivi evitati o due raffiche RX causalmente
separate. I delta fisici restano ciascuno nel proprio orologio. I ritardi
fissi e l'ACK accumulato di 02B restano controlli di sensibilità.
