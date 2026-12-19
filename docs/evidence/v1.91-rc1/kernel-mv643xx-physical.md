# Preparazione del confronto fisico Ethernet sul TS-419P+

La candidata Ethernet è compilata e pronta per le verifiche di avvio in RAM. La preparazione usa la serie sperimentale al commit `7f80f74` sulla base r4. I risultati fisici già disponibili riguardano il driver r4. Le nuove immagini attendono una console U-Boot locale verificata, con un percorso di recupero indipendente dal MAC in prova. [Serie e misure sulla r4](kernel-mv643xx-experiment.md)

| Stadio LCD Lab | Diagnostica | zImage B | Wrapper sintetico B |
| --- | --- | ---: | ---: |
| Stock r4 | Spenta | 1.653.264 | 1.665.020 |
| ETH-00 | Spenta | 1.653.152 | 1.664.908 |
| ETH-00 | Attiva | 1.653.752 | 1.665.508 |
| ETH-01 | Spenta | 1.653.152 | 1.664.908 |
| ETH-01 | Attiva | 1.654.168 | 1.665.924 |
| ETH-02 | Spenta | 1.653.176 | 1.664.932 |
| ETH-02 | Attiva | 1.654.312 | 1.666.068 |

Verifiche offline superate per sette stadi ARM. Gli export coincidono sulle 6.301 righe, `depmod -n -e` non segnala simboli mancanti con il set di moduli LCD Lab r4 e Kbuild con `W=1` non riporta avvisi nel driver. Gli ETH-02 coincidono con le impronte già registrate. Il margine minimo del wrapper sintetico nell’area da 2 MiB è 431.084 byte. Le impronte `.notes` permettono di identificare il kernel avviato anche quando `uname` è uguale. I wrapper sintetici servono a verificare formato, dimensioni e CRC. L’immagine di prova deve essere abbinata al DTB effettivo del NAS e alla RootFS1 corrispondente. [Impronte e dimensioni](smb-server-data/mv643xx-lcd-incremental-builds.tsv)

## Sequenza del confronto

1. Confermare il recupero locale e identificare il kernel effettivamente in uso. Avviare in RAM il controllo stock, verificare porte, link, moduli, storage e termica. Provare subito il ritorno al boot ordinario. La configurazione d’avvio persistente e il contenuto della flash restano in uso per il ritorno.
2. Avviare ETH-00 con e senza contatori per misurare il costo della strumentazione. Passare a ETH-01 e ETH-02 a contatori attivi per confrontare TX e refill separatamente. Ripetere a diagnostica spenta per la decisione sulle prestazioni.
3. Per ogni stadio, ripetere in ordine bilanciato SMB isolato, NFS isolato, contesa su file distinti e contesa a cache calda. Conservare SHA-256, pause massime e progresso dei due protocolli. Registrare la residenza delle pagine e i settori letti dall’array. Affrontare separatamente il misto con domanda NFS limitata e la convivenza con check MD.
4. Rapportare CPU totale e softirq ai MiB utili verificati. Registrare IRQ, RX per poll, refill riusciti e mancati, lavoro rinviato, ripoll senza RX e scarti per frame. Un deficit di refill che cresce sotto RX sostenuto, anomalie di link, errori DMA o integrità invalidano lo stadio.

Due rischi restano da misurare sul MAC. ETH-02 può conservare un debito di refill quando ogni poll consuma tutto il budget RX. La separazione dei lavori può inoltre cambiare la durata delle callback e la frequenza degli interrupt. Le fixture host e il controllo dei simboli coprono costruzione e logica. Prestazioni, DMA e recupero dopo il boot richiedono il TS-419P+. [Contatori e interpretazione](kernel-mv643xx-counters.md)
