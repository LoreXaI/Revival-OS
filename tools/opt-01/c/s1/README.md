# OPT-01 · Quale variante S1 passa alla verifica del servizio?

**1.91 LDMIA-U, a8ee03e, p1 2e6dee83.** Scelta per il confronto nel servizio
**S1-CTR**, sola modifica del ciclo in `format.h`. Il programma di laboratorio
non modifica la candidata. L’esito sul servizio e sul Feroceon resta aperto.

| Implementazione | Chiamate memcpy di 11 B | Solo preparazione, ms | tx_read A/B, ms | Testo ELF, byte |
|---|---:|---:|---:|---:|
| REF | 3.211.558 | 129,282 | 1766,583 / 1748,139 | 15592 |
| CTR | 441 | 9,210 | 1609,264 / 1604,910 | 15620 |
| REG | 441 | 7,584 | 1700,882 / 1602,314 | 15616 |
| U1 | 441 | 6,217 | 1619,086 / 1597,588 | 15672 |
| U4 | 441 | 4,804 | 1626,352 / 1611,415 | 15696 |
| U8 | 441 | 4,565 | 1619,969 / 1631,052 | 15728 |

**Condizioni.** QEMU user 10.2.1, ARM926, nice 19, GCC 13.3 Bootlin,
Nettle 3.10, CPU del processo in emulazione. Ogni dose usa 49 risposte
sintetiche da 1 MiB con 80 B di intestazione e un blocco per il tag.
Direct120 produce 9 lotti per risposta. Nel probe isolato ogni lotto ha
una chiamata al preparatore, al massimo 7.680 blocchi. Il conteggio
strumenta solo la preparazione con il linker, separatamente dalla mediana
dei sei passaggi in ordine alternato senza sonda. Il probe statico isola
il ciclo, il compilatore può assegnare diversamente i registri nella
libreria. La misura dinamica di tx_read usa il percorso OFFLINE_CHECKS
di tx.c con provider Nettle e lo stesso ordinamento, una sola coppia
andata/ritorno per variante. Esclude preparazione dei dati sintetici e
verifica, conservata a parte. Le durate del probe non sono sottraibili
da tx_read. Nessuna sessione SMB, nessun accesso al banco o misura CESA.

**Discriminante.** CTR riduce il tempo di tx_read dell’8,91% e dell’8,19%
in questa coppia. U8 vince sul solo riempimento. Nessuna alternativa supera
CTR in entrambi gli ordini in tx_read. Il numero di osservazioni e TCG non
permettono una classifica di cicli sul processore reale. Prima di scegliere
l’assembly servirebbe un vantaggio incrementale su silicio. Nel servizio
verificare la libreria caricata, S1 attivo, provider, READ e dose identiche,
integrità, costo worker e globale e continuità con carico concorrente.

**Controlli.** tx.so REF ricompilata identica alla p1. tx.so CTR coincide
con il prototipo di main in costi-armv5/v1. Le sei librerie espongono
gli stessi simboli versionati. Il banco esegue il codice della transazione
e non sostituisce la libreria in un servizio attivo. Ogni variante supera
i vettori pubblici, le 30 lunghezze e i casi di rifiuto, annullamento,
concorrenza, ripiego e azzeramento di tools/smb-s1/test.c. L’oracolo
lineare indipendente verifica i byte e il tag di ognuna delle 588 risposte.
Alle 2.304 combinazioni di layout storiche per variante si aggiungono
207 casi inclusi riporti a 8, 16 e 24 bit, fine a UINT32_MAX e gruppi
parziali. Per le tre routine ARM si controllano anche r4–r11 e zero
blocchi con puntatore nullo. Si assume la destinazione allineata a 4 B
del chiamante, da malloc + 32, e il limite vigente di 8 MiB + 80 B.
Il ciclo dipende da lunghezze e indici pubblici. Nessun cambiamento a
nonce, verifica, copia della risposta o gestione degli errori.

**Disassemblato.** In tx.so REF il salto a memcpy@plt a 0x2acc è nel
ciclo 0x2ab8–0x2af8. In CTR il salto a 0x2ac4 precede il ciclo
0x2ae8–0x2b18, con caricamento del puntatore da stack e LDM/STM dei
tre valori. In REG il ciclo a 0x2af8 rilegge una delle tre parole dallo
stack. Con -fno-inline le tre parole rimangono in r8, r7 e r9 ma il ciclo
chiama put_u32. U1/U4/U8 derivano dall’appendice rev03. Il nome fill è
confinato al laboratorio e locale nell’ELF. Prima di un eventuale uso
applicativo servirebbe il nome privato specifico S1.

## Riproduzione

Dalla cartella eseguire `python3 -B replay.py` per ricontrollare impronte,
quantità, ordine e riduzione. Il dataset include gli SHA degli artefatti,
i riepiloghi anonimizzati e le serie di CPU per richiesta in ns. I campi
di ciascuna riga tx sono indice, CPU tx, CPU verifica, operazioni CBC,
operazioni ECB, byte raccolti, byte azzerati. Il replay non riesegue ARM.

Per ripetere su ARM usare il checkout della candidata indicato nel
manifesto, l’immagine p1 locale corrispondente e una directory nuova.
Esportare CC, HEADERS e QEMU con i percorsi assoluti del compilatore
arm-linux-gcc, degli header di destinazione e di qemu-arm.
Con debugfs installato, eseguire il comando seguente dalla cartella del replay.

~~~sh
nice -n 19 bash reproduce.sh "$CHECKOUT" "$P1" "$NEW"
~~~

Lo script legge p1 senza mount e ricostruisce solo le librerie necessarie.
Con utente senza privilegi debugfs può segnalare il mancato ripristino
degli UID. Il confronto controlla i contenuti. La ricostruzione delle
durate è una nuova misura e non richiede tempi identici. Le immagini,
i binari compilati, i disassemblati completi e i grezzi privati restano
fuori dal pacchetto. Il ritorno consiste nell’uso di REF senza alcuna
variazione all’installazione.
