# TCP-CREDIT-02 · Seconda lettura delle azioni esistenti

Da tools/kirkwood-sim, senza riaddestrare, usare come primo argomento la
cartella della precedente esecuzione di tcpcredit.model.learning. Il secondo
argomento facoltativo abilita la prova su due soli file temporanei eliminati
alla chiusura. Deve essere una directory privata locale su disco Linux.

```sh
python3 -B -m tcpcredit.review02.ablate "$L/learning1" "$L"
python3 -B -m unittest tcpcredit.review02.test_ablate
```

Sommario di ingresso c39adb09c744035b6bf54df97e9c7c5a766398ec1014cc39eb854b17e68e66cb
con impronte delle cinque tracce. Il criterio originale tutela completamento,
p99 del fondo, p99 e massimo del servizio sensibile, perdite e drenaggio.
I numeri contano confronti correlati fra profili sulle stesse famiglie.

| Regime | Regressioni su azioni oltre REF | Manuale | Soglia semplice | Albero potato |
|---|---:|---:|---:|---:|
| RX | 13/28 | 9/14 | 9/14 | 0/14 |
| TX per timer | 26/28 | 13/14 | 12/14 | 0/14 |
| Duplex per timer | 59/84 | 13/14 | 13/14 | 0/14 |

183 regressioni e 69 risultati entro i margini su 252 azioni alternative.
Nessun guadagno ammissibile, anche scegliendo retrospettivamente con
conoscenza perfetta del caso e azioni differenti nelle due fasi. Il controllo
permutato nei test rileva un guadagno possibile solo cambiando azione.
All'apertura RX migliora solo overload contro dieci regressioni e tre neutri.
La prima richiesta RX dà quattordici neutri. TX e duplex all'apertura e
prima richiesta peggiorano in tutti i casi. Limite circoscritto alle azioni
campionate, senza inferenza sullo spazio continuo.

Il manuale seleziona il profilo 64 KiB RX e/o 96 MiB/s TX al segnale di
concorrenza. La soglia richiede anche almeno 128 KiB in coda RX (incluso
fuori ordine) o in volo TX puro. Una differenza e un confronto per evento
con valori già disponibili, più il termine fuori ordine se necessario.
Nessuna scansione, nessuna divergenza fra fasi. Risparmia un veto in
sviluppo TX per timer, nessuno in riserva. L'albero a tre ingressi potenziali
(coda RX, progresso lettore e volo TX) si riduce a REF, senza campionamento
né decisione aggiuntiva. Costi strutturali, nessun prezzo in cicli ARM.

## Controllo positivo sul servizio

Linux host con due aperture dello stesso inode e un altro inode dai dati
identici. Due letture buffered da 512 KiB sfalsate di 256 KiB. POSIX_FADV_RANDOM
limita l'anticipo per isolare il riuso, POSIX_FADV_DONTNEED è locale ai
temporanei sincronizzati, mai alla cache globale. mincore su quattro gruppi
di 64 pagine da 4096 byte osserva prefisso, intersezione, coda e controllo
su inode distinto. Prima 0/0/0/0, dopo la prima lettura 64/64/0/0, dopo la
seconda 64/64/64/0. Contenuto verificato. Se isolated è falso la piattaforma
non ha isolato il contrasto. Il kernel condivide già la parte sovrapposta
residente. Le 256 pagine consegnate usano 192 posizioni distinte. Vietato
tradurre la residenza in conteggio di I/O, risparmio di rete o latenza H3.

Prima di chiedere limiti TCP, valutare al servizio se può evitare lavoro
anziché differirlo, ad esempio unire trasformazioni identiche ancora
pendenti sulla stessa versione e intervallo con autorizzazioni indipendenti.
Riaprire soltanto con duplicazione osservata oltre la cache Linux, contenuto
immutabile o invalidazione certa e guadagno al netto di copie e attese.
Non fondere risposte, posizioni, cifratura o controlli dei singoli client.
