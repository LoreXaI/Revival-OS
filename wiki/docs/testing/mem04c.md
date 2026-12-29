# Quanta capacità recuperiamo formando meglio le letture?

**MEM-04C · ramo experimental/kirkwood-sim · riferimento 96 · Metodo Revival 1.1.** La prima finalista è `POSIX_FADV_SEQUENTIAL` su un descrittore dedicato a scansioni fredde e lineari da 128 KiB. Nel guest dimezza quasi le operazioni senza fusioni. Con due lettori su file distinti la banda complessiva sale del 5,7% e la CPU dei lettori per MiB scende del 5,2% in mediana. Con pagine condivise il guadagno si riduce e la pausa del concorrente può crescere. **Nessuna politica globale adottata.** Il confronto delle copie RAID1 merita una verifica separata prima di intervenire sul controller.

[Indice dei collaudi](index.md) · [Decisioni e prove fisiche](mem04c-decisioni.md) · [Costo del confronto RAID1](mem04c-pagine.md) · [Ricalibrazione SIM-08](mem04c-phy.md)

[Riscontro fisico separato in RAM sulla 96](mem04c-ram1.md)

## Quale prova risponde a ciascuna domanda?

| Domanda | Percorso e limite |
|---|---|
| Quanto spiega la nuova 96? | [Profilo e controllo TCP](mem04c-phy.md). Turno acquisito usato per sviluppo, riscontri successivi riservati. |
| Dove si formano le operazioni? | [Da VFS al controller](mem04c-geometria.md). Limiti, previsioni, split e candidati al merge. |
| Che cosa succede dopo il comando? | [SATA, notifiche e regolazione MD](mem04c-sata.md). Riutilizzo EDMA, SIM-08, SATA-00 e controlli A–E. |
| Dove serve un anticipo locale? | [Percorsi applicativi](mem04c-servizi.md). Samba, NFS, Media, rTorrent, aMule, controlli interattivi. |
| Quanto costa controllare i dati? | [Anomalia da 126,52 ms e tick](mem04c-confronto.md), [traduzioni TCG](mem04c-tcg.md) e [cache del Feroceon](mem04c-feroceon.md). |
| MD fa lo stesso confronto? | [Audit delle immagini](mem04c-raid-compare.md) e [qualifica in RAM](mem04c-pagine.md). |

## Qual è il punto di partenza?

Il [profilo PCIe della 96](mem04c-pcie.md) aggiunge la topologia misurata in RAID1-OPT-02 e il calcolo del margine a velocità RAID costante.

La riproduzione dai quattro avvii di [MEM-04](mem04.md) conserva 32 scansioni da 128 MiB, 1 GiB per politica. Su 4 GiB, **28.687 letture e zero fusioni** contabilizzate sul dispositivo del guest. La dimensione media passa da 127,94 a 255,50 KiB. I dati sono già aggregati all'uscita verso la coda. Non sono disponibili i conteggi individuali di ogni passaggio BIO, IRQ e completamento.

| Politica | Operazioni | CPU processo ms/MiB | Tick occupati | MiB/s scansione | MiB/s sessione |
|---|---:|---:|---:|---:|---:|
| NORMAL | 8.196 | 7,591 | 823 | 126,97 | 120,27 |
| SEQUENTIAL | 4.104 | 6,959 | 754 | 138,39 | 126,14 |
| NOREUSE | 8.195 | 7,524 | 813 | 127,97 | 121,03 |
| DONTNEED | 8.192 | 8,202 | 860 | 121,38 | 120,60 |

La sessione storica comprende 208 MiB utili, osservazione e riuso. La banda cresce del 4,88% sull'intera sessione. Il già noto [p95 per fase](https://github.com/LoreXaI/Revival-OS/blob/2c5585b/wiki/docs/testing/sched01-cache.md) impedisce di generalizzare. Su 96 e 192 MiB nominali, rispettivamente 0/4 e 4/4 peggioramenti complessivi, 0/4 e 3/4 togliendo gli intervalli, 0/4 e 1/4 dalla scansione senza bordi, 4/4 e 2/4 al riuso. In due confronti il massimo rilevante precede il trattamento. Non attribuire a SEQUENTIAL ciò che avviene prima.

## Come abbiamo separato anticipo e dimensione della consegna?

Due lotti di tre avvii QEMU VersatilePB ARM926, 96, 192 e 144 MiB nominali, ext4 sintetico su SCSI, rete assente. 98 finestre per avvio con ordine diretto e inverso della matrice principale. Altre 24 a caldo isolano la verifica dei byte. **612 finestre** in tutto. Dati controllati a ogni lettura, impronte dei file ed e2fsck a fine esecuzione. Il secondo lotto cambia la distanza fra destinazione e riferimento di 4 KiB per il [problema di misura](mem04c-confronto.md). Usarlo per il confronto dei tempi. I lotti non sono repliche indipendenti dello stesso identico eseguibile.

Previsione ideale `64d89d2` prima delle prove A–M. Su prefisso freddo da 16 MiB esatte solo 4/78 stime di operazioni nel primo lotto e 8/78 nel secondo. Il file continua oltre il prefisso. Il readahead può leggere fuori dose e la discontinuità fisica può suddividere una finestra. Nel modello successivo, compresi arresti e varianti, in ciascun lotto sono esatti i settori in 150/150 casi, con tutte le operazioni entro i due estremi compatto e disperso. L'estremo compatto da solo centra 48 e 52 casi. È una ricostruzione condizionata alla geometria. Le taglie intermedie e l'ordine inverso non sono una nuova validazione fisica.

Mediane delle variazioni appaiate contro A nelle sei finestre per riga del secondo lotto. Latenza calcolata sui tempi di consegna di un MiB inclusa la verifica. Nessun p99 stimato sui soli 96 intervalli.

| Variante | Lettura KiB | Politica | Operazioni | MiB letti | CPU processo/MiB | Banda utile | Pausa massima |
|---|---:|---|---:|---:|---:|---:|---:|
| A | 128 | Ordinaria | 129 | 16,125 | rif. | rif. | rif. |
| B | 128 | SEQUENTIAL | 65 | 16,25 | −11,5% | +12,8% | −13,5% |
| C | 256 | Ordinaria | 65 | 16,25 | −11,9% | +13,4% | −11,1% |
| D | 512 | Ordinaria | 34–63 | 16,5 | −14,3% | +16,7% | −7,0% |
| E | 1.024 | Ordinaria | 19–50 | 17 | −15,3% | +17,7% | −8,3% |
| F | 128 | WILLNEED 512 | 32–63 | 16 | −14,3% | +11,1% | −15,0% |
| G | 128 | WILLNEED 1.024 | 16–48 | 16 | −16,1% | +16,1% | −14,0% |

F e G richiedono la finestra all'inizio del consumo del primo blocco. Le chiamate costano rispettivamente 20,21 e 18,28 ms cumulativi in mediana. I cambi di contesto salgono a 31 e 13,5 contro 1 del controllo. RANDOM su richieste grandi e le combinazioni J–M consentono di isolare l'ampliamento automatico. Con un anticipo di 1 MiB **davanti** al consumatore (Q) la banda cresce del 15,7% ma la pausa massima peggiora in tutte le sei coppie. Con arresto dopo 1 MiB, E legge 2 MiB contro 1 di G. Un arresto dentro la finestra può comunque abbandonare pagine di G. A caldo E perde il 2,8% senza operazioni dati. Nessuna copia intermedia supplementare per F o G.

## Che cosa succede quando arriva il secondo lettore?

Due aperture indipendenti, concorrente ordinario, 16 MiB a testa. Tutte le 144 finestre concorrenti dei due lotti hanno sovrapposizione positiva. Banda calcolata dal primo ingresso all'ultima uscita dei lettori, CPU di entrambi su 32 MiB. Variazioni mediane dei massimi per lettore nel secondo lotto. Ogni confronto riutilizza il controllo dello stesso ordine e RAM.

| File | Variante | Banda aggregata | CPU/MiB | Massimo principale | Massimo concorrente |
|---|---|---:|---:|---:|---:|
| Distinti | B | +5,7% | −5,2% | −3,0% | −4,0% |
| Distinti | E | +3,9% | −4,3% | +22,1% | +11,7% |
| Distinti | G | +7,5% | −7,3% | +9,6% | +1,2% |
| Condiviso | B | +4,0% | −3,9% | +0,1% | +2,4% |
| Condiviso | E | +1,0% | −1,5% | +13,5% | +3,5% |
| Condiviso | G | +4,1% | −4,2% | +6,9% | −1,0% |

B su file distinti migliora la banda in sei coppie e il massimo concorrente in cinque. L'amplificazione su file condiviso è circa 0,50 per byte utile, coerente con una lettura fisica per due consumatori. La mediana nasconde possibili inversioni fra gli ordini. Le prove non coprono una coppia di protocolli reali sul Marvell.

## È sufficiente conoscere la RAM installata?

Il file condiviso da 24 MiB ha 6.144 pagine. Dopo uno o due accessi si leggono 48, 96 o 128 MiB distinti e si misura la residenza prima del riuso. Due accessi preservano tutte le pagine nei due lotti. Con uno solo, a 96 MiB nominali la residenza cade dopo 96 o 128 MiB di scansione. A 192 MiB resta completa. A 144 MiB il caso da 128 MiB è il confine più utile. Nella replica A restano 422 pagine e vengono riletti esattamente **45.776 settori** per le altre 5.722.

La regola descrittiva “dati distinti entro MemAvailable iniziale oppure due accessi” discrimina residenza completa e incompleta in 36/36 celle per lotto, contro 30/36 usando soltanto MemTotal. Non prevede il numero di pagine residue. Dose, storia e ordine non formano repliche casuali indipendenti. I contatori di reclaim e le liste file sono campionati ai bordi, non sono una cronologia per pagina. Per la 96, 152 MiB su 433–441 disponibili durante il check corrispondono a circa 0,35. Un insieme di dati più grande, altri client o pagine sporche possono cambiare il regime. Nessun guest da 512 MiB usato per convalidare la soglia.

## Come si verificano le prove?

Dalla directory `tools/kirkwood-sim` usare `python3 -B -m mem04c` e `python3 -B -m unittest discover -s mem04c -t .`. [Procedura, ingressi e versioni](https://github.com/LoreXaI/Revival-OS/tree/experimental/kirkwood-sim/tools/kirkwood-sim/mem04c). Gli allegati permettono la riduzione offline. Le immagini, le catture originali e i binari di laboratorio restano nel deposito privato.

* [Manifesto](evidence/mem04c/v1/manifest.json) e [SHA-256](evidence/mem04c/v1/SHA256SUMS.txt).
* [Contatori fisici](evidence/mem04c/v1/counters.json) e [profilo](evidence/mem04c/v1/profile.json).
* [Primo lotto](evidence/mem04c/v1/guest.json), [riduzione](evidence/mem04c/v1/arm.json), [controllo](evidence/mem04c/v1/control.json), [secondo lotto](evidence/mem04c/v1/shifted.json), [replica](evidence/mem04c/v1/repeat.json) e [contrasti](evidence/mem04c/v1/contrast.json).
* [Mappa di aggregazione](evidence/mem04c/v1/geometry.json), [storage e pacing](evidence/mem04c/v1/sata.json), [servizi](evidence/mem04c/v1/services.json).
* [Prove autonome](evidence/mem04c/v1/micro.json), [effetti e tick](evidence/mem04c/v1/comparison.json), [decisioni MD e tracce ARM](evidence/mem04c/v1/page.json).

**RAM1 · Feroceon.** A 16 pagine per lato il ciclo C a quattro parole richiede il 18–19% della CPU del confronto corrente, il bitmap il 27%. [Serie completa](evidence/mem04c/ram1/ram.txt), [riduzione](evidence/mem04c/ram1/report.json), [proiezioni condizionali](evidence/mem04c/ram1/budget.json), [manifesto](evidence/mem04c/ram1/manifest.json) e [SHA-256](evidence/mem04c/ram1/SHA256SUMS.txt).

## Quali verifiche restano ripetibili?

Sorgenti e metodo sulla wiki di main `6e61704`, base del ramo `48a762b`, contributo SATA di PHY-01 fino a `b0e84fb`. Nelle verifiche finali passano 414 test del simulatore, inclusi 33 MEM-04C, esempio del runner, tre profili di contesa QK-01 (9.317 trame e 3.404 operazioni sui membri), replay SIM-07/B/C, TCP, MEM-04/B e SIM-08 con v2. L'archivio MEM-04 comprende il riesame dei 10.950 confronti HYBRID di MEM-01. L'esperienza su copie, DMA, CESA e S1 direct resta separata dai costi per richiesta di questa campagna. [Contesto MEM-04](mem04-fonti.md) e [percorso dei protocolli](eth06-f6.md).

Il replay storico transfer96 rifiuta l'impronta di `phy01/smb.py` successiva all'estensione del secondo turno. Riuscito con gli ingressi originali sul commit isolato `6c2b431`, senza cambiare il vincolo. Le osservazioni già usate per costruire il profilo 96 non costituiscono un controllo indipendente. Restano aperti check con SMB, anticipo sui dischi, prova subordinata allo standby e strumentazione diagnostica. Per rientrare dal laboratorio offline basta terminare il guest e conservare i dati verificati. La chiusura del solo turno fisico RAM1 è documentata a parte.
