# SATA-06 · arbitraggio e ritiri sui due host

**Sperimentazione su PC.** Conservare sul NAS coalescenza SATA 0/0, INTx, NCQ e DTB r4. Nessuna promozione S2–S4. La competizione per una risorsa condivisa è un’ipotesi. La banda del chip e il percorso effettivo delle transazioni restano da misurare.

## Protocollo congelato prima degli esperimenti

Riferimento [K5](../k5/README.md) al commit `c6033672f863268b6b09c48972534d5944078812`. Le 960 sequenze storiche, comprese le due semantiche di conferma, devono produrre gli stessi byte. La [scheda SATA-01](qualification.md) resta separata.

Carico completamente imposto, senza numeri casuali. Ciascuna replica offre 64 lotti, distanziati di 400 µs. A ogni istante si presenta una richiesta da 16 KiB per LAN e una da 128 KiB per porta storage attiva. Le due precedenze simultanee sono ordine GE0, GE1, PCIe 0, PCIe 1, SoC 0, SoC 1 e ordine inverso, limitate alle sorgenti coinvolte. Sono controlli di sensibilità appaiati. Non sono campioni indipendenti. La fonte DMA di ciascuna porta è separata e il tag viene assegnato alla domanda. A ogni ritiro si verifica la generazione. Una coda oltre la profondità 31, un ACK incrociato, domanda incompiuta o tempi CPU incoerenti invalidano il confronto.

| Profilo | Costo bus per 4 KiB iniziati | Attesa memoria per 4 KiB | Vincolo |
|---|---:|---:|---|
| off | 0 ns | 0 ns | Nessuna coda. Restano le sole code temporali autonome del DMA |
| none | 1.024 ns | 128 ns | Trasferimenti indipendenti |
| low | 1.024 ns | 128 ns | Una risorsa FIFO con memoria bloccante |
| high | 4.096 ns | 512 ns | Stessa FIFO con tempi quattro volte maggiori |

I quattro profili sono valori esplorativi, senza attribuzione di topologia o banda al Kirkwood. A parità di lavoro, `low − none` isola la serializzazione in questo modello. `high − low` include un aumento del costo di servizio. Una richiesta prenota una sola volta il bus e l’attesa di memoria trattiene la stessa risorsa. La coda autonoma del DMA è di 2 µs per LAN e 20 µs per porta SATA e può sovrapporsi a CPU e altri trasferimenti. Nessuna somma dei tempi di attesa delle porte per stimare il tempo a parete.

La linea diventa disponibile dopo 2 µs, più 1 µs per PCIe. La fotografia della banca avviene a core disponibile almeno 1 µs dopo la prima scadenza. La gestione di tutte le sorgenti visibili usa un solo ingresso e un solo esecutore. Si contabilizzano 1.200 ns per ingresso, 1.700 ns per azione LAN e 3.440 ns per azione SATA. Il lavoro differito è di 8.000 ns per lotto LAN e 1.600 ns per risposta SATA. Tutti i costi sono ipotesi e non comprendono DMA. Il modello registra l’effetto dell’ACK all’inizio del gestore aggregato. Le hard IRQ sospendono il lavoro differito. In ogni scenario IRQ + differito + inattività deve coincidere con il tempo trascorso. La latenza registrata termina all’inizio dell’azione del gestore. Non consente di prevedere una risposta applicativa.

I vettori LAN rappresentano lotti già aggregati, senza meccanismo TCP, crediti NAPI o timer MAC. Ogni confronto riguarda una domanda sintetica uguale fra le ipotesi di costo della stessa topologia. L’aggiunta di una LAN o del secondo host aumenta il lavoro offerto. Non trasferire i tempi di servizio o di pausa del modello sul NAS.

## Interfaccia facoltativa

`arbiter.py` dipende soltanto dalla libreria standard Python. Importare una copia al commit fissato e conservare SHA-256. Si può usare `runpy.run_path` su quel file. Per ogni risorsa creare un’unica istanza condivisa fra i produttori. Chiamare `reserve` all’istante di presentazione, in ordine non decrescente. Due richieste con timestamp uguale mantengono l’ordine delle chiamate.

```python
from arbiter import Arbiter

bus = Arbiter(profile="low")
disk = bus.reserve(0, "pcie_7042.0", 131072, dma_ns=20000)
mac = bus.reserve(0, "GE0", 16384, dma_ns=2000)
```

Per ogni ricevuta `end_ns = ready_ns + queue_ns + bus_ns + memory_ns + dma_ns`. Usare `end_ns` per l’evento di disponibilità del trasferimento. Le attese non impegnano il core. Non applicare costi di trasferimento già compresi in un servizio aggregato calibrato. Conservare il profilo predefinito `off` con `dma_ns=0` se non si dispone di una scomposizione indipendente. La simulazione di contesa dei due host è separata dalle finestre fisiche di B e dal training ML.

## Risultati SATA-06

Valori massimi tra sorgenti e lotti in µs simulati, in ordine diretto / inverso. L'attesa nella FIFO si misura dalla domanda alla concessione della risorsa. Con `none` e `off` vale sempre zero. Tutte le richieste di tutte le sorgenti sono state servite nei 32 casi finiti. La conservazione del lavoro non implica stabilità per una domanda di durata indefinita.

| Carico | Attesa FIFO low | Attesa FIFO high |
|---|---:|---:|
| Una LAN + 7042 | 41,472 / 73,728 | 165,888 / 294,912 |
| Due LAN + 7042 | 46,080 / 78,336 | 184,320 / 313,344 |
| Due LAN + 7042 + host SoC vuoto | 46,080 / 78,336 | 184,320 / 313,344 |
| Due LAN + 7042 + SoC attivo | 119,808 / 152,064 | 14.760,576 / 14.889,600 |

Nell'ultima riga ogni lotto occupa la risorsa per 136 quanti, quindi 626,688 µs nel profilo alto, a fronte di 400 µs disponibili tra le domande. La coda cresce di 226,688 µs per periodo fino alla cessazione dell'offerta. Il drenaggio completo richiede oltre 40 ms dall'inizio della prova. Questo limite dipende dai pesi imposti. Le righe con host vuoto riproducono esattamente tempi, lavoro e ingressi della coppia di LAN con il solo 7042.

Con due LAN e due host, `none` produce 64 fotografie con GE1 e GE0 simultanei e altre 64 con SoC e PCIe simultanei. L'ACK di una sorgente lascia invariato il lavoro dell'altra. L'occupazione CPU IRQ passa da 811,520 µs in `none` a 1.559,040 µs in `low` perché la serializzazione separa le consegne. Il lavoro differito rimane 1.433,600 µs. Non si può trasferire questa differenza al silicio. [Risultati e impronte](results.json) · [Test](test_storage.py).

La riproduzione integrale di K5 coincide byte per byte. Nella variante che preserva il conteggio avanzano 480/480 sequenze, nell'alternativa 32 su 480 sono pendenti. Sono casi costruiti, senza valore probabilistico. La ripetizione offline di dtc 1.7.2 e Kbuild sul solo target DTB con copie private r4 e C2 ha riprodotto le [impronte K5](../k5/README.md). DTB da 11.620 B, SATA-01 da 11.548 B e inversione esatta a 11.620 B. Verificati pinmux, PHY, GE0 e GE1, PCIe, NOR in sola lettura e profilo LCD. Il margine sintetico C2 è 169.628 B. Il cablaggio resta da verificare.

Le cinque acquisizioni fisiche storiche [ridotte per finestra](sectors.json) comprendono 30 finestre complete con MD inattivo agli estremi. In tutte il delta dei settori di lettura dell'array coincide con la somma dei membri. I settori sono da 512 B e non si sommano i due livelli. Nessun vincolo di uguaglianza durante check, rebuild o altre geometrie. Conservata la precondizione RX fallita, priva di contatori. Nessuna nuova sessione sul banco.

## Riproduzione

Dalla directory di questa nota, Python 3.11+ con libreria standard. L'ultima coppia di comandi richiede anche i cinque oggetti Git Ethernet elencati in [sectors.py](sectors.py), già disponibili localmente. Gli output devono stare in una directory privata nuova.

```bash
set -euo pipefail
out=$(mktemp -d)
python3 -B sata06.py > "$out/results.json"
cmp "$out/results.json" results.json
python3 -B test_storage.py -v
python3 -B sectors.py > "$out/sectors.json"
cmp "$out/sectors.json" sectors.json
```

Nove test superati e due generazioni deterministiche. Per ripetere anche il controllo DTB seguire i [comandi K5](../k5/README.md) con sorgenti r4 pulite, toolchain e copie locali. Durante lo sviluppo il modulo chiamato inizialmente study entrava in conflitto con l'import storico. È stato rinominato sata06. Il primo import dei contatori si fermava sulla precondizione fallita. Ora la conserva esplicitamente con motivo e confronto nullo.
