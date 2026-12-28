# I buchi TCP coincidono con le pause del GET?

**In B2 il passaggio del frame della READ 42 è eccezionalmente lento. L'attribuzione al timeout rimane aperta.** Nella diversa acquisizione 94 si individua un episodio di recupero durante la READ 47, lontano dalla pausa massima sulla 30. Sono prove storiche su GE0 utili a distinguere lavoro aggiuntivo, esposizione al recupero e attesa percepita. Non autorizzano una modifica del driver né una soglia di SCHED-01.

## Cosa dicono i socket?

Il [campione storico](../../../wiki/docs/testing/evidence/eth06/live-92-v1/history.json) comprende 209 GET, 85 socket e 27 gruppi. Le sessioni da cinque GET forniscono un unico delta TCP. Il [riduttore](../qk01/eth06/peer92/history.py) conserva l'inventario già ammesso e verifica identità, copertura e contatori. Non richiede che ritrasmissioni TX e fuori ordine del ricevitore compaiano insieme. Resta la selezione delle campagne originali. Delle 85 connessioni, 42 riportano in totale 5.972 ritrasmissioni. Nessun delta è pari a uno. Più segmenti nello stesso delta possono provenire da eventi isolati o da una raffica.

| TCP_INFO PC osservabile | OOO positivo | OOO nullo |
|---|---:|---:|
| Ritrasmissione NAS presente | 34 | 0 |
| Ritrasmissione NAS assente | 0 | 43 |

Otto MEM03-AA hanno ritrasmissioni ma mancano OOO e RTO. Nei 77 restanti sono registrati quattro RTO. Solo cinque gruppi contengono entrambi gli stati, limitando la forza del confronto interno. Il rapporto fra i conteggi cambia drasticamente. B2 presenta 35 fuori ordine sul PC per 526 ritrasmissioni, mentre la sessione da 8 MiB A8 ne riporta 1.309 per 192. Il contatore OOO può crescere quando manca un originale e sopraggiungono dati successivi o quando l'originale arriva tardi. La concordanza binaria descrive il socket a posteriori. Non localizza l'origine del buco e non predice la pausa di una READ. Per ogni gruppo il replay conserva dose, denominatori e frequenze per MiB e per 10.000 segmenti originali disponibili. Nessuna classificazione FastRetrans viene imputata al singolo socket da contatori di sistema.

## Per quanto tempo è rimasta in sospeso la READ 42?

Nella [quaterna 92](../../../wiki/docs/testing/evidence/eth06/live-92-v1/physical.json), B2 è il GET da 49 MiB con QD1 effettiva e READ da 1 MiB. Il massimo intervallo fra consegne è 307,429 ms. La [proiezione dei frame sul clock PC](../qk01/eth06/f6_smb/physical92.py) lo suddivide in cinque intervalli.

| Tratto | ms |
|---|---:|
| Consegna precedente → submit | 0,153 |
| Submit → intestazione al proxy | 67,664 |
| Intestazione → fine del frame al proxy | 237,460 |
| Fine del frame → ricezione client | 1,769 |
| Ricezione → consegna | 0,383 |

Il tratto centrale copre il 77% dell'intervallo. Mediana 9,505 ms e secondo massimo 12,677 ms sulle 49 risposte. In B1, a parità di geometria e senza ritrasmissioni, il massimo di quel tratto è 11,130 ms. Il minimo dei crediti dopo le richieste è 8.176, con costo di 16 per READ e nessun submit bloccato. Ricezione, attese e inoltro del proxy possono contribuire insieme al tratto centrale. Il clock PC non marca l'uscita dal MAC del NAS.

In B2 due letture del socket a distanza di 6,922 s racchiudono 526 ritrasmissioni, 761.648 B pari a 526 MSS equivalenti, un timeout e un recupero. Il campo RTO ai bordi vale 210 ms. Gli **11 ms** di incremento di `tcpi_total_rto_time` misurano il recupero a partire dal timeout. Linux 6.12.119 registra `rto_stamp` in `net/ipv4/tcp_timer.c` e accumula in `tcp_input.c::tcp_update_rto_time`. Vedere anche `tcp.c::tcp_get_info` e `include/uapi/linux/tcp.h`. Il valore programmato durante la 42 è ignoto. I 237,460 ms sono compatibili con un'attesa di quella scala. Né la vicinanza a un multiplo del tick H3 da 10 ms né il valore a fine sessione datano il timeout. Il deposito B2 include i traguardi applicativi, i due bordi TCP e i controlli di copertura, senza cronologia dei singoli segmenti o timer. Non è possibile associare le 526 ritrasmissioni alla READ 42 o calcolarne la periodicità.

## Che cosa si vede prima del primo buco della 94?

Nella finestra ON della [tripletta 94](../../../wiki/docs/testing/evidence/eth06/physical-94-v1/igb.json), il [decoder pre-GRO](../qk01/eth06/peer92/receive94.py) conferma tre buchi contemporaneamente aperti nella READ 47. Le ampiezze sono 13.032, 13.032 e 17.376 B, pari a 9, 9 e 12 MSS. La somma corrisponde al delta NAS di 30 segmenti e 43.440 B. Il Ryzen emette il primo SACK 6,570 µs dopo il primo salto osservato. Sono presenti 13 SACK, nessun DSACK né sovrapposizione di payload. Il riempimento termina dopo 2,681 ms dal primo salto. Il ricevitore vede i byte che colmano il vuoto ma non identifica se siano originali tardivi o copie. I due intervalli fra salti, 567,446 e 1.150,813 µs, appartengono allo stesso episodio e non provano una periodicità.

Il tratto del frame cifrato da 640 a 704 KiB è anteriore a tutti e tre i buchi. La posizione è scelta a posteriori. Si confrontano i pacchetti che intersecano quel tratto con le altre 48 READ dello stesso GET. Il massimo su 100 µs include entrambi gli estremi. La durata descrive il primo e ultimo evento osservati nel tratto, senza correggere la frazione di segmento ai bordi.

| Segnale pre-GRO | READ 47 | Mediana altre | Altre con valore ≥ quello della READ 47 |
|---|---:|---:|---:|
| Picco di eventi in 100 µs | 15 | 16 | 48 |
| Intervallo massimo, µs | 182,652 | 181,837 | 9 |
| Durata, µs | 577,747 | 574,686 | 5 |

In questo punto non emerge una raffica ricevuta eccezionale. Un allarme basato sulla stessa durata o maggiore colpirebbe anche cinque controlli. La prova non copre il ritmo di emissione del NAS. Per riaprire l'attribuzione causale servirebbero sequenze e istanti di recupero del mittente contemporanei agli eventi del ricevitore e alle consegne della medesima sessione. Nessuna acquisizione aggiunta.

## Riproduzione

Da `tools/kirkwood-sim`, con i soli estratti pubblici e il [testimone anonimo](../../../wiki/docs/testing/evidence/sim07/v2/witness.json), eseguire

```sh
python3 -B -m sim07b.episodes
python3 -B -m unittest sim07b.test_episodes
```

Per rigenerare anche il testimone sono necessari gli archivi privati di ETH-06 in `$ARCHIVIO/eth-06/b`. Il percorso seguente controlla i manifesti e ripete la decodifica. Non scrive sul banco.

```sh
PYTHONPATH=qk01 python3 -B -m sim07b.episodes --extract "$ARCHIVIO/eth-06/b" |
  cmp - ../../wiki/docs/testing/evidence/sim07/v2/witness.json
```

Il testimone contiene solo impronte, conteggi e intervalli relativi. I pacchetti e le identità restano privati. I confronti sono diagnostici e non entrano nella taratura.
