# Trasferimento dei modelli sulla 96

[Esiti e limiti PHY-01](../../../wiki/docs/testing/phy01.md). Estensione offline della base 56830bc. Nessuna modifica alle previsioni, ai moduli sigillati, ai profili attivi o alla candidata. Python 3.11 o successivo, sola libreria standard. Eseguire dalla radice del simulatore.

```sh
python3 -B -m transfer96
python3 -B -m unittest transfer96.test_transfer
python3 -B -m transfer96 --archive "$LAB_RESULTS"
```

Solo l'ultimo comando richiede gli archivi privati. LAB_RESULTS indica la radice con eth-06, phy-01, mem03-close e sys-01. Le funzioni leggono solo prove già acquisite. Nessun programma privato viene eseguito. Per tornare al simulatore precedente basta usare i moduli originali. Non occorre ripristinare file o configurazioni.

## Come ricostruire i dati

- `transfer96.__main__.dataset()` indicizza le quattro finestre TCP, i tre GET ammessi del confronto e i tre GET OFF/ON/OFF. L'identità dei dieci record è il digest della coppia RAM o del manifesto della sessione SMB. In index.json il campo source rimanda alla tabella SOURCES, index parte da zero. Tutto il turno appartiene a un unico avvio e rimane escluso dal fit. Il quarto GET della comparativa conserva solo il veto nell'indice. I tentativi senza GET sono descritti in PHY-01.
- `transfer96.archive.extract(root)` rilegge i sigilli PHY-01 con i riduttori originari e confronta i risultati. Integra i ritorni GE0 di F1 e il controllo 83k, comprese le impronte delle quattro coppie. Per il PC considera solo i messaggi interamente fra le due fotografie dello stesso socket. Fasi prima, durante e dopo il GET sul clock del PC. La scomposizione ammette la ripetizione della stessa lunghezza. Se il numero di segmenti originali non chiude, non si propongono soluzioni. Le 21 coppie storiche con proxy sono selezionate dalle impronte di tcp-replay. Comprendono diagnostiche e il caso 94 ON, senza indipendenza statistica.
- Il campo client.on.reads in extract.json contiene per ogni READ le distanze pre-GRO in ns, le eccezioni al MSS espresse come indice da zero, offset e lunghezza, e gli ACK dal precedente fino all'ultimo dato. Gli ACK riportano ns dal primo dato e byte dall'inizio della risposta. Il replay usa il decoder G12 e ricontrolla i risultati a soglia congelata di phy01.clock. Gli ingressi 94 sono già pubblicati in SIM-07C. Nessun indirizzo, payload o timestamp assoluto è necessario.
- `transfer96.__main__.report(extract)` ricalcola report.json. Il manifesto protegge gli ingressi pubblici e i moduli. Il commit del codice identifica anche le dipendenze indirette. L'estratto pubblico basta alla riduzione. Il confronto privato include le acquisizioni originali e l'ordine dei segmenti dei due GET strumentati.

## Quali leve si possono variare?

```python
from transfer96.models import first
from transfer96.receiver import simulate
from transfer96.service import isolated

print(first(1448, 65160, 65536, 48546, 736))
print(simulate(credit=96, ring=128, hold_ns=960000, ack_ns=20000))
print(isolated(1, worker_us=2000))
```

- **Ammissione**. MSS, max_window iniziale, dimensione richiesta, budget effettivo pari e addebito per testa in byte. Stessa geometria MEM-04, due suddivisioni, nessun rilascio durante la chiamata. La previsione dinamica guest rimane in tcp_replay. Un cambio di layout non autorizza il trasferimento dei tempi.
- **Ricevitore**. Sottoinsieme ordinato di G13, un ACK per poll, refill 16, 724 segmenti pieni, nessuna ritrasmissione modellata dopo la prima perdita. Credito in MSS, ring in descrittori. hold_ns fissa il primo istante di servizio dalla partenza del mittente, ack_ns separa fine servizio e disponibilità del riscontro. Il ritardo di ritorno rimane 10 µs dopo serializzazione. completion_ns è l'ultimo servizio dati. Il confronto in assenza delle due perturbazioni verifica 16 combinazioni del modello precedente. La scansione delle tracce reali include i gruppi di bordo per gli estremi di accumulo. La stima del periodo li esclude. Si omette la READ 47 del 94 dalle sole stime che richiedono sequenza contigua.
- **SMB**. Cap in MiB, costo aggiuntivo CPU o attesa per READ in µs. Simulazione QD1 da RAM, motore e stadi di SIM-07. I tempi CPU del worker sono una parte del carico. Non sommare la CPU globale o i costi di guardia. Il confronto a volume comune usa sim07c.progress. Le verifiche di durata e degli intervalli sono confrontate con il riduttore SIM-07 sulle quattro posizioni del turno 92.
- **IRQ**. forecast_irq usa solo ingressi storici. irq espone a parte residui e confronto con le osservazioni. Nessun ottimizzatore sceglie il profilo dopo aver letto l'esito. I parametri di sensibilità non rappresentano misure fisiche.
