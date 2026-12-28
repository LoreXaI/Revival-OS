# MEM-04B · La RAM di trasmissione lascia tempo agli altri?

**Sul core ARM926 virtuale il risparmio di chiamate è ripetibile. Il guadagno per gli altri servizi resta sotto i criteri oppure non si replica.** Conservare l'autotuning. [Decisione e dati](../../../wiki/docs/testing/mem04b.md) · [Piano iniziale](PLAN.md) · [MEM-04](../mem04/README.md). Metodo Revival 1.1, main 6e61704 verificato sul remoto, base simulatore 4470af4. Solo laboratorio offline del 28 dicembre 2026.

## Dove si misura il lavoro?

- [Samba reale con concorrente di verifica](smb.md), [HTTP statico e chiusura del flusso](web.md), [ACK nella prima chiamata](ack.md) documentano i rispettivi ingressi, controlli, esiti e avvii. Le controprove restano distinguibili anche quando impiegano lo stesso codice.
- [COPY](COPY.md), [MIRROR](MIRROR.md) e [CONFIRM](CONFIRM.md) aggiungono un secondo processo sul mittente STEP. I 4 MiB utili sintetici hanno 136 B di intestazione per messaggio. Il confronto usa come lavoro concorrente 24 MiB letti da un file in memoria, scritti su un altro e riletti con verifica integrale, a blocchi da 64 KiB. I due oggetti da 8 MiB sono già residenti. Il figlio non possiede il socket durante la prova. Un tubo lo libera alla partenza del trasferimento. I blocchi conclusi entro 250 ms misurano il progresso comune. La verifica di sensibilità a 350 ms si interpreta entro la sovrapposizione solo quando il drenaggio supera quel tempo.
- [INTERACTIVE](INTERACTIVE.md) e [RELAX](RELAX.md) usano due processi per guest e due connessioni distinte sulla stessa porta Ethernet. Il solo produttore principale cambia SO_SNDBUF. Il client HTTP invia il primo GET alla prima scadenza dopo il primo dato del trasferimento principale. Un GET alla volta. Il ritardo include il tempo che il client impiega per poter inviare, il percorso, la risposta e il confronto. Il campo network_ms parte dall'inizio della send del client e comprende anche il lavoro dei due endpoint. Non è una misura del solo transito. backlog conta scadenze già superate di un periodo al momento dell'invio. I p95 delle componenti non si sommano. Le ripetizioni sulla stessa connessione non sono repliche indipendenti.
- [GATE](PLAN.md) e [EDGE](EDGE.md) confrontano il primo ritorno con un modello che usa gli input del piano. In parallelo la sonda [ACK](ack.md) registra l'ordine interno e consente una ricostruzione condizionata. Sono esperimenti separati, con o senza kernel diagnostico.

Nel [rapporto](../../../wiki/docs/testing/evidence/mem04b/v1/report.json) conserviamo l'ordine delle finestre. Per ogni coppia centrale il delta percentuale è 100 × (B/A − 1). Riportiamo la mediana dei delta entro lotto. Controlli esterni e riscaldamenti restano fuori. A mantiene il buffer automatico, B blocca la crescita a 2 MiB effettivi. Stesso massimo consentito per il confronto. Le prove specifiche di ammissione usano i budget indicati in byte. Il campo pause_ms nel contratto QK trasporta l'indice della configurazione e non la pausa effettiva.

In CONFIRM il minor tempo di processo del mittente è 6,08 ms con lettore intermittente e 7,47 ms con lettore pronto. Per capire l'ordine di grandezza, gross_pct divide questo risparmio per la durata totale di A dentro ciascuna coppia. Risultano 1,04% e 1,18% in mediana. Un effetto diverso sarebbe possibile se cambiasse il lavoro di altre componenti. Il rapporto non somma processi e tick del guest. I tick occupati comprendono IRQ e softirq una volta, fino al completamento congiunto. Un ritorno da poll non equivale a una commutazione di contesto. Un risparmio di tempo del singolo processo può lasciare byte da trasmettere o lavoro al kernel. Il timer a 100 Hz e il costo dell'emulazione limitano le conclusioni.

## Come prevediamo il primo ritorno?

Per un socket nuovo con 10 MSS iniziali, due teste RTX e j gruppi pendenti, riprendere la mappa di MEM-04. Con M in byte e W iniziale, G = M × floor(W / (2 M)), X = 10 M + j G, Q = X + (2 + j) × 768. La guardia richiede Q meno il rilascio stimato strettamente inferiore al budget. La funzione gate.predict non legge il risultato del caso. Assume un ritorno per gruppi di cinque segmenti della prima finestra, valorizzati ciascuno 5 M + 768, se il tempo di copia al riesame precedente supera serializzazione, servizio ipotizzato e trattenimento. Le assunzioni specifiche del ponte a 100 Mbit/s restano quelle del piano. Il modello non sostituisce la ricostruzione interna delle scissioni successive né stima l'intera durata.

Il primo tentativo contava le due teste in volo tra le nuove allocazioni. Il sorgente e la controprova mostrano che gli split non incrementano process_backlog. Il codice definitivo considera come ultima opportunità di servizio 16 × floor((j − 1) / 16). A j=16 il controllo avviene **prima** di poter sfruttare quegli ACK. A j=17 il precedente controllo può averli elaborati. L'effetto osservabile richiede anche dati ancora da copiare e credito sufficiente. Un eventuale nuovo obiettivo di aggregazione viene ricostruito dal modello condizionato.

| Primo ritorno esatto | Statica | Sempre completo a ritorno libero, statica se trattenuto | Prima versione | Conteggio corretto |
| --- | ---: | ---: | ---: | ---: |
| GATE, sviluppo e confronto iniziale, 90 | 62 | 62 | 82 | 88 retrospettivi |
| EDGE, geometrie nuove, 66 | 41 | 53 | 54 | 62 |
| Di cui EDGE a 1.048.712 B, 24 | 13 | 19 | 22 | 22 |

GATE conserva nell'ultima coppia di geometrie riservate 32/36 per la prima versione. Gli 88/90 successivi usano già la correzione. In EDGE gli errori si concentrano a 1,2 ms, due di 1 B al margine e due di 16.712 e 9.512 B sui messaggi lunghi. L'errore del tempo di servizio e i cambiamenti di geometria restano plausibili. Non usare il campione esterno al rientro come predittore. La [sonda interna](ack.md) mostra quanto lavoro possa avanzare durante il rilascio del socket. Il controllo che congela l'obiettivo riproduce 23/30 casi, quello che mantiene l'addebito del payload confermato 29/30. In questo campione la variazione della geometria conta più spesso del solo credito di memoria. Le due modifiche operano sulle cronologie osservate e non identificano l'effetto di una patch su TCP.

## Replay senza rete né avvii

Da tools/kirkwood-sim nel ramo sperimentale, Python 3.11 o successivo. I percorsi di origine sono relativi al checkout. ARCHIVE_B indica il deposito privato della sola MEM-04B. La verifica pubblica rigenera il rapporto dagli estratti, controlla il manifesto, la configurazione e le impronte. Il secondo comando confronta anche le riduzioni dei grezzi. Nessuno dei due esegue QEMU.

```sh
python3 -B -m mem04b --verify
PYTHONPATH=qk01 python3 -B -m mem04b --archive "$ARCHIVE_B"
python3 -B -m unittest mem04b.test_paired mem04b.ack_test mem04b.smb_tests mem04b.web_tests
```

Per una nuova acquisizione servono gli ingressi QK attestati, LAB come radice degli input, CC impostato sul compilatore ARM e DEST nuova radice privata. Per le coppie ordinarie sotto indicate usare un solo avvio per volta. Mantenere separate versioni e ordine. Una nuova esecuzione non riproduce necessariamente i tempi. Le due prime serie di copia avevano altri lavori sull'host, CONFIRM era isolata dalle altre acquisizioni. Le CPU logiche di host selezionate nel laboratorio per queste sette serie erano 0,14,15. Non costituiscono un requisito del replay.

```sh
umask 077
export LAB CC DEST PYTHONPATH=qk01
taskset -c 0,14,15 python3 -B - <<'PY'
from pathlib import Path
import os
from mem04b import copy, gate, interactive
lab = Path(os.environ["LAB"]).resolve()
root = Path(os.environ["DEST"]).resolve()
root.mkdir(mode=0o700)
gate.acquire(lab, root/"gate")
gate.acquire(lab, root/"edge", edge=True)
for series in ("copy", "mirror", "confirm"):
    copy.acquire(lab, root/series, series)
interactive.acquire(lab, root/"interactive")
interactive.relax(lab, root/"relax")
PY
```

Il deposito privato conserva i log, gli eseguibili delle fixture e gli eventi disponibili al ponte. QK non acquisisce una PCAP integrale. I campioni di stato conservano i campi previsti dalle sonde di origine. I due trasferimenti pilota di dimensionamento e il tentativo di generazione interrotto prima della compilazione per ricorsione del generatore del piano non entrano nelle statistiche. Le immagini temporanee del guest non entrano in Git. Nessun aggiornamento del firmware, dei servizi, delle impostazioni permanenti o dei client. Nessun accesso fisico.
