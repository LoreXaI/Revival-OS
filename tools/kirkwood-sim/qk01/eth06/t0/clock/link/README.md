# ETH-06 F2.1 · Collegamento ARM di H3 e T0 v4

Il collegamento offline del kernel Linux 6.12.119 riproduce byte per byte il riferimento H3 per vmlinux, System.map e sezione .notes. A parità degli altri ingressi, la variante con T0 v4 incluso supera il collegamento e i controlli KALLSYMS e sorttable. Nessuna immagine avviabile generata e nessun dato di esecuzione acquisito.

## Ingressi e replica

Occorre l'archivio fidato di build ARM LCD con 941 membri in vmlinux.a e la stessa toolchain GNU Buildroot 13.3.0. La fixture pubblica contiene il codice della prova e le impronte di confronto. L'archivio Kbuild e i file del kernel di riferimento sono necessari per la replica e restano separati. Eseguire come utente ordinario in una copia scrivibile, con Python 3.10 o successivo, GNU patch e 250 MiB liberi. Esportare i seguenti percorsi assoluti come nella prova dell'oggetto ARM.

* TREE indica i sorgenti Linux della build con scripts/link-vmlinux.sh e gli header.
* BUILD indica l'output Kbuild LCD con .config, include generati, .vmlinux.cmd, archivio sottile vmlinux.a e relativi oggetti, direttive di collegamento, strumenti host e comandi di compilazione originali. I percorsi registrati devono essere validi e fidati.
* H3DIR contiene i riferimenti H3 di r5 verificati per SHA-256 prima del collegamento. Servono .config, mv643xx_eth.o, vmlinux, System.map e notes.
* H3 indica la copia isolata di mv643xx_eth.c alla revisione H3 con SHA-256 1898d6741ad3be5a6d1d08d7750cec2e9ea6f0c15a7a70fe94de29a90bcb86dd.
* FIXTURE indica la radice della fixture t0 con t0-h3-v4.patch. HISTORIC indica la radice della revisione 389ded37b221669903200be7f369efce8482325c con docs/evidence/v1.91-rc1/tools/ethernet/c0 e dipendenze del verificatore ARM.

```sh
sha256sum -c SHA256SUMS
nice -n 12 python3 -B link.py >replay.json
cmp replay.json result.json
```

La prova copia i membri e gli ingressi di collegamento in una directory temporanea e ricompila soltanto il driver. Riutilizza init/version-timestamp.o per conservare la versione storica, evita di rigenerarlo impostando MAKE=true e usa .vmlinux.export.o già presente. Alle due esecuzioni di scripts/link-vmlinux.sh passa gli argomenti dal comando salvato. Ricostruisce le tabelle dei simboli e ripete l'ordinamento. La seconda esecuzione richiede prima il confronto binario riuscito dei tre riferimenti H3. Somma di controllo common_inputs calcolata come SHA-256 del JSON con chiavi ordinate dei percorsi relativi e delle rispettive impronte per gli ingressi copiati, escludendo il driver. Il controllo si ripete dopo ciascun collegamento. I file temporanei sono ritirati all'uscita.

La patch è applicata solo alla copia e CONFIG_MV643XX_ETH_T0 è definito solo per il singolo oggetto. L'impronta di mv643xx_eth.o coincide per ciascuna variante con il risultato della verifica ARM precedente. La mappa conferma t0_banks nella sola variante T0.

## Differenze statiche

| Byte | H3 | T0 v4 | Delta |
| --- | ---: | ---: | ---: |
| GNU size text | 3804078 | 3809970 | +5892 |
| GNU size data | 1322512 | 1323152 | +640 |
| GNU size bss | 222416 | 318000 | +95584 |
| File vmlinux | 7389968 | 7399128 | +9160 |

Il collegamento comprende allineamenti, sezioni e tabelle rigenerate. Le differenze possono divergere da quelle del solo oggetto. La BSS occupa memoria anche a cattura spenta. La dimensione ELF non consente di calcolare l'ingombro compresso in NOR.

L'esito certifica il rilink sugli ingressi conservati. Rimangono aperti ricostruzione pulita dell'intero kernel, verifica delle esportazioni e dei moduli ricostruiti, compressione e limiti di memoria, recupero, avvio e costo della raccolta sul TS-419P+. Nessuna modifica alla candidata, nessuna autorizzazione di prova fisica.
