# Quanto costa davvero confrontare le pagine sul Feroceon?

**RAM1 · riscontro fisico circoscritto alla RAM della 96.** Sull'88F6282, 16 pagine per lato, il confronto diretto con bitmap richiede circa **il 27% della CPU** del confronto corrente. Il ciclo C a quattro parole scende al 18–19% e LDMIA al 14%. La finalista portabile diventa il ciclo C a quattro parole. Il bitmap resta il controllo nativo più semplice. LDMIA misura il margine di specializzazione ARM. Questi risultati riguardano il predicato su contenuti identici in spazio utente. **La quota recuperabile nel check RAID1 è ancora da misurare.**

[MEM-04C](mem04c.md) · [Controlli di integrità e semantica](mem04c-pagine.md) · [Budget SIM-08](mem04c-phy.md) · [Righe originali](evidence/mem04c/ram1/ram.txt) · [Riduzione](evidence/mem04c/ram1/report.json)

## Come è stata eseguita la verifica?

Via separato del responsabile per un solo lancio. C ha preparato previsioni, strumento e riduzione. A ha verificato indipendentemente istruzioni, prova a vuoto e risultati. B ha eseguito ammissione, lancio e rientro. Il [piano congelato](https://github.com/LoreXaI/Revival-OS/blob/6b631f3/tools/kirkwood-sim/mem04c/feroceon/FREEZE.md) precede l'esposizione. Programma statico ARMv5TE da 597.788 B, SHA-256 `2e4931d2…6d885e`, con i corpi macchina di `memcmp` e `__bitmap_equal` identici alla 96. Arena di 513 pagine e dati sintetici. Limite 8 MiB, scadenza interna 12 s ed esterna 15 s più 1. Nessuna modifica di priorità, servizio, modulo o firmware. File temporaneo rimosso prima dell'esecuzione.

Per ogni disposizione, quattro passaggi in due coppie di ordini inversi con rotazione dei metodi. Dopo un giro di preparazione, 1.024 pagine a ritroso per cella, 4 MiB logici, 640 MiB complessivi, due sorgenti lette. Stessa posizione entro pagina, distanza virtuale in pagine da 4 KiB. Verifica preliminare di una discordanza in ogni posizione e coda parziale, verifica interna a ogni chiamata e ricontrollo finale delle pagine. 4.611 controlli per metodo fuori dai tratti cronometrati. Tutte le 160 righe valide, uscita zero. Una sola sessione, senza stime di variabilità fra avvii o dispositivi.

## Qual è il costo per MiB logico?

Mediana dei quattro tempi CPU per riga e metodo divisa per quattro MiB. La prima colonna indica quante pagine si riutilizzano **per lato**. Con 16 pagine si ripete una coppia di regioni da 64 KiB. Nel check gli indirizzi e la distanza temporale dai DMA possono essere diversi.

| Pagine | Distanza | Byte 96 | C parola | C quattro | Bitmap diretto | ARM LDMIA |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 16 | 10,576 | 1,499 | 1,170 | 2,162 | 0,630 |
| 1 | 17 | 10,565 | 1,498 | 1,166 | 2,160 | 0,629 |
| 16 | 16 | 11,548 | 2,500 | 2,135 | 3,139 | 1,635 |
| 16 | 17 | 11,589 | 2,512 | 2,130 | 3,131 | 1,635 |
| 16 | 256 | 11,537 | 2,501 | 2,146 | 3,149 | 1,636 |
| 16 | 257 | 11,563 | 2,500 | 2,182 | 3,165 | 1,639 |
| 256 | 256 | 14,900 | 5,798 | 5,404 | 6,441 | 4,843 |
| 256 | 257 | 14,353 | 5,322 | 4,929 | 5,938 | 4,318 |

* **Prima previsione superata.** Mediane dei rapporti appaiati per le quattro distanze primarie fra 0,270 e 0,274 per bitmap, sotto 0,75. Nessuna inversione nelle due coppie per distanza. Anche su tempo trascorso il rapporto è 0,269–0,282. Risparmio locale confermato pure con una pagina o 256. Con 2 MiB complessivi il rapporto CPU sale a 0,414–0,432.
* **Controprova delle varianti.** Su 16 pagine tutti e tre i cicli alternativi battono bitmap di almeno il 10% nelle quattro distanze e nelle due direzioni previste dal piano. C quattro usa il 68–69% del tempo CPU di bitmap, ARM il 52%. Il C a una parola e bitmap attraversano quasi lo stesso numero di posizioni ARM, ma hanno costi fisici diversi. Contare le istruzioni da solo non basta.
* **Distanza.** A 16 pagine per lato il rapporto delle mediane CPU per distanza 256 contro 257 è 0,984–1,0003. A 256 pagine per lato sale a 1,038–1,122. Tutti entro la fascia preregistrata 0,5–2. La grande discontinuità del [guest](mem04c-confronto.md) non ricompare in questa prova. Il codice e i ritmi sono differenti. Mancano indirizzi fisici e contatori di miss, quindi nessuna attribuzione ai colori della [L2](mem04c-feroceon.md).
* **Interferenze.** Somma degli intervalli cronometrati 3,180444 s trascorsi e 3,013755 s CPU processo, contro circa 4,27 s fra bordi dell'intero controllo. Nessun fault o cambio volontario nei tratti, 115 cambi involontari distribuiti su 55 righe. Nessuno scarto CPU sopra il doppio limite di 5% e 100 µs. Le mediane calcolate per controllo sulle sole righe senza cambi conservano la graduatoria, talvolta con un unico campione. Tutte le righe rimangono nel verdetto. Contabilità IRQ separata assente.

## Qual è la prossima discriminante?

Misurare la frazione del check realmente trascorsa a confrontare dati. Per recuperare il 5% globale, il rapporto locale 0,274 richiederebbe una quota iniziale di almeno **6,9%** se fosse trasferibile e senza costi aggiuntivi. Con C quattro a 0,189 servirebbe circa il 6,2%. Il costo in RAM non va sottratto direttamente dai 27,79 ms/MiB del check. Prima dell'eventuale patch, qualificare l'interazione con memoria appena riempita, dati discordanti, perdita di una copia, annullamento, completamenti, barriere e riparazione su volumi sintetici. Conservare il ripiego su pagine parziali per la prima modifica locale.

La controverifica di A sul modulo ricompilato segnala che il wrapper continua a chiamare `memcmp` mentre l'invocazione diretta produce la rilocazione a `__bitmap_equal` e conserva il ramo di ripiego. Nessuna nuova immagine installata. B ha verificato rientro, servizi invariati, RAID inattivo, contatori di I/O invariati e dischi in standby. Prova chiusa. Nessun secondo lancio implicito.

Per il replay locale usare `python3 -B -m mem04c.feroceon.report` con il percorso di `ram.txt`, confrontare con `report.json` e verificare [manifesto](evidence/mem04c/ram1/manifest.json) e [impronte](evidence/mem04c/ram1/SHA256SUMS.txt). La [tabella di sensibilità](evidence/mem04c/ram1/budget.json) è indipendente dai tempi RAM1.
