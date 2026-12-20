# ML-02 · i tre crediti di C2

**Tenere C2 a 64/64/64 nel dominio provato.** Su 384 terne nessuna fissa batte il controllo sul training rispettando tutti i vincoli. L'albero risparmia lo 0,524% di CPU simulata sui cinque carichi nuovi e viola la durata massima della callback in validazione. Stop all'espansione. Nessun codice nel firmware.

## Quali leve funzionano

Nel [confronto per asse](results/axes.tsv) il solo TX raggiunge tutti i minimi ammissibili. Per ogni scenario si restringe a turno la griglia a un singolo asse variabile e si lasciano gli altri due a 64. RX o refill da soli danno sempre un massimo di 0% in questa metrica. Esistono numerosi pareggi. Su 69 terne ammissibili in tutti i nove scenari di training, 64/64/96 e 64/64/64 condividono il primo posto. La distanza minima da C2 decide la parità. L'analisi per asse è descrittiva e successiva al test congelato.

| Risparmio CPU medio rispetto al miglior fisso | Sviluppo, 9 | Validazione, 4 | Test, 5 |
|---|---:|---:|---:|
| C2 e miglior fisso | 0% | 0% | 0% |
| Migliore terna nota a posteriori per scenario | 0,403% | 0,545% | 0,524% |
| Albero su finestra precedente | 0,403% | escluso su NFS libero | 0,524% |
| Regola per callback | esclusa su TX sostenuto | 0% | 0,119% |
| Regola su 1 ms | 0% | 0% | 0% |

Il limite teorico vale per una terna costante per episodio. Le decisioni locali possono seguire sequenze esterne alla griglia statica. I valori sono medie di percentuali per episodio, senza pesare i byte tra scenari. Le medie parziali del [riepilogo](results/summary.tsv) vanno lette con le colonne invalid e n_equivalent. Su cinque prove finali r4 e C1 hanno tre violazioni ciascuna e pareggiano nelle altre due. Nessun aumento del throughput viene inferito dal risparmio CPU.

| Episodi con margine positivo | TX ottimo più vicino a 64 | Guadagno |
|---|---:|---:|
| Duplex | 96 | 0,625% |
| Check RAID | 96 | 0,833% |
| Sovrapposizione SATA | 128 | 1,289% |
| Debito e fallimento refill | 96 | 0,541% e 0,336% |
| Raffiche TX in validazione | 96 | 2,178% |
| rTorrent e transizione in test | 128 | 1,434% e 1,186% |

Negli altri dieci casi il margine è zero, incluse aMule ed entrambe le rappresentazioni SMB. I tre gruppi di test sono traffico cifrato, peer e transizione. Cinque scenari correlati sono insufficienti per stimare un intervallo di generalizzazione.

## Sicurezza e costo

- Il [controllo C su host](reference/README.md) verifica 9.504 coppie e 20 campi per callback. C2 espone nel codice due crediti espliciti, TX e tentativi di refill. RX dipende da NAPI. Il terzo parametro è un tetto sperimentale interno limitato dal budget del chiamante. Il quanto resta 16. Ogni terna alternativa ha un caso distinguibile. I tre limiti si possono variare separatamente ma l'ordine del lavoro li accoppia. Con 512 TX pronti la RX tardiva passa dal poll 65 al 9 e al 5 con TX 8, 64 e 128. Budget zero resta fuori dal selettore, con i limiti dell'originale.
- [Protocollo](PROTOCOL.md) e [carichi](WORKLOADS.md) precedono la matrice. Si escludono errori, lavoro incompleto, residui IRQ e sforamenti del maggiore fra 120% del controllo e controllo +10 µs per p95, p99 di ogni servizio e massima callback. Su 6.912 bracci, 4.862 sono ammissibili e 2.050 [esclusi](results/failures.json). I motivi possono sovrapporsi. L'equità di Jain delle frazioni servite è 1 sui casi completi e quindi discrimina poco. Il ritardo di refill è campionato a fine poll, nullo se ripristinato nello stesso poll. La capacità applicativa disponibile è orizzonte meno CPU attiva più CPU task già erogata.
- Su NFS libero TX 128 riduce i poll da 19,74 a 9,87 per MiB, ma porta la callback da 89,36 a 138,56 µs oltre il tetto di 107,232 µs. Su rTorrent la CPU scende da 1,982 a 1,954 ms/MiB con 109,375 MiB/s offerti e 7,62 IRQ/MiB invariati. I poll scendono da 16,76 a 12,19 per MiB. Il p95 TX sale da 265,182 a 315,278 µs e il p99 da 291,867 a 322,070 µs. [Tutte le misure simulate](results/comparisons.tsv) usano 1 KiB convenzionale per unità TX o RX. Il throughput dei casi completi è imposto dall'orizzonte.
- [Oracolo](results/oracle.json) fissato in e03f86d prima del fit. Margine positivo ma inferiore all'1% richiesto per ampliare. Unico [albero diagnostico](results/tree.json) congelato in 10cfa24 prima del [test](results/unseen.json). Usa il tasso RX intero del prefisso precedente. Da 7.693 a 73.333 al secondo seleziona 128/64/64. Altrimenti, compreso input assente o fuori dominio, usa C2. Nessun accesso al futuro. Il prefisso ha jitter diverso ma stessa domanda della prova. Questo favorisce la persistenza del carico.
- Le [due regole locali](OBSERVABLES.md) rileggono a ciclo chiuso solo callback concluse, con due conferme, permanenza minima di tre campioni e ritorno al controllo su guasto. Su TX sostenuto la regola per poll raggiunge 44,93 µs contro limite 34,18. Nel test risparmia soltanto sulla transizione, 6.900 ns per 13 controlli, circa 531 ns per controllo al pareggio prima degli altri costi. La regola da 1 ms non cambia mai profilo. Nessun costo di osservazione o scelta è incluso, nessuna lettura MMIO aggiunta. Per un eventuale uso futuro servono contatori fissi, confronto intero senza allocazioni, limiti verificati, ripristino C2 e misura dell'intero costo.
- A decisioni congelate, spostare la scrittura di riarmo a 0, 50 o 100% del suo costo conserva i risultati CPU. Il prefisso dell'albero rimane quello nominale. L'oracolo si calcola solo al 50%. Manca ETH-T0. Tutte le prove sono sintetiche. Solo la scala dei due profili SMB deriva da s12, compressa a 12 KiB. Nessuna generalizzazione a TCP reale, pressione RAM continua o dispositivi fisici.

## Riproduzione

Dalla directory tools/kirkwood-policy, con Python 3.11+ standard e l'oggetto Git del ramo di simulazione disponibile. Il [manifest](results/manifest.json) fissa codice e dataset esterni. Due esecuzioni in directory nuove coincidono byte per byte. I [test C](reference/README.md) completi richiedono anche i sorgenti r4. ML-01 resta invariato a fb5bef5.

```bash
set -euo pipefail
d=$(mktemp -d)
git show c2403f3146e865f13e501bf7e735fe12d531b3e0:tools/kirkwood-sim/k6/examples/provider/production.json > "$d/production.json"
python3 -B -m unittest ml02.test_online ml02.reference.test_reference
python3 -B -m ml02.scan "$d/production.json" "$d/run"
cmp ml02/results/oracle.json "$d/run/oracle.json"
python3 -B -m ml02.choose "$d/run"
python3 -B -m ml02.evaluate "$d/production.json" "$d/run"
cmp ml02/results/manifest.json "$d/run/manifest.json"
python3 -B -m ml02.report.axes "$d/run" | cmp ml02/results/axes.tsv -
```
