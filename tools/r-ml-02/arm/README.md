# RAM2 · Conviene trattare una linea intera sul Feroceon?

Il kit confronta in spazio utente quattro predicati di disuguaglianza su pagine da 4 KiB. La prova in ARM926 può scartare un errore funzionale o verificare le istruzioni generate. L'effetto del prefetch sulla capacità utile resta da misurare sul Feroceon. La graduatoria primaria di R-ML-02 usa LDMIA originale e precede questa specializzazione. [Previsioni e soglie](PLAN.md) fissano il confronto fisico eventuale.

## Quali corpi vengono eseguiti?

| ID | Metodo | Percorso su pagina intera |
|---:|---|---|
| 0 | C4 | Quattro XOR combinati con OR. Guardie e corpo dalla [patch C4](../../raid1-opt-01/C4.patch) |
| 1 | LDMIA originale | Due carichi di quattro parole e confronto condizionale ogni 16 B, dalla [patch LDMIA](../../raid1-opt-01/LDMIA.patch) |
| 2 | U32 | Due coppie di carichi da 16 B, una decisione ogni 32 B |
| 3 | U32 con PLD | Stessa linea più due hint indirizzati alla linea successiva. Ultima linea separata e senza hint |

[build.py](build.py) verifica le impronte delle due patch al commit `b79d1630ad4456c58223d8be8f7c869d3c143759` e ne estrae gli helper rinominandoli. [ram.c](ram.c) riprende la prova [RAM1](https://github.com/LoreXaI/Revival-OS/blob/295f13f24b0ab5d30ae929c0906ff4b455eb888c/tools/kirkwood-sim/mem04c/feroceon/ram.c) e il controllo AAPCS32 di [RAID1-OPT-01](../../raid1-opt-01/semantic/verify.c). Simula solo il campo recovery con CHECK al bit 9 e offset 384. Il ripiego è un confronto libc contato. Il compilatore produce codice in spazio utente, quindi l'identità di sorgente delle due basi non certifica l'identità dei moduli caricati. Non si azzerano le cache.

[variants.h](variants.h) conserva registri distinti per tre operandi aggiornati e dichiara modificati r3–r9, ip, flag e memoria. Dopo il primo CMP, sette confronti condizionali mantengono visibile anche una sola differenza nella prima metà. La seconda coppia di carichi non cambia i flag. Si possono leggere fino a 16 B ulteriori rispetto a LDMIA in presenza di una differenza iniziale, sempre entro la pagina. La variante con PLD richiede allineamento a 32 B, le altre a 4 B. Le pagine parziali e i casi senza CHECK seguono il ripiego. Il chiamante reale deve continuare a limitare il sito a process_checks. Il kit non decide quali operazioni MD avviare.

In Linux 6.12.119 `arch/arm/mm/copypage-feroceon.c` usa PLD nella copia. Qui le sorgenti sono due. Si prova il solo anticipo di una linea con indirizzi da +32 a +4.064 B a passi di 32 per lato. Al termine delle 127 iterazioni il residuo vale zero, l'ultima linea imposta il risultato a uno solo in caso di differenza. Nessuna istruzione CP15, manutenzione della cache o scrittura nei dati del confronto. Le pagine protette escludono sconfinamenti dei carichi effettivi nei casi provati. PLD può essere ignorato senza eccezione. Per questo si controllano anche offset, salti, cursori e ripetizioni dei blocchi nel disassemblato e nella traccia.

## Riproduzione offline

Python 3.11+, GCC Bootlin ARM con objdump e readelf affiancati, qemu-arm con `-one-insn-per-tb` e `-dfilter`. Dalla radice del ramo, CC e QEMU sono i percorsi dei rispettivi eseguibili. Scegliere una destinazione nuova esterna al checkout.

```sh
cd tools/r-ml-02/arm
umask 077
python3 -B build.py "$CC" "$DEST"
cmp build.json "$DEST/build.json"
cmp asm.txt "$DEST/asm.txt"
python3 -B verify.py "$QEMU" "$DEST"
cmp verify.json "$DEST/verify.json"
python3 -B report.py "$DEST/dry.txt"
python3 -B -m unittest -v test_ram2
sha256sum -c SHA256SUMS.txt
```

[verify.py](verify.py) usa qemu-arm a nice 19. Il modo interno `verify-v2` controlla ogni posizione di divergenza, coppie di errori, il byte appena oltre una coda, ogni lunghezza 0–4.096 B davanti a pagine inaccessibili, pagine in sola lettura protette da entrambi i lati, auto-confronto e tutte le coppie di residui modulo 32. Le sentinelle in r4–r11 e il conteggio dei ripieghi sono verificati a ogni prova. Il modo interno `trace-v2` chiama una volta per metodo su pagine uguali. Le posizioni A32 contano anche istruzioni condizionali che non modificano lo stato. Il terzo passaggio controlla l'uscita completa del modo di misura. Il parser scarta le graduatorie di tempo del guest. I log completi restano nel deposito privato. [test_ram2.py](test_ram2.py) include controlli di rifiuto su sequenze sintetiche e mutazioni degli opcode.

## Risultati ARM926 e limiti

Dopo il congelamento della graduatoria primaria in `6592c76265fc3fb921504b204b9768b2762c375c`, due compilazioni separate hanno restituito il medesimo ELF statico da 598.040 B e gli stessi [risultati funzionali](verify.json). Le 18.441 configurazioni per i quattro metodi coprono 73.764 chiamate con verifica ABI, fra cui 56.962 ripieghi controllati. Sei test automatici superati.

| Metodo | Byte di codice | Posizioni A32 nel ciclo e nella coda | Posizioni A32 nell'intero helper |
|---|---:|---:|---:|
| C4 | 180 | — | 5.139 |
| LDMIA originale | 120 | 2.304 | 2.323 |
| U32 | 144 | 1.920 | 1.939 |
| U32 con PLD | 208 | 2.172 | 2.192 |

Su pagine uguali le tre previsioni sul ciclo coincidono con il [disassemblato](asm.txt) e i passaggi in traccia. U32 risparmia 384 posizioni rispetto a LDMIA. PLD ne aggiunge 253 rispetto a U32. Queste differenze non quantificano i cicli o i tempi del Feroceon. La prova del formato copre 128 righe da 4 MiB logici, per 512 MiB complessivi. Nel primo passaggio completo, conservato in `out/lab-results/r-ml-02/arm/b1`, un fault minore, nessun fault maggiore, un cambio involontario, nessuna anomalia CPU. SHA256 di `dry.txt` pari a `2bcf8b784c7737ef9f384439b754875fc0aa3392a4a8f50e715f5a8e0707ac11`. La replica b2 verifica la stessa struttura. I tempi di ogni esecuzione restano variabili.

## Scheda per A e B

Solo se convocata separatamente, una sessione sotto custodia di B dopo la replica di base e l'ammissione di A. Conservare identità, quiete del sistema, controlli termici e di protezione, servizi, stato dei dischi e assenza di check. Nessun aggiornamento, accesso storage, cambio di priorità o servizio richiesto dal programma. Unico eseguibile statico `ram2` con argomento letterale `ram-v2`. Verificare l'impronta in [build.json](build.json) prima dell'esposizione. Arena di 513 pagine da 4 KiB, 2.101.248 B. Allarme interno 12 s. Come in RAM1, prevedere presidio e timeout esterno di B a 15 s più 1 s, limite dello spazio virtuale di 8 MiB da riconfermare nell'esecutore, massimo di cattura 32 KiB. Non eseguire i modi interni sul NAS.

In caso di errore, cambiamenti di stato, guardia o scadenza, interrompere e preservare la prova come esclusa. Rientro tramite B, fine del processo, rilascio del solo spazio temporaneo predisposto dal custode e confronto dei controlli ai bordi. Evitare qualsiasi replica automatica. Conservare stdout completo, stato di uscita, impronta, segnali esterni e stato ai bordi. Prima della riduzione fisica verificare che la sessione sia stata ammessa e terminata con esito zero. [report.py](report.py) verifica solo i dati su stdout.

* Intestazione `RAM2 4613 128 1024`, 128 righe, chiusura `RAM2 DONE`. Ogni riga riporta passaggio, geometria, pagine per sorgente, distanza virtuale in pagine, metodo, ns monotoni, ns CPU di processo, fault minori e maggiori, cambi volontari e involontari. Ordini inversi e rotazioni garantiscono che ogni metodo occupi ogni posizione una volta per geometria. Le righe vengono stampate dopo l'ultima misura.
* Una riga tratta 4 MiB logici, leggendo due sorgenti uguali, pagine in ordine decrescente. Riscaldamento di ciascun insieme prima della misura. Non si identificano indirizzi fisici né temperatura della cache del check. La CPU del processo può comprendere costi di interrupt sulla configurazione H3.
* Solo per una raccolta fisica valida, usare `python3 -B report.py "$RAW" --physical`. La verifica delle soglie applica il [piano](PLAN.md) senza eliminare righe disturbate. Conservare tutti i controlli, anche i regressivi. Il kit non autorizza una scelta di firmware.
