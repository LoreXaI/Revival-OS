# Samba S1 e risposte READ da 8 MiB

**Esperimento RC-INT-01 su base 1.91 del TS-419P+.** Il replay offline conferma che il profilo S1 conserva il massimo READ da 8 MiB e produce una sola risposta autenticata. Il tetto interno di 120 KiB riguarda ciascuna operazione di trasporto. Le prestazioni e l’attribuzione a Marvell su questa immagine richiedono un banco fisico separato.

[Indice collaudi](index.md) · [Servizio Samba](../domains/services.md) · [Limite storico del backend](performance.md#dimensione-delle-richieste-samba-sul-kirkwood)

## Cosa cambia per il servizio

Un singolo READ riuscito con AES-128-CCM e 8 MiB di dati comporta 8.388.688 B di messaggio più 52 B di intestazione di trasformazione. Il vecchio adattatore passa in software quando il messaggio supera 131.072 B. S1 conserva negoziazione, firma, generazione del nonce e verifica in ricezione. Per messaggi idonei oltre questa soglia divide internamente il lavoro in due passaggi. Se mancano le risorse prima di cominciare, la richiesta integra resta a GnuTLS. Se un passaggio fallisce durante l’elaborazione, il servizio scarta la risposta e segnala errore.

La build include S1 solo su richiesta. Il profilo ordinario S0 resta disponibile e conserva la selezione CESA esistente. Per l’operatore autorizzato del banco, con CESA già abilitato e nello stesso modo di accesso, la sequenza è `stop`, `s1-enable`, `start`, `status`. Per rientrare usare `stop`, `s1-disable`, `start`, `status`. Il cambio è ammesso a servizio fermo. Il marcatore è volatile e il riavvio riparte da S0.

## Cosa dimostra il replay

| Controllo | Evidenza e limite |
|---|---|
| Pacchetto | [Cinque file](evidence/smb-s1/rc-int-01/overlay.sha256) identici tra installazione ordinaria e overlay. [Rilettura dell’immagine](evidence/smb-s1/rc-int-01/image.txt) con manifesti, permessi, collegamento e configurazione verificati |
| Caricamento | [Cinque collegamenti alle versioni private](evidence/smb-s1/rc-int-01/bindings.txt) con il demone ARM 4.22.11. Avvii con `--version` in sequenza S0 → S1 → S0 |
| Nucleo | [Tre esecuzioni](evidence/smb-s1/rc-int-01/checks.csv) su host e ARM926 emulato. Ciascuna comprende 30 confronti integrali, inclusi 16 casi piccoli verificati direttamente nel nucleo dopo il rifiuto del filtro |
| Ripiego | [DSO integrata senza Marvell](evidence/smb-s1/rc-int-01/regular.csv) con declino prima del primo lotto e percorso ordinario. GCM, AES-256-CCM e risposte composte restano a GnuTLS |
| Provider di prova | [Nettle nella sola fixture](evidence/smb-s1/rc-int-01/fixture.csv) completa 69 operazioni CBC e 69 ECB su un READ pieno. [Interruzione](evidence/smb-s1/rc-int-01/abort.csv) dopo 122.864 B trasformati, senza pubblicare il tag |

La memoria privata aggiunta è 122.912 B di heap e fino a tre descrittori per operazione attiva. Restano separati risposta, stack, socket e memoria del kernel, descrittori dei contesti GnuTLS e altri worker. Se una ricezione sincrona rimane bloccata, la pulizia e un eventuale fork concorrente possono attendere. Le prove del selettore usano file sintetici. Il replay riguarda singoli binari ARM e non esercita un demone in ascolto.

## Verifica delle ricevute

Il [manifesto di origine](evidence/smb-s1/rc-int-01/manifest.json) identifica la base, i due commit, le immagini e le colonne delle tracce. Ogni riga delle tracce contiene percorso, byte del messaggio, esito GnuTLS, conteggi e byte CBC ed ECB, dimensione massima, byte raccolti, trasformati e azzerati. Il [manifesto completo del replay](evidence/smb-s1/rc-int-01/results.sha256) fa riferimento a `docs/evidence/v1.91-rc1/smb-s1/` nel repository. La [distinta offline](evidence/smb-s1/rc-int-01/SHA256SUMS) verifica i soli allegati disponibili in questa pagina.

```sh
cd wiki/docs/testing/evidence/smb-s1/rc-int-01
sha256sum -c SHA256SUMS
```

Per ripetere il replay dal repository, consultare la [ricetta di build e il perimetro di qualifica](https://github.com/LoreXaI/Revival-OS/blob/experimental/1.91-smb-integration/docs/evidence/v1.91-rc1/smb-s1.md). La verifica dei risultati testuali con `tools/smb-s1/check.py` funziona senza immagini private.
