# MEM-02 · Dove copia il driver Ethernet H3?

Per la candidata 1.91 r5 su TS-419P+, H3 consegna al GRO il buffer ricevuto. Il candidato da misurare per primo è il costo della **linearizzazione TX prima di distinguere TSO e SG**, perché un frammento di pochi byte può far spostare tutto il carico non lineare. La frequenza sul NAS è ignota. Nessuna modifica al driver, ai coefficienti o alla qualifica.

## Identità e fonti

* Driver Linux 6.12.119 `drivers/net/ethernet/marvell/mv643xx_eth.c`, serie [RC-INT-01](https://github.com/LoreXaI/Revival-OS/tree/9f4f3725be36c198c47c5e835ca22c55e9f7131d/tools/rc-int-01/ethernet). Sul sorgente r4 verificato usare `python3 -B tools/rc-int-01/ethernet/apply.py "$SRC" H3 --require stock` in una copia sacrificabile. `series.json` applica C1, C2, H1, H2, H3. SHA-256 finale `1898d6741ad3be5a6d1d08d7750cec2e9ea6f0c15a7a70fe94de29a90bcb86dd`. Le righe seguenti riguardano il file risultante.
* [Ricevuta fisica H3](https://github.com/LoreXaI/Revival-OS/blob/8caabe228351774008f58f93c66f67821f08e9f4/wiki/docs/testing/evidence/rc-int-01/r5-h3-f3-01/manifest.json), kernel `2f75e1e1…`, note `9ce679ae…`. RXFUNC su p1 `6312a8a4…`, S0 e RAID1 idle. Non attribuire queste finestre alla successiva p1 con S1 predefinito.
* Riusati il [censimento Ethernet](https://github.com/LoreXaI/Revival-OS/blob/389ded37b221669903200be7f369efce8482325c/docs/evidence/v1.91-rc1/kernel-marvell.md) e il [layout MEM-01](https://github.com/LoreXaI/Revival-OS/blob/29214f170259a58575da8ffac3a038b355db3cd1/tools/kirkwood-sim/mem01/driver/truesize.json). Verifica indipendente sul disassemblato ARM di H3. Le impronte esatte di configurazione, note, oggetto e kernel sono in [audit.py](audit.py). H4, R1 e Page Pool restano fuori.

## RX a MTU 1500

| Fase H3 | Contabilità per successo | Prova |
|---|---|---|
| Dimensionamento | 1.500 + 2 iniziali + 14 Ethernet + 16 per quattro VLAN + 4 FCS = 1.536 B, multiplo di 8. Linea e pad iniziale 32 B, riallineamento extra 0 | righe 173, 2448–2474 e `CONFIG_ARM_L1_CACHE_SHIFT=5` |
| Refill | Una richiesta di frammento da 1.824 B, cioè 32 + 1.536 + 256 di area finale allineata. Una testa skb da slab separata, addebito 192 B. `truesize` iniziale 2.016 B | righe 602–666, `__netdev_alloc_skb` a 0xc024e398, `__build_skb_around` a 0xc024c4dc |
| Azzeramenti espliciti | 148 B di metadati skb e 32 B iniziali di shared info. Nessun azzeramento esplicito dei 1.536 B dati da parte del refill | `__build_skb` a 0xc024e2c0 e `__build_skb_around` a 0xc024c504, entrambi chiamano `__memset` |
| Invio al MAC | Un map FROM_DEVICE dell'intera area da 1.536 B e due barriere di pubblicazione. Al rientro unmap della stessa lunghezza anche prima di uno scarto | righe 528–540 e 626–657 |
| Consegna | Dopo i 2 B del MAC, Ethernet parte a +2 dall'inizio DMA e IPv4 senza VLAN a +16. `skb_put` espone `byte_cnt − 6`, `rx_bytes` contabilizza `byte_cnt − 2` con FCS. `eth_type_trans` e GRO seguono | righe 540–578, 652–657 |

L'allineamento IP a 16 B presuppone che la base DMA lo consenta. Il pad preserva la fase di una base allineata, ma le ricevute non contengono indirizzi. La selezione del percorso a frammenti è verificabile con GFP 0x820 e maschera 0x401 in `__netdev_alloc_skb`. A 128 slot pieni l'addebito iniziale è 252 KiB e i metadati azzerati sommano 22,5 KiB. Non si può dedurre da questo il numero di pagine fisiche, il traffico DRAM, gli azzeramenti dell'allocatore o la permanenza nello stack. Le opzioni di inizializzazione predefinita all'allocazione e al rilascio sono disattivate nella configurazione H3.

Le due code predefinite da 128 RX e 512 TX hanno descrittori da 16 B. All'inizializzazione si azzerano le aree descrittori da 2 e 8 KiB e si usa `kcalloc` per 512 B di puntatori RX e 512 B di tipi di mapping TX per coppia. L'area coerente TSO riserva 512 × 256 B. Sono dimensioni di riferimento per una coppia con quei parametri, da tenere fuori dal costo per pacchetto (righe 187–221, 1951–2004, 2063–2122, 3014–3029).

In poll C2 assegna 64 crediti TX e 64 tentativi di refill, con budget RX fornito da NAPI e addebito degli eventi link. H1 preserva il retry OOM, H2 controlla il mapping prima della pubblicazione e H3 limita la lunghezza prima di estendere lo skb (righe 506–666 e 2276–2364). [Replay host H3](https://github.com/LoreXaI/Revival-OS/blob/9f4f3725be36c198c47c5e835ca22c55e9f7131d/wiki/docs/testing/evidence/rc-int-01/r5-offline/h3.json) con 649 map e 649 unmap, quattro giri del ring e sei lunghezze respinte. Questi contatori sono della fixture.

## TX e doppio controllo dei frammenti

1. Prima della scelta GSO, `has_tiny_unaligned_frags` cerca fra i frammenti una lunghezza ≤8 B con offset non multiplo di 8. `__skb_linearize` può richiedere espansione della testa e ricopiare tutti i dati non lineari. Fallimento restituito come BUSY (669–680, 1017–1028).
2. Nel percorso SG ordinario si mappano testa e frammenti rimasti. Il bit `ZERO_PADDING` chiede il padding al MAC. Non implica un memset CPU. Restano possibili il checksum software e costi dello stack circostante (683–737, 904–1003).
3. Per TSO il kernel copia le intestazioni in slot coerenti distanziati 256 B e le aggiorna per segmento. `tso_build_hdr` chiama `__memcpy` a 0xc028d604. Su ogni porzione tagliata a MSS o confine di frammento `txq_put_data_tso` applica un secondo test, stavolta sull'indirizzo effettivo. Copia al massimo 8 B in uno slot coerente se disallineati, altrimenti effettua un mapping. Il reclaim esclude gli slot coerenti dall'unmap (740–898, 1087–1122, `mv643xx_eth_xmit` a 0xc0222b5c–0xc0222ba0).
4. **Ipotesi da falsificare.** Verificare se il secondo controllo basti per i soli skb TSO ammessi, lasciando intatta la protezione SG. Prima di sperimentare servono prove sui tipi di frammento, capacità del ring, coerenza DMA, checksum, rifiuto e recupero dopo map fallita. In H3 `err_release` TSO conserva un TODO e SG non verifica ogni map. Non aumentare la pressione sui descrittori senza prova di rollback e fault injection su ogni posizione. Nessun errore di questo tipo è dimostrato dalla campagna.

La prova aritmetica in `audit.py` usa due frammenti di 4.096 B e 4 B, il secondo ad offset 1, MSS 1.448 e intestazione da 66 B. Con testa iniziale solo header e linearizzazione riuscita si muovono almeno 4.100 B di payload. Lasciando il solo secondo controllo si copierebbero 4 B, ma i descrittori salirebbero da 6 a 7. Restano tre map dati e 198 B di intestazioni per entrambe le alternative. Lo sweep a coda 1–9 B e offset 0–7 innesca 56 linearizzazioni su 72 casi costruiti. Un frammento unico da 1.456 B ad offset 1 produce comunque una copia da 8 B dopo il taglio MSS. È un confronto di operazioni condizionali, senza tempi, garanzie di correttezza o stima della frequenza sul NAS.

## Cosa risulta dal silicio

Estratto dei sei contatori MIB (righe 1306–1321) di B-R5-RXFUNC-H3-01. La verifica del digest del contenuto trasferito è positiva nelle tre finestre. Le classi sono aggregate sulla porta e non identificano ACK, singoli flussi, skb, direzione o copie. La finestra piccola manca il criterio di maggioranza ≤127 B.

| Finestra | MiB applicativi | Totale MAC nelle sei classi | ≤127 B | ≥1024 B |
|---|---:|---:|---:|---:|
| Upload SSH | 64 | 56.122 | 14,52% | 82,87% |
| TCP grande | 128 | 99.104 | 4,14% | 93,16% |
| TCP piccolo | 2 | 63.521 | 47,31% | 0,26% |

Nelle 80 celle fisiche di MEM-02 alignment-01, la mediana CPU per copia libc da 1.500 B su quattro repliche è 3.067,75 ns con offset sorgente/destinazione 0/0, 3.996,97 ns con 0/1, 3.069,86 ns con 1/0 e 3.991,18 ns con 1/1. A 64 B anche la sola sorgente +1 sale da 215,98 a 247,71 ns. Fonte `probe.jsonl` SHA-256 `17667d45769a580e54ee6538a5b21b153fb1fadeb10dc50ccee6bc86600f0ea4`, [riduzione](../alignment.py) con mediana di `cpu_ns / logical_B` moltiplicata per la taglia. Il kernel usa una propria routine ARM (0xc0328720) con rami distinti per gli allineamenti. RX non esegue quella copia e gli slot TSO mantengono l'allineamento della base. Non applicare il sovraccosto libc alle copie kernel o al DMA.

**Misura minima successiva.** In un profilo diagnostico separato e solo se autorizzato, contare per GET SMB e lettura NFS su H3 gli skb GSO/SG, tentativi e fallimenti di linearizzazione, somma di `skb->data_len` prima del pull, header TSO, copie brevi, descrittori e stop di coda. Sul refill campionare `buf_size`, `truesize`, fase modulo 32 degli indirizzi e fallimenti senza registrare puntatori. Usare contatori già disponibili al chiamante, due snapshot agli estremi e controllo senza sonda. Se non compaiono linearizzazioni o il volume è marginale, chiudere la pista TX. Nessun fit su queste finestre.

## Riproduzione

Dalla directory della nota, Python 3 e nessun accesso al banco. La prima esecuzione usa i soli aggregati inclusi. La seconda richiede i reperti privati, controlla il manifesto, le tre ricevute e le impronte del kernel e del driver prima di rigenerare gli stessi risultati.

```sh
python3 -B audit.py
python3 -B audit.py --receipts "$RXFUNC" --kernel "$H3" --driver "$DRIVER"
for sym in rxq_refill __netdev_alloc_skb __build_skb __build_skb_around mv643xx_eth_xmit tso_build_hdr __memcpy
do
    "$ARM_OBJDUMP" --disassemble="$sym" "$H3/vmlinux"
done
```

Per ripetere la verifica delle istruzioni usare GNU objdump ARM e il vmlinux indicato. L'audit automatico verifica le impronte, il calcolo e i casi sintetici. L'interpretazione del disassemblato è manuale.
