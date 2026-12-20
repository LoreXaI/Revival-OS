# Samba S1 nella candidata 1.91

**S1 è incluso come opzione di build.** Il profilo r5 mantiene S0 all’avvio. S1 usa CESA per elaborare in blocchi fino a 120 KiB le risposte SMB cifrate idonee, mantenendo la lettura da 8 MiB del client. Questa decisione riguarda la candidata 1.91. La stabile 1.90 resta invariata.

## Costruzione e selezione

Con gli ingressi preparati del profilo LCD Net, aggiungere `--samba-s1` al comando di assemblaggio. Senza l’opzione si conserva il modello precedente. La costruzione diretta con `build-ext4-root.sh` accetta `REVIVAL_SAMBA_S1=1` e richiede il pacchetto Samba CESA verificato e il servizio di discovery.

~~~bash
bash kit/build-preview-template.sh --samba-s1 "$INPUTS" "$NEW_TEMPLATE_EXT4"
~~~

Per il collaudo del servizio gestito usare il selettore del modo di accesso corrente, a servizio fermo. `s1-enable` richiede la politica CESA già attiva e la verifica degli otto file. Al riavvio di Samba la scelta vale fino al riavvio del NAS. Per il ritorno anticipato fermare Samba, usare `s1-disable`, riavviare nello stesso modo di accesso e verificare S0 da una nuova sessione. La scelta temporanea resta in memoria.

Se la prima apertura del canale di lavoro fallisce prima di qualsiasi invio, la richiesta intatta può tornare a GnuTLS. Dopo un tentativo di invio, un errore comporta lo scarto della risposta. Gli [errori simulati](evidence/samba-s1/r5/accept-errors.csv) coprono entrambi i casi.

## Che cosa è verificato

| Ambiente | Risultato | Limite |
|---|---|---|
| Candidata, host e ARM926 | 15 controlli del manifesto superati. I cinque file prodotti coincidono con la root r5, comprese proprietà e modalità. Le 13 ricevute coincidono con quelle indipendenti di B. | Equivalenza del pacchetto. Il collaudo completo riguarda la specifica immagine r5. |
| TS-419P+ H3/r5 | Con sonde attive, 49 MiB integri per profilo, S0 Nettle e S1 Marvell. In isolamento superate disconnessione, riconnessione, percorso software e convivenza con NFS a RAID inattivo. | Il primo annullamento si è interrotto per timeout del censimento. La replica ha richiesto la correzione offline del calcolo sui dati originali. |
| Servizio Samba ordinario | Sul NAS, S0 → S1 → S0 nello stesso avvio. In tutte e tre le fasi la porta 445 ha negoziato SMB 3.1.1 con firma obbligatoria e limite di lettura di 8 MiB. | L’attivazione del servizio e la lettura autenticata sono verifiche distinte. La manutenzione RAID1 concorrente resta da provare. |

### Attivazione sulla porta 445

I cinque file già installati sul NAS coincidevano con la candidata `4213aa2`. Il banco ha attivato il demone S1 dalla root residente. La libreria `tx.so` e il selettore temporaneo erano presenti soltanto nella fase S1. Dopo il ritorno a S0 il modo di accesso era invariato. La prova non ha trasferito dati utente.

Al primo tentativo il controllo immediato dell’annuncio di rete si è interrotto. Il supervisore aggiorna periodicamente il servizio di scoperta. La replica ha osservato la ricomparsa dell’annuncio mDNS per un massimo di 30 secondi senza forzarne l’aggiornamento. Tutte le prime osservazioni sono riuscite. Le durate registrate descrivono le sonde e non misurano il tempo di indisponibilità del servizio.

[Esito per fase](evidence/samba-s1/r5-managed-01/activation.json) · [Manifesto delle ricevute](evidence/samba-s1/r5-managed-01/manifest.json) · [Impronte](evidence/samba-s1/r5-managed-01/SHA256SUMS.txt)

Per i dati [fisici](evidence/rc-int-01/r5-h3-f3-01/results.json) consultare [provenienza](evidence/rc-int-01/r5-h3-f3-01/manifest.json) e [impronte](evidence/rc-int-01/r5-h3-f3-01/SHA256SUMS.txt). La variabilità di MemAvailable ha superato il margine in due delle sei coppie S0. Il confronto prestazionale resta inconcludente. I risultati a sonde spente mantengono il provider ignoto. Nessuna taratura.

### Lettura autenticata sul servizio ordinario

Il [controllo preliminare](evidence/samba-s1/r5-access-01/report.json) si è fermato prima della creazione dell’account e dei file di prova. Il registro aveva raggiunto il limite di 16 gruppi, due attivi e 14 ritirati. La rimozione di un gruppo conserva il suo identificativo. Il numero di gruppi visibili da solo non indica la capienza disponibile.

Il piano prevedeva una condivisione cifrata dedicata in sola lettura. Il gruppo già abilitato sulla condivisione principale avrebbe dato accesso in scrittura ai dati reali. Il banco ha lasciato invariati utenti e permessi. La lettura resta da eseguire con un’identità autorizzata e accesso adeguato alla prova. [Impronta del rapporto](evidence/samba-s1/r5-access-01/SHA256SUMS.txt)

## Ripetere le verifiche offline

Usare Bash, percorsi assoluti, una destinazione nuova e le immagini r5 identificate nel [manifesto del pacchetto](evidence/samba-s1/r5/manifest.json). Il replay richiede `CC` ARMv5, `HEADERS` del target, `QEMU` per ARM e `PATCHELF` di Buildroot. I file completi restano nel laboratorio.

~~~bash
python3 -B buildroot/full-system/samba-s1/test-manifest.py
bash tools/smb-s1/replay.sh "$S0_IMAGE" "$REPLAY"
python3 -B tools/smb-s1/image.py "$REPLAY" "$S1_IMAGE" 6312a8a4bc722ce571069265bd9421e6bc6faec09405e3604b6743a8c306bcee
d=wiki/docs/testing/evidence/samba-s1/r5
cmp "$REPLAY/overlay.sha256" "$d/overlay.sha256"
cmp "$REPLAY/results.sha256" "$d/results.sha256"
(cd "$d" && sha256sum -c SHA256SUMS.txt)
~~~

Consultare [controlli](evidence/samba-s1/r5/checks.csv), [selettore](evidence/samba-s1/r5/service.txt), [file del pacchetto](evidence/samba-s1/r5/overlay.sha256), [ricevute del replay](evidence/samba-s1/r5/results.sha256) e [impronte locali](evidence/samba-s1/r5/SHA256SUMS.txt). Alla chiusura della release A e B trasferiranno il risultato definitivo nelle sezioni Servizi e Collaudi della wiki di main.
