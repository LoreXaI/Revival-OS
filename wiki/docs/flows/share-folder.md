# Pubblicare una cartella

La pubblicazione richiede un volume disponibile e una cartella con permessi coerenti con il servizio scelto. Prima di abilitare l'accesso, controlla nel pannello la destinazione effettiva, l'identità che userà il client e il livello di accesso previsto.

| Servizio | Informazioni da verificare |
| --- | --- |
| Samba | Condivisione, utenti o gruppi ammessi e modalità di accesso. Firma e cifratura dipendono dalla configurazione e dalla negoziazione del client. |
| NFS | Volume e percorso esportato, client ammessi e modalità di accesso. |
| SFTP dati | Account Linux abilitato, cartella concessa al gruppo, permessi effettivi e porta in ascolto. |

## Concedere accesso via SFTP

1. Verifica che il volume dati primario sia disponibile e individua il percorso relativo della cartella.
2. In **Servizi di rete → SFTP**, abilita il servizio dati, seleziona l'account Linux con password e pubblica il percorso per il gruppo previsto. Scegli lettura o scrittura. L'account deve appartenere al gruppo ammesso e disporre dei permessi Linux necessari.
3. Applica la configurazione e controlla che il servizio dati risulti attivo. Il valore della porta impostata e il listener effettivo hanno stati distinti. La porta dati predefinita è 2223. Una porta riservata o già occupata può impedire l'applicazione.
4. Verifica con l'account previsto che il client raggiunga soltanto le cartelle concesse. Per una concessione in sola lettura, controlla la lettura e il rifiuto della scrittura.

Il [servizio SSH amministrativo](../domains/services.md) dispone di un listener separato. Per la terminologia delle concessioni e il comportamento durante smontaggio o revoca, consulta la [documentazione SFTP accanto ai sorgenti](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/remote-access/README.md).
