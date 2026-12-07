# Audit dell’efficienza dei protocolli

L’audit parte dal sorgente pubblico Revival RC25 al commit `fc4ebbe`. Le misure riprese dalla qualificazione precedente, le nuove prove ARM926/QEMU e le nuove misure sul TS-419P+ sono attribuite ai rispettivi ambienti. La configurazione produttiva e il driver CESA restano quelli della RC25. [Evidenze RC25](../v1.0-rc25/README.md) · [Baseline prestazionali](../../../wiki/docs/testing/performance.md)

## Rapporti

| Rapporto | Percorsi coperti |
| --- | --- |
| [Samba e Crypto API](samba.md) | Firma, cifratura, provider, costo del trasporto e dimensione delle richieste |
| [SFTP e HTTPS](sftp-https.md) | Identità dei listener, cifrari, integrità, ripresa e distinzione tra RAM e RAID |
| [Implementazioni scalari ARMv5](armv5.md) | Librerie effettive, simboli, vettori, candidati upstream e vincoli di sicurezza |

## Metodo

- Confronti per coppie sullo stesso carico e sulla stessa build. Ordine bilanciato quando praticabile. Il limite SMB senza firma e cifratura si misura solo con dati sintetici e rete isolata.
- Payload misurato in MiB e integrità controllata con SHA-256 o con vettori indipendenti. Per i trasferimenti RAID, i contatori del dispositivo confermano la quota letta dal volume. Le prove in RAM mantengono separati i costi della rete e della cifratura dall’I/O dei dischi.
- Il costo applicativo complessivo si calcola dai delta `user + nice + system + irq + softirq` di `/proc/stat`, convertiti con `CLK_TCK` e divisi per i MiB validati. La misura include l’attività di fondo nella finestra. CPU di processo, memoria e occupazione dei dischi sono indicatori distinti. [Contatori CPU Linux](https://docs.kernel.org/6.12/filesystems/proc.html)
- I risultati QEMU verificano codice ARM, correttezza, negoziazione e comportamento in condizioni controllate. La convenienza sul Feroceon si decide sulle misure fisiche con il percorso applicativo pertinente.

## Decisioni

| Percorso | Decisione e motivo |
| --- | --- |
| Samba firmato | Conservare CMAC come preferenza, GMAC per compatibilità e i limiti SMB della RC25. Sul NAS, 96 KiB migliorano la mediana PUT rispetto a 64 KiB e aumentano leggermente il costo CPU in GET. [Confronto fisico](samba.md#confronto-fisico-delle-richieste-smb) |
| Samba cifrato | Conservare AES-128-CCM con il backend GnuTLS già qualificato e il suo fallback. Sul NAS il trace attribuisce a CESA tutti i PDU dati da 64 e 96 KiB. Nel controllo a 192 KiB tutti i PDU dati usano il fallback software. [Confronto fisico](samba.md#confronto-fisico-delle-richieste-smb) |
| Firma GMAC e GHASH | Escludere il trapianto del GHASH ARMv4 di OpenSSL per Samba sulla base della sola velocità. Le due implementazioni misurate hanno proprietà di accesso alla memoria differenti. |
| Copie e XOR su ARMv5 | Conservare `memcpy` scalare di glibc. Differire l'attivazione mirata di `memxor` Nettle fino a un beneficio end-to-end misurabile. |
| HTTPS e SFTP dati | Conservare le suite compatibili e la preferenza ChaCha20 dove già applicata. Sul TS-419P+, ChaCha20 è risultato più efficiente di AES-GCM in HTTPS da RAID e di AES-CTR con MAC separato in SFTP da RAM. Le prove fisiche di SFTP usano un listener OpenSSH effimero distinto. |

I risultati guidano cambiamenti futuri senza richiedere nuove librerie di sistema, nuovi servizi di download o nuove patch CESA.
