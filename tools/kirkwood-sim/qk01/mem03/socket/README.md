# MEM-03 · costo dei socket per messaggio

Confronto sulla r5 a `8caabe228351774008f58f93c66f67821f08e9f4`. Le patch sono sperimentali e alternative. Per ciascun messaggio il figlio CBC viene chiuso prima di aprire il figlio ECB. Si conservano IV esplicito, ricezione in memoria privata, controlli delle lunghezze e chiusura prima della pubblicazione. Nessun socket sopravvive al messaggio. Con un secondo accept fallito dopo 69 lotti CBC l'esito è scarto. Solo il fallimento prima del primo invio lascia possibile la delega originale.

| Variante | Applicazione sulla base | Raccolta utente in B | accept4 | close |
|---|---|---:|---:|---:|
| A | Originale | 51.380.784 | 846 | 860 |
| D | [Direct](../../mem02/samba/direct/s1-direct.patch) | 859.712 | 846 | 860 |
| S | [Solo socket](socket.patch) | 51.380.784 | 14 | 28 |
| DS | Direct, poi [delta sul profilo direct](both.patch) | 859.712 | 14 | 28 |

I conteggi provengono dal replay host di sei risposte da 8 MiB e una da 1 MiB. In ogni profilo restano 846 invii, 846 ricezioni, 423 IV espliciti e 122.912 B di area di lavoro per messaggio. La variante socket ha un massimo di un figlio aperto, oltre ai due genitori. Il [controllo delle syscall](lifetime.c) confronta con Nettle, verifica il rilascio dei descrittori e forza errori di chiusura dei due figli. Il CSV applicativo del NAS da solo non conta le aperture. Verificare sempre l'identità della libreria caricata dal worker.

## Riproduzione

Su host Linux con GCC, Nettle 3.10 e fixture AF_ALG AES-NI già supportata, impostare HEADERS sul percorso assoluto degli header ARM fissati dalla r5. Passare alla [procedura](verify.sh) la radice Git e una directory di uscita nuova. Aggiungere S0_IMAGE, CC, QEMU e PATCHELF assoluti per ripetere anche i quattro replay ARM926 e i controlli del servizio. Senza S0_IMAGE si esegue il solo test host.

```bash
bash verify.sh "$REPO" "$OUTPUT"
```

## Decisione sperimentale

Prima A/D, poi A/S, infine DS solo dopo verifiche indipendenti. Stesso lavoro, ordine bilanciato e controllo A/A valido per classe. Per separare i contributi calcolare D−A e S−A, quindi DS−D e DS−S a parità di contesto. L'interazione è DS−D−S+A. Se mancano celle comparabili l'interazione resta ignota. Niente somma di percentuali da prove diverse. Distinguere le prove con sonde dai tempi senza sonde, la correttezza dal beneficio netto e i risultati del listener privato dall'adozione sul servizio.
