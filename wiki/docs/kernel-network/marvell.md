# Marvell e budget NAPI

Nel [pilota sulla r3](index.md) il NAS invia dati e riceve le conferme TCP dei client. Il driver `mv643xx_eth` esegue entrambe le operazioni nello stesso ciclo di lavoro NAPI. Il budget limita il lavoro che il driver può dichiarare in una singola chiamata.

## Quando un ACK può aspettare

Nella ricostruzione LCD Lab il peso ordinario è 64. A parità di coda il driver controlla prima la ripartenza TX, poi recupera i descrittori trasmessi, tratta i pacchetti ricevuti e infine rifornisce i buffer RX. Il limite di 16 per passaggio permette di selezionare di nuovo la stessa operazione.

Supponiamo che un ACK sia già disponibile e che il MAC abbia finito di usare 64 descrittori TX. Quattro passaggi da 16 possono consumare l’intero budget prima della ricezione. Con 12 descrittori TX, un ACK e un solo buffer da rifornire bastano invece 14 unità. Sono due esempi ricavati dal codice. I contatori del pilota non distinguono questi casi.

## Tre modelli da confrontare

| Modello | Come conta il lavoro | Rischio da misurare |
| --- | --- | --- |
| A · Riferimento r3 | Budget condiviso tra TX, RX, refill ed eventi di link | Un ACK pronto può slittare al ciclo successivo. |
| B · Freebox 2015 | Solo RX consuma budget. La proposta toglie anche i limiti a recupero TX e refill. | Un ciclo lungo può lasciare meno tempo a Samba sull’unico core. |
| C · Ipotesi Revival | Budget RX distinto e limiti autonomi per TX e refill | Limiti troppo stretti possono ritardare la ripresa della trasmissione o lasciare pochi buffer disponibili. |

La [proposta di Nicolas Schichan](https://lists.openwall.net/netdev/2015/03/04/95) e la [review di François Romieu](https://lists.openwall.net/linux-kernel/2015/03/06/930) documentano il precedente. Il motivo della mancata integrazione resta ignoto. I sorgenti esaminati di Linux 6.12.119 e 6.18.68 mantengono lo stesso conteggio.

## Cosa giustificherebbe un esperimento

Il primo segnale sarebbe un arresto delle conferme del flusso SMB con dati pendenti e finestra del ricevente aperta. Per collegarlo al driver occorrerebbe verificare che un ACK utile fosse disponibile e che il ciclo avesse speso il budget su altro lavoro. Un contatore globale come `time_squeeze` non identifica né il flusso né i descrittori serviti.

La variante C comprende una serie sperimentale compilata sulla r4. I limiti iniziali sono 64 descrittori TX e 64 slot di refill per callback. [Serie sperimentale](https://github.com/LoreXaI/Revival-OS/blob/experimental/mv643xx-eth/docs/evidence/v1.91-rc1/kernel-mv643xx-experiment.md) · [Analisi originale del timer e del budget nullo](https://github.com/LoreXaI/Revival-OS/blob/e0b1b7d3753ebab4abcf73236a2f6823b53362a7/docs/evidence/v1.91-rc1/kernel-marvell.md)

## Quando il ring RX conserva dei buchi

Con 64 ricezioni per ciclo e 64 rifornimenti, il driver può conservare il debito già presente. Nella fixture host, 64 slot mancanti rimangono invariati dopo quattro cicli con ETH-02 e ETH-03. ETH-04 aggiunge un recupero limitato a 16 slot per ciclo e chiude il debito in quattro cicli. La pulizia ETH-03 conserva le tracce di comportamento di ETH-02 nel banco. [Esperimento e verifiche](https://github.com/LoreXaI/Revival-OS/blob/experimental/mv643xx-eth/docs/evidence/v1.91-rc1/kernel-mv643xx-experiment.md)

Sul TS-419P+ abbiamo avviato ETH-04 con diagnostica attiva, prima con il soccorso in RAM e poi con la r4 dalla USB. La finestra mista ha misurato circa 3,3 milioni di interrupt Ethernet a livello di sistema e 36 mila poll sulla porta collegata, `eth0`. L’aumento anomalo ha fermato il banco. La serie resta sperimentale mentre si verifica quale stadio produce il comportamento. [Rapporto del banco fisico](https://github.com/LoreXaI/Revival-OS/blob/experimental/mv643xx-eth/docs/evidence/v1.91-rc1/kernel-mv643xx-physical.md)

## Confronto di ETH-05A ed ETH-05B

La r4 originale ha completato sei finestre da un minuto con SMB cifrato, NFS e telemetria HTTPS. ETH-05A ha completato le prove brevi. Il banco ha interrotto la sua prima finestra sostenuta e il core IRQ ha registrato esiti non gestiti. ETH-05B ha prodotto circa 1.056 IRQ/s con pochi pacchetti già in quiete e il banco si è fermato prima dei trasferimenti. Il NAS è tornato in servizio sulla r4 originale. [Misure e rientro operativo](https://github.com/LoreXaI/Revival-OS/blob/experimental/mv643xx-eth/docs/evidence/v1.91-rc1/kernel-mv643xx-physical.md#confronto-r4-eth-05a-ed-eth-05b)

La r4 può rivendicare un sommario EXT vuoto senza elaborare descrittori. La fixture usa gli estratti dei driver e del core IRQ Linux 6.12.119 per distinguere il mascheramento MAC, il riarmo Orion e il lavoro effettivo del poll. La ricerca prosegue offline con C0 per la diagnostica e C1 per isolare il credito TX. Il costo dei contatori e l’effetto prestazionale della contabilità TX restano da misurare sul silicio. [Fixture e audit NAPI](https://github.com/LoreXaI/Revival-OS/blob/experimental/mv643xx-eth/docs/evidence/v1.91-rc1/tools/ethernet/irq-lifecycle/README.md)

## C2 sul TS-419P+

C2 separa anche il credito per il refill RX. Con NFS libero, rispetto a C1 il banco ha misurato circa il 28% di IRQ/MiB in meno, con Samba a 1,07 MiB/s. La coalescenza nativa resta RX/TX 250/0 µs. Ripetendo il controllo con gli stessi parametri, il numero di IRQ per MiB è variato da 54,27 a 68,02. Le differenze fra impostazioni vanno quindi confrontate con controlli intercalati. [Rapporto C2 e matrice fisica](https://github.com/LoreXaI/Revival-OS/blob/5ae610359aea6580335a93343b0538ef2c437ac5/docs/evidence/v1.91-rc1/kernel-mv643xx-c-series-results.md)

ETH-T0 è la sonda di laboratorio per distinguere raccolta degli eventi, esito di completamento NAPI e scrittura di riarmo. La durata del poll sul dispositivo richiede una misura dedicata. Prima di sperimentare BQL occorre dimostrare che la contabilità dei byte si chiuda anche nei recuperi forzati. Per il batching TX occorre misurare le sequenze di invio che consentono di raggruppare le scritture. [Studio BQL e batching](https://github.com/LoreXaI/Revival-OS/blob/experimental/mv643xx-eth/docs/evidence/v1.91-rc1/tools/ethernet/bql-tx-batching.md)

La campagna fisica K5 conserva configurazioni, cronologie e letture cumulative del TS-419P+. La prova di ricezione e quella bidirezionale via SSH hanno verificato l’integrità dei dati e osservato zero incrementi di overrun e fallimenti di refill. Nello scambio resta il tentativo fermato prima del trasferimento per un errore SSH. Le letture agli estremi misurano il deficit netto del ring. Lo scambio include anche una riserva fisica separata, acquisita dopo il congelamento del modello Kirkwood. [Rapporto RX](https://github.com/LoreXaI/Revival-OS/blob/experimental/mv643xx-eth/docs/evidence/v1.91-rc1/kernel-k5-rx-ssh.md) · [Dati e metodo K5](https://github.com/LoreXaI/Revival-OS/tree/experimental/mv643xx-eth/docs/evidence/v1.91-rc1/k5-exchange)

[Kernel e driver di sistema](../architecture/kernel-maintenance.md) · [Torna alla ricerca sulla r3](index.md)
