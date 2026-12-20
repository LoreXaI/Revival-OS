# Dalla prova alla decisione

Il [registro delle campagne](laboratorio.md) distingue i risultati ottenuti sul TS-419P+ dalle ipotesi da verificare. Per sapere quali funzioni sono disponibili nella versione distribuita, consultare la [qualifica della 1.90](v1.90.md).

## Quale prova serve?

| Domanda | Ambiente e ingresso | Cosa si può concludere |
|---|---|---|
| Un servizio riparte con lo stesso stato dopo un aggiornamento? | [QEMU ARM926](index.md), immagini identificate, stato di prova e percorso di ritorno | Si controllano comportamento software e integrità del disco virtuale. Periferiche e avvio dalla NOR richiedono una verifica fisica. |
| Quante operazioni arrivano ai due dischi? | [Ponte QK-01](https://github.com/LoreXaI/Revival-OS/tree/174b2cfd0d7ae93f27d7656d7f0de9072908ad67/tools/kirkwood-sim/qk01), richieste del guest dopo Linux MD | Il simulatore riceve una traccia per membro. Replicare ancora le operazioni RAID falserebbe il conteggio. Confrontare richieste, settori, flush, FUA, completamenti e residui. |
| Il cambio di politica può ripagare il suo costo? | [Simulatore e dataset](https://github.com/LoreXaI/Revival-OS/tree/ee95a8b1243a0d8f0f71a6054ba265b4a4733552/tools/kirkwood-sim/dataset) e [ricerca sulle politiche](https://github.com/LoreXaI/Revival-OS/tree/73a727824138d6410ce479260c6f961c47977ed6/tools/kirkwood-policy) | Confrontare prima il controllo, il miglior profilo fisso e la scelta ideale a esiti noti. Se il margine è insufficiente, conservare l'esito negativo. |
| Chi esegue il lavoro e quale servizio ne beneficia? | [Banco fisico](performance.md), versioni identificate, carico ripetuto e digest | Un conteggio IRQ da solo non identifica il provider. Separare le prove diagnostiche dalle misure di costo e annotare i campi ignoti. |

## Cosa conservare

Per ogni campagna registrare la domanda, il responsabile, la revisione del codice, la configurazione risolta e l'identità delle immagini. Specificare unità, durata, orologio, carico concorrente, ordine, controlli, soglie e condizioni di arresto. Usare un nuovo identificativo per ogni ripetizione. Conservare il tentativo precedente con la ragione dell'interruzione e l'elenco delle finestre non avviate.

Per il [contratto K5](https://github.com/LoreXaI/Revival-OS/tree/ee95a8b1243a0d8f0f71a6054ba265b4a4733552/tools/kirkwood-sim/contracts/k5-v1) tenere separati dati di sviluppo, validazione e riserva. Una nuova esportazione delle stesse finestre sostituisce la precedente nel confronto. Non sommare due volte le osservazioni. I dati esclusi dalla taratura restano tali anche quando entrano in un nuovo indice.

Per le [prove Ethernet](https://github.com/LoreXaI/Revival-OS/tree/8862a08a48305f1b35a0b4e94f209da9ad6551fb/tools/ethernet-consolidation) distinguere le correzioni valutate sul driver Linux originale dalla serie integrata in Revival. Le varianti U partono dall'originale. Le guardie H si applicano alla serie C. Sovrapporre le due serie vanificherebbe il confronto. Conservare la provenienza e la base di ogni patch anche quando resta sperimentale.

## Dove depositare le prove

La wiki di `main` raccoglie le decisioni consolidate. Il ramo sperimentale conserva il protocollo e le varianti. Per una candidata identifica l’immagine provata e le verifiche ancora aperte. Per la stabile collega la [qualifica della versione distribuita](v1.90.md).

1. Crea `wiki/docs/testing/evidence/<tema>/<versione>/` per ogni nuova serie. Conserva gli allegati già pubblicati con le loro impronte.
2. Deposita un [estratto leggibile](evidence/laboratorio/v1/campagne.json), un [manifesto](evidence/laboratorio/v1/manifest.json) e le [impronte SHA-256](evidence/laboratorio/v1/SHA256SUMS.txt). Indica nel manifesto campagna, commit, file di origine, condizioni, unità, esito, limiti e procedura per ricavare l’estratto. Lascia dati privati, immagini di dispositivo e log integrali nell’archivio di laboratorio.
3. Collega i file dalla pagina tematica con percorsi relativi, per esempio `[Manifesto](evidence/laboratorio/v1/manifest.json)` da `testing/laboratorio.md`. Riusa lo stesso allegato per tutti i rimandi. Verifica link e impronte nelle due [edizioni della wiki](../generation/index.md), aprendo quella offline senza rete.

## Verifica prima di pubblicare

Dopo un riordino controllare gli elementi ignorati e quelli già tracciati. Applicare una regola di esclusione non ritira file già in Git. Esaminare la differenza pronta per il commit, i collegamenti, i metadati di immagini e PDF, gli archivi e le due edizioni generate. Rimuovere dagli estratti identificativi personali o di dispositivo, indirizzi di rete del banco, percorsi locali e dati di accesso. Usare nomi di prova neutri e conservare la corrispondenza solo nel deposito privato. Ripetere i controlli di integrità e di navigazione dopo la revisione.

## Quando aggiornare la wiki

Al termine di un lotto verificato, collegare dal registro la revisione immutabile del dossier, riportare la decisione e spiegare quale nuova osservazione la potrebbe cambiare. Separare una correzione di integrità, un miglioramento prestazionale e la scelta di distribuire una modifica. Trasferire nella pagina tematica solo il comportamento confermato per la versione interessata.

Prima di ritirare una directory di lavoro, verificare la disponibilità della storia Git, delle prove e degli ingressi privati necessari alla ripetizione. Provare il recupero in uno spazio separato. Per le istruzioni operative vedere [generazione della wiki](../generation/index.md) e [preparazione del rilascio](release.md).
