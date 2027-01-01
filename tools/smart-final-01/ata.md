# SMART lungo, contabilità per membro

`ata.py` riutilizza OPT-04 al commit `57502cc2`, i tracciati SMART-01, le
finestre di `unified.py` e la prima qualifica di SMART-FINAL-01. La nuova
[estrazione SAT16](ata-sat16.json) viene dal guest ARM926, con due eseguibili
7.4, file regolare e ioctl sintetici. Gli hash della console e degli ingressi
sono nella stessa estrazione. Il riscontro fisico H3 conserva i contatori
Health e CPU, senza convertirli in comandi ATA.

Dalla radice del worktree, senza guest o dispositivi, serve il commit OPT-04
disponibile localmente.

```sh
d=tools/smart-final-01
python3 -B "$d/ata_test.py"
python3 -B "$d/ata.py" > "$T/ata-report.json"
```

Per controllare anche la provenienza privata aggiungere `--guest "$G/run"`
alla seconda invocazione, indicando il run originario di `ata6`. Per una
nuova replica funzionale usare la ricetta guest della [guida](README.md)
con `CHECK_ATA=1` e CC ARM. Si confrontano i vettori e gli hash binari.
Una nuova console con orologi diversi non deve sostituire quella sigillata.

## Cosa è stato contato

Un CDB è un comando SAT16 emesso dal programma nel mock. D0 è il sottoinsieme
SMART READ DATA. Ogni esecuzione ha la propria guardia E5, compresa nel costo.
I due binari hanno emesso i medesimi byte e rc in dieci casi. Nessun comando
viene inoltrato a un disco.

| Operazione nella fixture | CDB | D0 |
|---|---:|---:|
| Sola alimentazione o veto standby prima di avviare | 1 | 0 |
| Stato ordinario, condiviso o terminale | 5 | 1 |
| Acquisizione Health completa | 7 | 1 |
| Log standard vuoto o con esito | 4 | 1 |
| Avvio del test esteso, incluso D4 | 4 | 1 |

La fixture non dichiara General Purpose Logging. La richiesta
`-l xselftest,selftest` ricade sul log standard **nella stessa esecuzione**.
Il caso separato `-l selftest` è un controllo. Sommarlo automaticamente
raddoppierebbe il costo del log. Directory GP, dimensioni del log esteso,
seconda invocazione dopo un errore, dispositivi diversi e numero reale di
comandi al controller restano da accertare. Il checksum alterato storico
con uscita 4 ha fatto già tre CDB incluso un D0. Un'acquisizione scartata può
quindi aver eseguito lavoro. I contatori di tentativi, letture riuscite,
risvegli e tick dei processi misurano fatti distinti.

Con entrambi i dischi già attivi, ogni verifica di ammissione costa due
sonde energia e due controlli di stato, 12/2. Occorrono un passaggio prima e
uno dopo l'attesa di quiete. Sul solo membro scelto seguono log iniziale,
stato e avvio per 13/3. Al termine occorrono stato nuovo e log verificato per
9/2. La parte fissa modellata per la qualificazione del singolo ruolo vale
quindi 46/9. Dei 9 D0 due riguardano il secondo disco **durante l'ammissione**.
Se è già in standby la partenza viene rinviata. Il costo dei rinvii effettivi
non è determinato dalla durata nominale del test. Una prova parziale 1/2
preesistente non richiede di ripetere il ciclo del primo membro.

## Confronti riproducibili

La tabella `one_role` calcola per fase e poi riduce. Usa la stessa lettura
iniziale già valida del modello storico, istanti interi da 1 a 1799 s,
manutentore ogni 300 s per primo nelle coincidenze, pubblicazioni Health
ogni 30, 32 o 33 s e due sonde passive per pubblicazione. Il pari rimane
in standby durante il test. Il lettore assume PM host attivo, nessuna
altra I/O, nessuna acquisizione schedulata ulteriore, nessun errore di
trasporto, 33 °C e risposte istantanee. Partenza al secondo zero e ultima
conferma a 1800 s sono contabilizzate separatamente. Sono esclusi il
monitoraggio precedente alla partenza, il costo di eventuali altri job,
attese, cron concorrente e transizioni dopo la conferma. La tabella di
1.800 s pubblicata in precedenza termina invece con un sesto controllo
**ancora in esecuzione**. Non va sommata alla parte fissa.

`skipN` omette N tick amministrativi da 600 s. `stopN` omette N pubblicazioni
Health dalla prima a partire da 600 s. `bothN` omette tre tick amministrativi
e N pubblicazioni. Un'emissione già iniziata ma non consegnata richiede una
traccia separata. Il contatore di secondi oltre 75 s riguarda la pubblicazione,
quello oltre 300 s il dato termico. Nessuno dei due misura i giri della ventola.

A 30 s, in assenza di perdite, REF richiede 189–191 CDB e 14 D0, A+B 231–233
e 20, CORE 216–218 e 17. CORE evita tre interrogazioni rispetto ad A+B,
ma usa tre D0 in più rispetto a REF. La motivazione è la continuità
termica. Due pubblicazioni consecutive perse superano già il limite di
75 s per 14, 20 o 23 secondi alle tre cadenze, senza superare i 300 s.
Tre tick amministrativi persi da soli mantengono il rinnovo nel modello.
Questi esiti non consentono di allentare la risposta protettiva alla
perdita dell'osservatore.

`cdb` e `d0` presuppongono che l'ultimo campione sia inammissibile al riuso
al secondo 1800, ad esempio stato 240 o 241. I campi `eligible_edge_*`
modellano separatamente una conclusione subito dopo un campione ancora
riutilizzabile 242–249. Può essere osservato ancora «in corso» a 1800 s,
poi confermato con stato e log a 2100 s. L'ulteriore finestra include le
sonde dei due dischi e una lettura completa per ruolo attivo, con entrambi
i produttori ripresi e nessun nuovo guasto. A 30 s, perdendo tre tick
amministrativi, sono 247–249 CDB e 18 D0 invece di 220–222 e 17. Le fasi
sono ipotesi ordinate e non probabilità. Le permanenze reali in corso,
gli errori e i rinvii ulteriori non hanno questo limite.

## Riscontro del gestore durante la migrazione

[Sei avvii ARM926](ata-turn.json) con p2 sintetica persistente. Le righe
`TURN-PROBE` provano opzioni e ordine delle invocazioni sul trasporto
simulato. La pesatura SAT16 proviene dall'altro guest e non costituisce
una misura sul controller. Nel primo avvio, rd0 termina al primo controllo
dopo lo start. Sono 13 chiamate, 46/9 nel modello. Nel quinto avvio rd1
passa per un controllo in corso anche durante la pausa prima del controllo
terminale. Sono 14 chiamate, 51/10. Nei quattro altri avvii il gestore ha
prodotto zero chiamate su questa fixture. Il totale 27 chiamate, 97/19
nel modello, copre solo il gestore e non va aggiunto alla matrice temporale.

Per verificare le ricevute private originali in aggiunta alle estrazioni
versionate, usare il comando seguente con `M` radice di mig8.

```sh
python3 -B "$d/ata.py" --guest "$G/run" --migration "$M" | sha256sum
```
