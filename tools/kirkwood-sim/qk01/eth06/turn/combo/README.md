# ETH-T0 v4 + SATA-01B · Controllo combinato offline

**Le due ricostruzioni indipendenti nella stessa installazione del laboratorio producono lo stesso risultato.** Il contenitore diagnostico di Linux 6.12.119 con DTB SATA-01B del TS-419P+ 6282 misura 1.667.868 B e lascia 167.140 B nel prefisso di sette blocchi. La prova verifica il formato e la mappa prevista prima dell'avvio. L'immagine combinata è stata composta solo in memoria e scartata. Non sono stati prodotti né distribuiti pacchetti di avvio.

## Cosa cambia nella distinta

Questa verifica aggiorna la precedente proiezione aritmetica per T0 + 01B. I due profili H3 dispongono di coppie archiviate. Per entrambi i profili T0 sono disponibili una ricetta e un'impronta di ricostruzione. Il contenitore diagnostico usa il nome esatto `ETH-T0 v4 + 01B` e tempo di creazione zero. Cambiare il nome modifica l'impronta.

| Riscontro | H3 + 01B | ETH-T0 v4 + 01B |
| --- | ---: | ---: |
| zImage, byte | 1.653.560 | 1.655.976 |
| DTB personalizzato, byte | 11.828 | 11.828 |
| uImage, byte inclusi 64 di intestazione | 1.665.452 | 1.667.868 |
| Margine prefisso, byte | 169.556 | 167.140 |
| Margine slot da 2 MiB, byte | 431.700 | 429.284 |
| Ingombro residente, byte | 5.358.192 | 5.470.160 |
| Distanza dalla prima area di staging, byte | 2.997.648 | 2.885.680 |
| Impronta SHA-256 abbreviata del contenitore | 8728256d | 85a9566f |

La ricostruzione parte dai 941 membri archiviati, ricompila l'oggetto Ethernet in spazio temporaneo e ripete collegamento e compressione con gli ingressi della verifica ARM esistente. H3 e T0 con DTB originale devono restituire integralmente le impronte già fissate. Il nuovo controllo ricompone ciascun kernel con il DTB 01B da archivio e verifica che H3 + 01B coincida byte per byte con la coppia disponibile. RootFS1 resta quella di H3, 9 MiB. Anche la coppia originale di rientro è riletta alla fine.

Per entrambi i kernel si controllano magic e CRC di intestazione e dati, lunghezza esatta, allineamento e identità del DTB, contenuto della zImage, indirizzi di carico e ingresso, mappa di memoria e limiti di decompressione. La stima dello spazio di lavoro è 103.448 B sui 4.194.304 B riservati. Sono respinti otto casi per profilo, compresi corpo alterato, DTB originale al posto di 01B e indirizzo errato anche con CRC ricalcolati. I 6.301 nomi esportati e la risoluzione dei 1.831 simboli forti esterni distinti sui 49 moduli di archivio riproducono il precedente controllo ARM.

## Sonda e limitazioni

Il controllo legge direttamente le strutture kernel_param dell'ELF ARM32 temporaneo. Solo T0 espone i cinque parametri mv643xx_eth in modalità 0600. Il parametro t0_capture punta alle funzioni t0_set e t0_get. Il contatore di passo parte in BSS a zero e le due banche occupano 95.536 B anche con cattura spenta. Sul sorgente verificato, un passo positivo avvia e lo zero congela. Prima del riarmo si devono leggere le due banche. Il percorso spento conserva codice aggiuntivo, incluso il poll separato e il controllo dello stato. Non sono stati eseguiti i callback sul TS-419P+.

Una sola programmazione sperimentale resta il piano proposto, con soccorso in RAM a cattura spenta e prova OFF → ON → OFF dopo l'avvio ordinario e il riscontro dei permessi effettivi. H3 resta il riferimento esterno. Il confronto interno isola l'incremento dinamico sotto le ipotesi di stabilità, mentre quello esterno cumula variante DTB, driver e differenze fra avvii. Servono ancora riserve di memoria reali, preflight NOR specifico, compatibilità dei moduli caricati, controlli delle porte, integrità e rientro. Il recupero dei parametri di cattura non ripristina H3. Prove complete eSATA rinviate. Nessuna calibrazione o promozione.

## Riproduzione

Usare la fixture `tools/kirkwood-sim/qk01/eth06/t0/arm/image/wrapper` della revisione 4a2117673087fdca7f8f19f6d349d6346924cefb del simulatore, con le sue variabili di ingresso TREE, BUILD, H3, H3DIR, HISTORIC e FIXTURE. Occorrono gli stessi oggetti e comandi Kbuild, toolchain GNU Buildroot 13.3.0, GNU readelf, patch, xz, Python 3.10+ e spazio temporaneo privato. B01 indica la directory della coppia H3-01B prodotta da `kernel/experiments/sata-mv/build_h3_01b.py` della revisione e6555469d83530988a0ab3be951aa6ee86852347, con la ricevuta e il DTB personalizzato originali. Servono gli ingressi privati della macchina. Usare una directory sacrificabile nuova.

```sh
set -eu
umask 077
export TMPDIR="$PWD" PYTHONDONTWRITEBYTECODE=1 LC_ALL=C
python3 -B "$AUDIT/combo.py" > replay.json
cmp "$AUDIT/result.json" replay.json
```

AUDIT indica la cartella di questi allegati. I percorsi di laboratorio, log, immagini, ELF e DTB personalizzati restano esclusi.
