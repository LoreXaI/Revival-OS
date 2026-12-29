# OPT-01 rev03 · Quali modifiche proporre per la verifica sul Kirkwood?

**Esito C, 29 dicembre 2026.** Proporre S1-CTR a limite READ invariato e MC-14 come correzione indipendente a preload spento. Nessun'altra patch ammessa da queste prove. La proposta è offline. La composizione compilata da A e le prove di B restano distinte.

**Base aggiornata.** Main 55dcc629, candidata a8ee03e con immagine fb45983 e p1 2e6dee83. RAID-CMP e RAID-POOL sono già 0010 e 0011. Lasciare LDMIA-U, md-mod, 64 KiB, soglia 4, assenza di R e regolatore nativo. L'addendum riguarda le strutture del traffico ordinario. La stable 1.90 resta separata.

| Intervento | Prova e limite | Decisione proposta |
|---|---|---|
| S1-CTR | Sei varianti, 15.066 layout e 588 transazioni. La libreria ARM CTR porta il memcpy del prefisso fuori dal ciclo. Nel modello di 49 READ da 1 MiB si passa da 3.211.558 a 441 chiamate di 11 B. U8 è più veloce nel solo riempimento, senza vantaggio stabile su tx_read. | Verificare la sola S1-CTR.patch del kit sul provider reale. Controllare l'ELF di destinazione, allineamento e percorso attivo. |
| APP01 | Guest RAID1 a freddo, CTR 8→1 MiB. Massimi 1535→304 e 1535→490 ms, banda −12,62% e −9,95%. Profondità client 2→16. Su RAM storica 96 QD1 le perdite erano 2,81% e 14,95%. | Rinviare. Restano aperte la copia lunga e RAM sulla nuova base. |
| CTR × limite | Stesso GET 49 MiB, boot unico. A 8 MiB +6,57/+2,25% di banda, −7,71/−2,00% CPU guest. Solo ritorno senza scritture MD concomitanti. A 1 MiB +3,84/+3,45%, −3,68/−3,10%. 9 GET e 9 PUT integri, incluso rientro stock. | Conservare 8 MiB. AF_ALG generico e diagnostica nel guest, dipendenza dal silicio ancora aperta. |
| IOV120 e S1-BUF | A 8 MiB 859.712 B raccolti su 49 MiB e sette allocazioni. Stima isolata di copia 0,120 ms, differenza a parità di wipe 0,0053 ms per sette coppie. | Mantenere raccolta e ciclo di vita privato. |
| DOM-01/02 | 84 finestre MEM-04C. Risparmio CPU sul distinto, p95 del secondo lettore peggiore 4/6 sullo stesso inode, sovralettura doppia all'abbandono. | Nessun consiglio globale. |
| MC-13 | Il prototipo selettivo comporta un invio aggiuntivo e anticipa anche in caso di interruzione a 1 MiB. | Rinviare. La patch in media è un controllo. |
| MC-14 | 13 casi per variante su classi libtorrent ARM, 2/256→256/256 pagine per 1 MiB allineato. | media/MC14.patch su libtorrent 0.13.8 per correttezza, senza attivazione. Controllare build finale e trasferimento, hash e arresto nell'applicazione integrata. |
| F1.4 | Guest 256 MiB 32 KiB. Quattordici bordi storici r3 a 64 KiB e due thread. Nessuna lettura corrente del limite fisico, nessuna attribuzione al server. | Non cambiare NFS. Riaprire con massimo effettivo, negoziazione e READ del client. |
| RAID-OBJ e RAID-BIOCACHE | 21 avvii ARM926. Forte riduzione delle chiamate agli allocatori. Il costo CPU globale non migliora in entrambi gli ordini. Due ulteriori punti di errore di inizializzazione nel secondo prototipo. | Escludere entrambi, nessuna composizione. |

## Rientro e controprova per A e B

A conserva separatamente i due delta. Il primo si applica alla radice della candidata, il secondo alla sorgente libtorrent predisposta dalla ricetta. Rimuovere singolarmente il delta interessato e ricostruire il pacchetto di riferimento. Prima dell'uso confermare l'ELF e la configurazione finali, ripetere sul pacchetto realmente composto avvio, funzionalità, errori, ripristino e verifica dei contenuti. La sonda e le patch nella cartella raid sono esclusivamente per il guest sacrificabile. I percorsi sperimentali non entrano nella serie Linux.

Per B la previsione su CTR è una diminuzione della CPU worker/MiB su Direct120 a READ costante. Su 49 MiB con limite 8 MiB si attendono sette READ, con l'ultima da 1 MiB. Necessari provider CESA verificato, stessa regione e cache, ordine alternato, p95 e massimo, banda, costo globale, dose e avanzamento del check, misura isolata e mista. Escludere una divergenza, un risparmio contenuto nella variabilità A/A o un peggioramento ripetuto a carico invariato. Nessuna previsione di accelerazione per MC-14 a impostazioni predefinite, né sui percorsi di ripiego. Per la coda TCP servono entrambi i campioni. Nessuna autorizzazione al banco da questo kit.

## Replay

Da questa directory usare Python 3.11 o successivo. Eseguire python3 -B replay.py per ricontrollare tutti gli estratti oppure aggiungere --profile s1, smb, media o raid. I singoli README descrivono unità, strumenti, impronte, limiti e prerequisiti per rigenerare le prove. Gli estratti sono sufficienti al replay numerico offline. Per ricostruire le immagini e le cronologie integrali servono i depositi privati. Il contesto storico in context.json deriva da runs[1].arms di docs/evidence/v1.91-rc1/smb-server-data/physical-idle-controls.json, inverse.rows di phy01/resume-v1/report.json e dal guest services/01-LDMIA-U di RAID1-OPT-02. Le riduzioni storiche mantengono configurazioni distinte. Nessuna nuova prova fisica. A cura integrazione e documentazione del ramo.
