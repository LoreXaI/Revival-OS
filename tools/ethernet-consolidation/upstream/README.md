# ETH-H e Linux originale

Fotografia del 20 dicembre 2026, lettura del ramo master di torvalds/linux. [Mainline fissata a 1e61db4](https://github.com/torvalds/linux/blob/1e61db4fe7c354e8414e0ea90424301678ab0d41/drivers/net/ethernet/marvell/mv643xx_eth.c) e [Linux 6.12.119](https://github.com/gregkh/linux/blob/v6.12.119/drivers/net/ethernet/marvell/mv643xx_eth.c) conservano i comportamenti interessati. Il sorgente stabile ha SHA-256 `4342e279b6d1f2013d977bc9ff2423d9b1600cd8eba54c89fd0b28040e28737b`, uguale alla copia dopo la serie di scheda. Quello mainline ha SHA-256 `3568530a2f1c3d6945a3d4ea8e29ddba96952bb96301c607deb745468167e6d4`. Cambiano anche le API dei timer e l'allocazione dell'array di SKB. Gli estratti sono compilati separatamente.

## Cosa spetta a Linux

Ogni diff U parte **dal driver originale**, senza C1, C2 o MEM-01. H1 comprende U1–U4, H2 comprende U5–U6 e H3 corrisponde a U7. I file sono alternative per revisione singola, con contesti mainline. Non sovrapporli alle patch H. Il replay rigenera i diff esatti per la stabile e costruisce anche il controllo cumulativo. Il file U6 è separato per mostrare il delta di chiusura. La prova funzionale U6 richiede U5 e valuta il passo U5 → U5+U6.

| Diff e funzione | Provenienza verificabile | Ipotesi per la review netdev |
|---|---|---|
| [U1](U1-preserve-refill.patch) · conservare il bit di refill al primo errore anche durante open | Nel [2008](https://github.com/torvalds/linux/commit/1fa38c586e92cce4ce06bfc08ad3134b8445170b) il poll riuniva `work_rx_oom` e `work_rx_refill`. Il [cambio del 2009](https://github.com/torvalds/linux/commit/1319ebadf185933e6b7ff95211d3cef9004e9754) ha sostituito la bitmap con `oom` di porta e tolto l'unione. Evitava di riprovare all'infinito durante lo stesso poll. In open il bit può mancare all'origine | Primo candidato per `net`. Il retry deve conservare l'identità della coda lasciando attiva la sospensione per OOM. Verificare anche più code e apertura interrotta. Il secondo commit è il candidato più solido per Fixes |
| [U2](U2-zero-budget.patch) · non annullare il retry senza budget RX | Lo stesso cambiamento del 2009 cancella il timer entrando nel poll. Con budget zero il ciclo resta vuoto. La mainline usa timer_delete | Diff separato, confrontare con [contratto NAPI](https://docs.kernel.org/networking/napi.html). Non aggiunge completamenti TX a budget zero. Confermare invocazione e contesto netpoll sulla versione destinataria prima di assegnare Fixes |
| [U3](U3-defer-timer.patch) · differire il timer fino a init riuscita | Il [refill anticipato](https://github.com/torvalds/linux/commit/12e4ab79cd828563dc090d2117dc8626b344bc8f) e la [correzione del doppio armamento](https://github.com/torvalds/linux/commit/92c70f27d2a78873c940e77c7f075cd8e2e60a2d) precedono la centralizzazione. Nel [2022](https://github.com/torvalds/linux/commit/f111606b63ff2282428ffbac0447c871eb957b6c) è stato disabilitato NAPI sull'errore di apertura. Il timer era già armato prima di txq_init | Candidato distinto per `net`. Confermare con tracing del timer e prove di riapertura, inclusi IRQ condivisi. Considerare la collocazione dopo init TX e prima dello start |
| [U4](U4-reopen.patch) · ripartire con stato RX pulito | Le maschere del poll unificato del 2008 possono sopravvivere a uno stop a budget esatto. L'azzeramento dei ring in rxq_init non azzera le maschere di porta | Prudenziale. Il bit residuo è osservato nella fixture. Manca una conseguenza funzionale indipendente che giustifichi una patch di correzione |
| [U5](U5-map.patch) · validare il mapping prima di avanzare | Il [riordino del 2008](https://github.com/torvalds/linux/commit/537715226408b83c36b0688a1fb718f572d4dbe6) e la [correzione della lunghezza DMA nel 2010](https://github.com/torvalds/linux/commit/530e557ab268de154609f3cce2f2390e7b195af3) documentano il percorso. Il calcolo della dimensione è distinto dal controllo dell'esito | Candidato per `net`. Conservare il retry anche per il primo mapping. Validare il backend DMA e distinguere pressione transitoria da errore persistente |
| [U6](U6-unmap.patch) · chiudere ogni mapping ancora attivo dopo arresto RX | Nel [distacco di rxq_deinit](https://github.com/torvalds/linux/commit/8a578111e343350ff8fa75fc3630d4bba5475cae) anche il codice precedente liberava gli SKB residui. La [correzione del 2008](https://github.com/torvalds/linux/commit/3a499481c167977368a7e7cae8ea1ff2a99518a0) riguarda l'indirizzo di unmap in rxq_process. Il percorso di chiusura è distinto | Revisione con U5, rispettando la [DMA API](https://docs.kernel.org/core-api/dma-api-howto.html). Prima della proposta verificare quiescenza del motore, SRAM, conteggi RAM e DMA API debug. Separare le assegnazioni a NULL prive di necessità dimostrata |
| [U7](U7-length.patch) · bounds e contabilità RX | [Il riordino di fine 2008](https://github.com/torvalds/linux/commit/f61e5547763338b793ed291f3de3130216d00430) conservava già la sottrazione di prefisso e FCS. Non prova quando sia nata | Controllo precauzionale. Mancano descrittori reali incoerenti senza segnalazione hardware. Chiarire la semantica dei contatori prima di proporre il cambiamento |

Il passaggio da `del_timer` a `timer_delete` non cambia la condizione che precede la cancellazione. Le date indicano l'origine documentata del meccanismo o un precedente verificato. Non rappresentano automaticamente il primo commit errato. La [correzione DMA del 2006](https://github.com/torvalds/linux/commit/cb415d30048f0c1f80fd2f5340a982e8c9617d0d) riguarda TX e non dimostra l'origine di U6.

## Cosa resta a Revival

H4 estrae l'helper, generalizza il tipo dello slot e anticipa la riserva dei due byte per ricostruire la serie MEM-01. Nessuna correzione U richiede H4. La contabilità C1/C2 del tentativo fallito, il turno terminale a budget pieno, le scelte R1/R1B e le sonde sono varianti di Revival. Non includerle in una proposta di manutenzione Linux. U1–U7 non certificano la politica di riarmo di C2, la quale conserva anche il comportamento del poll originale quando napi_complete_done rifiuta il completamento.

## Prove e limiti

[Replay](replay.py) · [Risultati host](host.json) · [Protocollo delle fixture](../guards/README.md). Il comando di [verifica](../verify.sh) impone i due digest e confronta l'output con l'archivio. A parità di fixture estrae da entrambi i file il codice effettivo di ricezione, refill, allocazione ring, poll, timer, apertura e chiusura. Il codice di prova usa stub per il MAC, l'allocatore, il tempo, le primitive NAPI e il DMA. Le API più recenti di allocazione dell'array e dei timer hanno adattatori nella fixture. L'arresto intercetta i rilasci senza unmap e pulisce le sole risorse simulate. Il controllo delle lunghezze si arresta al confine dell'helper. Il poll originale addebita TX e refill al budget condiviso, quindi la proprietà di equità sotto TX continuo viene provata separatamente su C2.

Prima di qualsiasi invio ricalcolare la base sul ramo destinatario, verificare eventuali interventi già presenti in net e net-next e seguire le [istruzioni netdev](https://docs.kernel.org/process/maintainer-netdev.html). Ripetere build nativa della destinazione, checkpatch, test di concorrenza e prove sul dispositivo. Preparare messaggi distinti con dati prima/dopo, attribuzioni controllate e firma del contributore effettivo. Questi sono diff tecnici locali. Nessun invio, attribuzione personale o backport automatico.

## Controllo indipendente della destinazione

Il 20 dicembre sono stati risolti anche i riferimenti main di [net a970e67](https://git.kernel.org/pub/scm/linux/kernel/git/netdev/net.git/tree/drivers/net/ethernet/marvell/mv643xx_eth.c?id=a970e67a3d506df5cde346100bfa6a81ff32ca72) e [net-next 37637ba](https://git.kernel.org/pub/scm/linux/kernel/git/netdev/net-next.git/tree/drivers/net/ethernet/marvell/mv643xx_eth.c?id=37637ba8d441e3a59e0c54f5b97b63507607ae18). I due file coincidono byte per byte con il file mainline sopra identificato. Questo confronto non comprende proposte ancora in lista o modifiche ad altri componenti del kernel. Ripetere sul ramo aggiornato prima di proporre le patch.

| Fixture con estratti C | Originale 6.12.119 e mainline | Delta minimo verificato | Esito |
|---|---:|---|---:|
| Slot dopo retry senza altri eventi | 0 / 3 | U1 | 128 / 128 |
| Timer di recupero conservato dopo poll a budget zero | 0 | U2 | 1 |
| Timer pendente su apertura fallita | 1 | U3 | 0 |
| Lavoro RX residuo alla riapertura | 1 | U4 | 0 |
| Pubblicazioni dopo mapping rifiutato | 1 | U5 | 0 |
| Mapping senza unmap nel teardown di un ring pieno | 128 anche con U5 | U5 + U6 | 0 |
| Lunghezze respinte dalla sentinella dell'helper | 3 | U7 | 0 |

Il replay esegue nove configurazioni per base, con ASan e UBSan. Ogni delta si applica direttamente al proprio originale. Le prove cumulative U5+U6 e U1–U7 verificano anche applicazione con Git, confronto col sorgente atteso e inversione. La [build ARM del driver originale 6.12.119](arm.json) include otto configurazioni per LCD e altrettante per NETPOLL. Le patch di scheda del laboratorio restano presenti nel resto del kernel. Il file mainline è verificato tramite estratti host e applicabilità dei diff. Manca una build completa nel kernel mainline.

Per ripetere il confronto sui due rami scaricare le versioni fissate e confrontarle con la copia mainline verificata da replay.py. Dalla shell del [protocollo di build](../BUILD.md) eseguire il blocco seguente solo quando è disponibile l'accesso alle fonti.

```bash
path=drivers/net/ethernet/marvell/mv643xx_eth.c
while read -r tree sha; do
    curl -fsSL "https://kernel.googlesource.com/pub/scm/linux/kernel/git/netdev/$tree/+/$sha/$path?format=TEXT" |
        base64 -d > "$work/$tree.c"
    cmp "$work/mainline.c" "$work/$tree.c"
done <<'REVISIONS'
net a970e67a3d506df5cde346100bfa6a81ff32ca72
net-next 37637ba8d441e3a59e0c54f5b97b63507607ae18
REVISIONS
```
